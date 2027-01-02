#!/usr/bin/env python3
"""Tests for reviewer models and strength, a panel where every reviewer fails, and the detached review server."""
import json, os, signal, sys, time, unittest, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_codex import PY, SCRIPTS, Project, run

PANEL = os.path.join(SCRIPTS, "panel.py")
RUN = os.path.join(SCRIPTS, "run.py")
OK = {"verdict": "OK", "top_flag": "", "goals": [], "phases": [], "nodes": [], "flags": []}


class TestModelAndStrength(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.start_run()

    def tearDown(self):
        self.p.close()

    def fake(self, name, body):
        args = os.path.join(self.p.tmp, name + "-args")
        self.p.fake_cli(name, f'printf "%s\\n" "$@" > {args}\ncat > /dev/null\n' + body)
        return args

    def test_codex_model_and_strength_flags(self):
        args = self.fake("codex", f"cat <<'EOF'\n{json.dumps(OK)}\nEOF\n")
        r = run([PY, PANEL, "ext", self.p.alibi, "codex", "codex", "gpt-6.2-sol", "--effort", "high"], env=self.p.env())
        self.assertIn("codex: OK", r.stdout, r.stdout + r.stderr)
        a = open(args).read().splitlines()
        self.assertEqual(a[a.index("-m") + 1], "gpt-6.2-sol")
        self.assertEqual(a[a.index("-c") + 1], 'model_reasoning_effort="high"')
        rev = json.load(open(os.path.join(self.p.alibi, "reviews", "codex.json")))
        self.assertEqual(rev["model_label"], "OpenAI Codex (GPT-6.2 Sol), high effort")

    def test_default_model_sends_no_flags(self):
        args = self.fake("codex", f"cat <<'EOF'\n{json.dumps(OK)}\nEOF\n")
        run([PY, PANEL, "ext", self.p.alibi, "codex", "codex", ""], env=self.p.env())
        a = open(args).read().splitlines()
        self.assertNotIn("-m", a)
        self.assertNotIn("-c", a)

    def test_claude_strength_flag(self):
        args = self.fake("claude", f"cat <<'EOF'\n{json.dumps(OK)}\nEOF\n")
        run([PY, PANEL, "ext", self.p.alibi, "opus", "claude", "opus", "--effort", "max"], env=self.p.env())
        a = open(args).read().splitlines()
        self.assertEqual(a[a.index("--effort") + 1], "max")

    def test_bad_model_error_is_shown(self):
        self.fake("codex", "echo 'ERROR: model Sol is not supported when using Codex with a ChatGPT account' >&2\nexit 1\n")
        r = run([PY, PANEL, "ext", self.p.alibi, "codex", "codex", "Sol"], env=self.p.env())
        rev = json.load(open(os.path.join(self.p.alibi, "reviews", "codex.json")))
        self.assertEqual(rev["verdict"], "ERROR")
        self.assertIn("not supported", rev["error"])
        self.assertIn("alibi-config", rev["error"])

    def test_panel_where_every_reviewer_failed(self):
        """Used to crash in combine (IndexError) when the only reviewer errored."""
        self.fake("codex", "echo 'boom' >&2\nexit 1\n")
        r = run([PY, RUN, "panel", ".alibi", "--host", "codex"], cwd=self.p.proj, env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        out = json.load(open(os.path.join(self.p.alibi, "review.json")))
        self.assertEqual(out["verdict"], "NO REVIEW")  # nothing vouches for the run, and nothing speaks against it
        self.assertIn("No reviewer could run", out["top_flag"])
        r = run([PY, os.path.join(SCRIPTS, "render.py"), self.p.alibi], env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stderr)


class TestSettingsSave(unittest.TestCase):
    def test_save_keeps_known_fields_and_strengths(self):
        sys.path.insert(0, SCRIPTS)
        import config_ui
        self.assertIn("gpt-6.2-sol", config_ui.PAGE)
        self.assertIn("Another model ID", config_ui.PAGE)
        self.assertEqual(config_ui.EFFORTS, ("low", "medium", "high", "xhigh", "max"))


class TestDetachedServer(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.start_run()
        open(os.path.join(self.p.alibi, "review.html"), "w").write("<html>review page</html>")

    def tearDown(self):
        # Stop the server this test started: the serve.py process running in this test's project.
        for pid in filter(str.isdigit, os.listdir("/proc") if os.path.isdir("/proc") else []):
            try:
                cmd = open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="replace")
                if "serve.py" in cmd and os.path.realpath(f"/proc/{pid}/cwd") == os.path.realpath(self.p.proj):
                    os.kill(int(pid), signal.SIGTERM)
            except OSError:
                pass
        self.p.close()

    def test_serve_returns_and_server_keeps_running(self):
        t = time.time()
        r = run([PY, RUN, "serve", ".alibi"], cwd=self.p.proj, env=self.p.env(BROWSER="true"), timeout=30)
        self.assertLess(time.time() - t, 15, "serve must not block")
        self.assertIn("Alibi review: http://127.0.0.1:", r.stdout, r.stdout + r.stderr)
        url = r.stdout.split("Alibi review: ")[1].split()[0]
        time.sleep(0.5)  # the command that started it has exited; the page must still answer
        self.assertIn("review page", urllib.request.urlopen(url, timeout=5).read().decode())


if __name__ == "__main__":
    unittest.main()


class TestChatSummary(unittest.TestCase):
    """The review as text, so it can be read in the chat or a terminal without the web page."""

    def setUp(self):
        self.p = Project()
        self.p.start_run()  # host: codex, goal g1
        json.dump({"verdict": "AT RISK", "top_flag": "Empty list crashes",
                   "goals": [{"id": "g1", "text": "r() rounds to 2 places", "status": "BROKEN", "evidence": "my check: r(1.005) gave 1.0"}],
                   "nodes": [{"id": "d1", "kind": "decision", "text": "Use round(x, 2)", "colour": "green", "links_to": ["g1"],
                              "where": [{"file": "calc.py", "line": 2}]},
                             {"id": "c1", "kind": "check", "text": "r(1.005) == 1.01", "colour": "red", "links_to": ["d1"]}],
                   "flags": [{"severity": "red", "text": "Empty list crashes", "where": [{"file": "calc.py", "line": 2}]}],
                   "panel": [{"label": "OpenAI Codex", "verdict": "AT RISK"}, {"label": "Claude Sonnet", "verdict": "OK"}]},
                  open(os.path.join(self.p.alibi, "review.json"), "w"))

    def tearDown(self):
        self.p.close()

    def summary(self, *a):
        r = run([PY, os.path.join(SCRIPTS, "summary.py"), self.p.alibi, *a], env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_review_in_text(self):
        out = self.summary()
        self.assertIn("Alibi review: AT RISK", out)
        self.assertIn("Reviewers: OpenAI Codex AT RISK · Claude Sonnet OK", out)
        self.assertIn("✗ g1  r() rounds to 2 places  (broken: my check: r(1.005) gave 1.0)", out)
        self.assertIn("✗ flag0  Empty list crashes  [calc.py:2]", out)
        self.assertIn("  ✓ d1  Use round(x, 2)  [calc.py:2]", out)
        self.assertIn("    ✗ c1  r(1.005) == 1.01", out)
        self.assertIn("`$alibi-redo <box id> <what is wrong>`", out)  # a Codex run: Codex's command

    def test_claude_run_uses_slash_command_and_plain_mode(self):
        os.remove(os.path.join(self.p.alibi, "host"))
        out = self.summary("--plain")
        self.assertIn("/alibi:redo <box id>", out)
        self.assertNotIn("**", out)
        self.assertNotIn("```", out)

    def test_before_review_shows_agent_notes(self):
        os.remove(os.path.join(self.p.alibi, "review.json"))
        with open(os.path.join(self.p.alibi, "map.jsonl"), "w") as f:
            f.write(json.dumps({"id": "d1", "kind": "decision", "text": "Use round(x, 2)", "links_to": ["g1"], "step": 1}) + "\n")
            f.write(json.dumps({"id": "c1", "kind": "check", "text": "r(1.005)", "result": "pass", "links_to": ["d1"], "step": 2}) + "\n")
        out = self.summary()
        self.assertIn("not reviewed yet", out)
        self.assertIn("? d1  Use round(x, 2)", out)
        self.assertIn("✓ c1  r(1.005)  pass", out)
