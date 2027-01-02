import urllib.error
#!/usr/bin/env python3
"""Tests for Alibi's Codex support. No Codex account needed: they use a sample Codex
session log and fake `codex`/`claude` commands.

  python3 -m unittest discover -s tests -v
"""
import json, os, shutil, subprocess, sys, tempfile, time, unittest, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAUDE_PLUGIN = os.path.join(ROOT, "plugins", "alibi")
CODEX_PLUGIN = os.path.join(ROOT, "plugins", "alibi-codex")
SCRIPTS = os.path.join(CODEX_PLUGIN, "scripts")
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "codex-rollout.jsonl")
PY = sys.executable


def run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


def read_jsonl(p):
    return [json.loads(l) for l in open(p) if l.strip()]


class Project:
    """A throwaway git project with a .alibi run folder, a fake CODEX_HOME and a bin dir for fake CLIs."""

    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="alibi-test-")
        self.proj = os.path.join(self.tmp, "proj")
        self.alibi = os.path.join(self.proj, ".alibi")
        self.codex_home = os.path.join(self.tmp, "codex-home")
        self.bin = os.path.join(self.tmp, "bin")
        for d in (self.alibi, self.codex_home, self.bin, os.path.join(self.proj, "sub")):
            os.makedirs(d, exist_ok=True)
        open(os.path.join(self.proj, "calc.py"), "w").write("def r(x):\n    return round(x, 1)\n")
        run(["git", "init", "-q"], cwd=self.proj)
        run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "."], cwd=self.proj)
        run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"], cwd=self.proj)

    def env(self, path_extra=True, **kw):
        e = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR",)}
        e["CODEX_HOME"] = self.codex_home
        e["HOME"] = e["USERPROFILE"] = self.tmp  # Windows reads USERPROFILE, not HOME, for ~
        e.pop("HOMEDRIVE", None); e.pop("HOMEPATH", None)
        # Only our fake CLIs plus the basics, so a real claude/codex on the machine can't leak in.
        base = [os.path.dirname(shutil.which("git")), os.path.dirname(PY), "/usr/bin", "/bin"]
        base = [d for d in base if not any(os.path.exists(os.path.join(d, c)) for c in ("claude", "codex"))]
        e["PATH"] = os.pathsep.join([self.bin] + base)
        e.update(kw)
        return e

    def fake_cli(self, name, script):
        p = os.path.join(self.bin, name)
        open(p, "w").write("#!/bin/sh\n" + script)
        os.chmod(p, 0o755)
        return p

    def session_log(self, started):
        """Write the sample Codex rollout for this project, timed after `started`."""
        d = os.path.join(self.codex_home, "sessions", "2026", "12", "17")
        os.makedirs(d, exist_ok=True)
        out = os.path.join(d, "rollout-2026-12-17T08-00-00-0199-abc.jsonl")
        base = started + 1
        with open(out, "w") as f:
            for i, l in enumerate(open(FIXTURE)):
                j = json.loads(l.replace("__PROJ__", self.proj))
                j["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(base + 10 * i)) + ".000Z"
                f.write(json.dumps(j) + "\n")
        return out

    def start_run(self):
        started = time.time() - 30
        open(os.path.join(self.alibi, "active"), "w").close()
        open(os.path.join(self.alibi, "host"), "w").write("codex\n")
        open(os.path.join(self.alibi, "started_at"), "w").write(str(int(started)))
        json.dump({"task": "fix rounding", "goals": [{"id": "g1", "text": "r() rounds to 2 places"}], "qa": []},
                  open(os.path.join(self.alibi, "brief.json"), "w"))
        return started

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestSync(unittest.TestCase):
    def test_codex_package_matches_claude_package(self):
        r = run([PY, os.path.join(ROOT, "tools", "sync_codex.py"), "--check"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_codex_package_layout(self):
        m = json.load(open(os.path.join(CODEX_PLUGIN, ".codex-plugin", "plugin.json")))
        self.assertEqual(m["name"], "alibi")
        for s in ("alibi-start", "alibi-review", "alibi-redo", "alibi-config", "alibi-runs"):
            t = open(os.path.join(CODEX_PLUGIN, "skills", s, "SKILL.md")).read()
            self.assertIn(f"name: {s}\n", t)
            for w in ("${CLAUDE", "AskUserQuestion", "$ARGUMENTS"):
                self.assertNotIn(w, t, f"{s} still has Claude-only text {w}")
        h = json.load(open(os.path.join(CODEX_PLUGIN, "hooks", "hooks.json")))
        self.assertIn("${PLUGIN_ROOT}/scripts/log_step.py", h["hooks"]["PostToolUse"][0]["hooks"][0]["command"])
        mk = json.load(open(os.path.join(ROOT, ".agents", "plugins", "marketplace.json")))
        self.assertEqual(mk["plugins"][0]["source"]["path"], "./plugins/alibi-codex")
        # The Claude marketplace still points at the Claude plugin.
        cm = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
        self.assertEqual(cm["plugins"][0]["source"], "./plugins/alibi")

    def test_claude_start_clears_codex_markers(self):
        t = open(os.path.join(CLAUDE_PLUGIN, "skills", "start", "SKILL.md")).read()
        line = next(l for l in t.splitlines() if 'scripts/run.py" begin' in l)
        self.assertNotIn("--host", line)  # a Claude run, so any Codex marker is cleared
        for f in ("host", "started_at", "hook_seen", "codex_log_upto"):
            self.assertIn(f, open(os.path.join(CLAUDE_PLUGIN, "scripts", "run.py")).read())

    def test_stale_host_cleared_by_claude_reset(self):
        p = Project()
        try:
            p.start_run()  # a Codex run: host says codex
            r = run([PY, os.path.join(CLAUDE_PLUGIN, "scripts", "run.py"), "begin", p.alibi], cwd=p.proj, env=p.env())
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run([PY, os.path.join(CLAUDE_PLUGIN, "scripts", "panel.py"), "plan", p.alibi], env=p.env())
            self.assertEqual(json.loads(r.stdout.splitlines()[0])["kind"], "claude")
        finally:
            p.close()


class TestStepHook(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.start_run()

    def tearDown(self):
        self.p.close()

    def hook(self, payload, **env):
        return run([PY, os.path.join(SCRIPTS, "log_step.py")], input=json.dumps(payload), env=self.p.env(**env))

    def test_codex_bash_from_subfolder(self):
        r = self.hook({"session_id": "s", "hook_event_name": "PostToolUse", "cwd": os.path.join(self.p.proj, "sub"),
                       "tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_response": "calc.py\n"})
        self.assertEqual(r.returncode, 0)
        rows = read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))
        self.assertEqual(rows[0]["tool"], "Bash")
        self.assertEqual(rows[0]["what"], "ls")
        self.assertTrue(os.path.exists(os.path.join(self.p.alibi, "hook_seen")))

    def test_codex_apply_patch_is_an_edit(self):
        patch = "*** Begin Patch\n*** Update File: calc.py\n@@\n-1\n+2\n*** End Patch\n"
        self.hook({"cwd": self.p.proj, "tool_name": "apply_patch", "tool_input": {"command": patch}, "tool_response": "ok"})
        row = read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))[0]
        self.assertEqual(row["what"], "calc.py")
        self.assertIn("+2", row["edit"])

    def test_claude_payload_unchanged(self):
        self.hook({"cwd": "/somewhere/else", "tool_name": "Edit",
                   "tool_input": {"file_path": "calc.py", "new_string": "x", "description": ""}, "tool_response": {"content": "ok"}},
                  CLAUDE_PROJECT_DIR=self.p.proj)
        row = read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))[0]
        self.assertEqual((row["tool"], row["what"], row["edit"], row["out"]), ("Edit", "calc.py", "x", "ok"))

    def test_no_run_no_record(self):
        os.remove(os.path.join(self.p.alibi, "active"))
        self.hook({"cwd": self.p.proj, "tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertFalse(os.path.exists(os.path.join(self.p.alibi, "run.jsonl")))


class TestSessionLogFallback(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.started = self.p.start_run()
        self.p.session_log(self.started)

    def tearDown(self):
        self.p.close()

    def fallback(self, *extra):
        return run([PY, os.path.join(SCRIPTS, "codex_log.py"), self.p.alibi, *extra], env=self.p.env())

    def test_rebuilds_steps_from_session(self):
        r = self.fallback()
        self.assertIn("Recorded 3 steps", r.stdout, r.stdout + r.stderr)
        rows = read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))
        self.assertEqual([x["tool"] for x in rows], ["Bash", "apply_patch", "Bash"])
        self.assertEqual(rows[0]["what"], "grep -n round calc.py")
        self.assertIn("round(x, 1)", rows[0]["out"])
        self.assertEqual(rows[1]["what"], "calc.py")
        self.assertIn("round(x, 2)", rows[1]["edit"])
        self.assertEqual(rows[2]["why"], "Check the new rounding")
        self.assertEqual(rows[2]["out"].strip(), "1.23")

    def test_skips_when_hook_recorded(self):
        open(os.path.join(self.p.alibi, "hook_seen"), "w").write("x")
        r = self.fallback()
        self.assertIn("nothing to do", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.p.alibi, "run.jsonl")))

    def test_ignores_steps_before_the_run(self):
        open(os.path.join(self.p.alibi, "started_at"), "w").write(str(int(self.started + 60)))
        self.fallback()
        rows = read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))
        self.assertEqual(len(rows), 1)  # only the last command is after the start

    def test_other_project_session_is_not_used(self):
        other = os.path.join(self.p.tmp, "other")
        os.makedirs(other)
        for f in os.listdir(os.path.join(self.p.codex_home, "sessions", "2026", "12", "17")):
            fp = os.path.join(self.p.codex_home, "sessions", "2026", "12", "17", f)
            open(fp, "w").write(open(fp).read().replace(self.p.proj, other))
        r = self.fallback()
        self.assertIn("No Codex session log found", r.stdout)

    def test_second_review_adds_nothing(self):
        self.fallback()
        r = self.fallback()  # e.g. $alibi-review --deep right after
        self.assertIn("Recorded 0 steps", r.stdout)
        self.assertEqual(len(read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))), 3)

    def test_project_session_beats_newer_parent_session(self):
        d = os.path.join(self.p.codex_home, "sessions", "2026", "12", "17")
        mine = os.path.join(d, os.listdir(d)[0])
        other = os.path.join(d, "rollout-zzz-parent.jsonl")
        open(other, "w").write(open(mine).read().replace(self.p.proj, self.p.tmp).replace("grep -n round", "echo parent"))
        os.utime(other, (time.time() + 5, time.time() + 5))
        self.fallback()
        self.assertEqual(read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))[0]["what"], "grep -n round calc.py")

    def test_helper_sessions_are_never_used(self):
        """Codex starts an approval helper and, during a review, Alibi's own reviewer in the same folder.
        Both can have a newer file time than the real session; neither is the agent's work."""
        d = os.path.join(self.p.codex_home, "sessions", "2026", "12", "17")
        mine = os.path.join(d, os.listdir(d)[0])
        text = open(mine).read()
        guardian = text.replace('"originator": "codex_cli_rs"', '"originator": "codex_cli_rs", "source": {"subagent": {"other": "guardian"}}').replace("grep -n round", "echo guardian")
        self.assertIn("subagent", guardian)
        open(os.path.join(d, "rollout-zzz-guardian.jsonl"), "w").write(guardian)
        reviewer = text.replace("$alibi-start fix rounding", "You are one reviewer on a panel. Follow these instructions").replace("grep -n round", "echo reviewer")
        self.assertIn("one reviewer on a panel", reviewer)
        open(os.path.join(d, "rollout-zzz-reviewer.jsonl"), "w").write(reviewer)
        for f in ("rollout-zzz-guardian.jsonl", "rollout-zzz-reviewer.jsonl"):
            os.utime(os.path.join(d, f), (time.time() + 50, time.time() + 50))
        self.fallback()
        whats = [r["what"] for r in read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))]
        self.assertEqual(whats[0], "grep -n round calc.py")
        self.assertFalse([w for w in whats if "guardian" in w or "reviewer" in w])

    def test_session_is_chosen_by_its_last_entry_not_file_time(self):
        d = os.path.join(self.p.codex_home, "sessions", "2026", "12", "17")
        mine = os.path.join(d, os.listdir(d)[0])
        old = os.path.join(d, "rollout-zzz-older.jsonl")
        lines = [json.loads(l) for l in open(mine)]
        for j in lines:  # same project, but everything in it happened an hour earlier
            t = time.mktime(time.strptime(j["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")) - 3600
            j["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)) + ".000Z"
        open(old, "w").write("\n".join(json.dumps(j) for j in lines).replace("grep -n round", "echo older") + "\n")
        os.utime(old, (time.time() + 50, time.time() + 50))   # newer file time
        os.utime(mine, (time.time() - 5000, time.time() - 5000))  # Windows keeps the start time
        self.fallback()
        self.assertEqual(read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))[0]["what"], "grep -n round calc.py")

    def test_redo_appends(self):
        self.fallback()
        open(os.path.join(self.p.alibi, "started_at"), "w").write(str(int(self.started + 60)))
        self.fallback()
        self.assertEqual(len(read_jsonl(os.path.join(self.p.alibi, "run.jsonl"))), 4)


class TestReviewPanel(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.start_run()

    def tearDown(self):
        self.p.close()

    def plan(self, *extra):
        r = run([PY, os.path.join(SCRIPTS, "panel.py"), "plan", self.p.alibi, *extra], env=self.p.env())
        return [json.loads(l) for l in r.stdout.splitlines()]

    def test_claude_host_plan_unchanged(self):
        os.remove(os.path.join(self.p.alibi, "host"))
        rows = self.plan()
        self.assertEqual(rows[0]["kind"], "claude")
        self.assertEqual(rows[0]["agent"], "alibi:reviewer-lite")

    def test_codex_host_uses_claude_cli_when_installed(self):
        self.p.fake_cli("claude", "exit 0\n")
        rows = self.plan("--host", "codex")
        self.assertEqual((rows[0]["kind"], rows[0]["tool"], rows[0]["name"]), ("cli", "claude", "sonnet"))

    def test_codex_host_falls_back_to_codex(self):
        rows = self.plan()  # .alibi/host says codex
        self.assertEqual((rows[0]["kind"], rows[0]["tool"], rows[0]["name"]), ("cli", "codex", "sonnet"))
        self.assertIn("claude CLI not found", rows[0]["note"])

    def test_ext_claude_reviewer_and_combine(self):
        review = {"verdict": "AT RISK", "top_flag": "r() still rounds to 1 place",
                  "goals": [{"id": "g1", "text": "r() rounds to 2 places", "status": "BROKEN", "evidence": "my check"}],
                  "phases": [], "nodes": [{"id": "g1", "kind": "goal", "text": "2 places", "colour": "red", "links_to": [], "steps": None}],
                  "flags": [{"severity": "red", "text": "r() still rounds to 1 place", "steps": None}]}
        argsfile = os.path.join(self.p.tmp, "claude-args")
        stdinfile = os.path.join(self.p.tmp, "claude-stdin")
        self.p.fake_cli("claude", f'printf "%s\\n" "$@" > {argsfile}\ncat > {stdinfile}\ncat <<"EOF"\nHere is my review:\n{json.dumps(review)}\nEOF\n')
        e = self.p.env()
        r = run([PY, os.path.join(SCRIPTS, "panel.py"), "ext", self.p.alibi, "sonnet", "claude", "sonnet"], env=e)
        self.assertIn("sonnet: AT RISK", r.stdout, r.stdout + r.stderr)
        args = open(argsfile).read()
        self.assertIn("-p", args)
        self.assertIn("Read,Grep,Glob", args)
        self.assertNotIn("brief.json", args)  # the big prompt goes on stdin, not argv
        self.assertIn("=== brief.json ===", open(stdinfile).read())
        r = run([PY, os.path.join(SCRIPTS, "panel.py"), "combine", self.p.alibi], env=e)
        self.assertIn("AT RISK", r.stdout, r.stdout + r.stderr)
        out = json.load(open(os.path.join(self.p.alibi, "review.json")))
        self.assertEqual(out["panel"][0]["label"], "Claude Sonnet")
        r = run([PY, os.path.join(SCRIPTS, "render.py"), self.p.alibi], env=e)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("still rounds", open(os.path.join(self.p.alibi, "review.html")).read())


class TestRedoServer(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.start_run()
        open(os.path.join(self.p.alibi, "review.html"), "w").write("<html>review</html>")
        self.args = os.path.join(self.p.tmp, "codex-args")
        self.p.fake_cli("codex", f'printf "%s\\n" "$@" >> {self.args}\n'
                                 'echo \'{"type":"item.completed","item":{"type":"agent_message","text":"Redone."}}\'\n')
        self.srv = subprocess.Popen([PY, os.path.join(SCRIPTS, "serve.py"), self.p.alibi, "--no-open"],
                                    env=self.p.env(), stdout=subprocess.PIPE, text=True)
        self.url = self.srv.stdout.readline().split(": ", 1)[1].strip()

    def tearDown(self):
        self.srv.kill()
        self.srv.wait()
        self.p.close()

    def get(self, path):
        return json.loads(urllib.request.urlopen(self.url.rstrip("/") + path).read())

    def test_other_websites_cannot_start_a_redo(self):
        body = json.dumps({"box": "d1", "note": "do something bad"}).encode()
        for headers in ({"Content-Type": "text/plain", "Origin": "https://evil.example"},
                        {"Content-Type": "application/json", "Origin": "https://evil.example"},
                        {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                        {"Content-Type": "text/plain"}):
            req = urllib.request.Request(self.url.rstrip("/") + "/alibi/redo", data=body, headers=headers, method="POST")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req)
            self.assertEqual(e.exception.code, 403, headers)
        self.assertFalse(self.get("/alibi/status")["running"])
        self.assertFalse(os.path.exists(self.args))

    def test_redo_starts_codex(self):
        st = self.get("/alibi/status")
        self.assertEqual(st["host"], "codex")
        self.assertTrue(st["claude"])  # "an agent is available": the page shows a live Redo button
        req = urllib.request.Request(self.url.rstrip("/") + "/alibi/redo", data=json.dumps({"box": "d1", "note": "use 3 places"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        self.assertTrue(json.loads(urllib.request.urlopen(req).read())["ok"])
        for _ in range(300):
            st = self.get("/alibi/status")
            if not st["running"] and os.path.exists(self.args):
                break
            time.sleep(0.1)
        args = open(self.args).read().splitlines()
        self.assertEqual(args[:4], ["exec", "--sandbox", "workspace-write", "--json"])
        self.assertIn("alibi-redo skill with these arguments: d1 use 3 places", args[4])
        self.after_redo(st, args)

    def after_redo(self, st, args):
        # The fake agent never reviewed its change, so the server ran the reviewers itself (the same fake codex,
        # this time read-only). Its answer isn't a review, so the page is rebuilt as "not reviewed", never stale.
        self.assertIn("read-only", args[5:])
        self.assertIs(st["reviewed"], True)
        self.assertEqual(json.load(open(os.path.join(self.p.alibi, "review.json")))["verdict"], "NO REVIEW")
        self.assertIn("Alibi is running your reviewers itself", open(os.path.join(self.p.alibi, "redo.log")).read())
        self.assertTrue(os.listdir(os.path.join(self.p.alibi, "runs")))

    def test_page_warns_when_a_redo_was_not_reviewed(self):
        self.assertIsNone(self.get("/alibi/status")["reviewed"])  # no redo yet: nothing to warn about
        page = open(os.path.join(SCRIPTS, "render.py"), encoding="utf-8").read()
        self.assertIn("Code changed, not reviewed yet.", page)
        self.assertIn("s.reviewed===false", page)


class TestRedoServerClaudeUnchanged(TestRedoServer):
    """Runs made in Claude Code (no .alibi/host) still redo through claude -p."""

    def setUp(self):
        self.p = Project()
        self.p.start_run()
        os.remove(os.path.join(self.p.alibi, "host"))
        open(os.path.join(self.p.alibi, "review.html"), "w").write("<html>review</html>")
        self.args = os.path.join(self.p.tmp, "claude-args")
        self.p.fake_cli("claude", f'printf "%s\\n" "$@" > {self.args}\n')
        self.srv = subprocess.Popen([PY, os.path.join(SCRIPTS, "serve.py"), self.p.alibi, "--no-open"],
                                    env=self.p.env(), stdout=subprocess.PIPE, text=True)
        self.url = self.srv.stdout.readline().split(": ", 1)[1].strip()

    def test_redo_starts_codex(self):
        pass

    def test_redo_starts_claude(self):
        self.assertEqual(self.get("/alibi/status")["host"], "claude")
        req = urllib.request.Request(self.url.rstrip("/") + "/alibi/redo", data=json.dumps({"box": "g1", "note": "x"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        self.assertTrue(json.loads(urllib.request.urlopen(req).read())["ok"])
        for _ in range(50):
            if os.path.exists(self.args) and not self.get("/alibi/status")["running"]:
                break
            time.sleep(0.1)
        args = open(self.args).read()
        self.assertTrue(args.startswith("-p\n/alibi:redo g1 x"), args[:80])
        self.assertIn("acceptEdits", args)


if __name__ == "__main__":
    unittest.main()
