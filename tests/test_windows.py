#!/usr/bin/env python3
"""Tests for running Alibi's Codex version outside a Unix shell (Windows PowerShell or cmd).

The Codex skills must only ask for single Python commands, run.py must do the bookkeeping the
skills used to do with rm/touch/date/&, and big reviewer prompts must go on stdin (Windows caps a
command line at about 32,000 characters)."""
import json, os, re, subprocess, sys, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_codex import CODEX_PLUGIN, PY, SCRIPTS, Project, run

RUN = os.path.join(SCRIPTS, "run.py")
REVIEW = {"verdict": "OK", "top_flag": "", "goals": [{"id": "g1", "text": "r() rounds to 2 places", "status": "MET", "evidence": "x"}],
          "phases": [], "nodes": [], "flags": []}


class TestSkillsAreShellNeutral(unittest.TestCase):
    # Things that work in bash but not in Windows cmd and/or Windows PowerShell 5.1.
    BAD = [r"&&", r"\|\|", r"\bdate \+", r"\brm -", r"\bmkdir -p\b", r"\btouch \.", r"2>/dev/null", r"\$PWD",
           r"`[^`]* & [^`]*`", r"\bwait`", r"\becho [^`]*>"]

    def test_no_unix_only_shell_in_codex_skills(self):
        for name in sorted(os.listdir(os.path.join(CODEX_PLUGIN, "skills"))):
            text = open(os.path.join(CODEX_PLUGIN, "skills", name, "SKILL.md")).read()
            for pat in self.BAD:
                m = re.search(pat, text)
                self.assertIsNone(m, f"{name}: Unix-only shell {m and m.group(0)!r}")

    def test_skills_say_how_to_find_python_on_windows(self):
        for name in sorted(os.listdir(os.path.join(CODEX_PLUGIN, "skills"))):
            text = open(os.path.join(CODEX_PLUGIN, "skills", name, "SKILL.md")).read()
            if "python3" in text:
                self.assertIn("use `python` instead, or `py -3`", text, name)


class TestRunBookkeeping(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.close()

    def rp(self, *a):
        r = run([PY, RUN, *a], cwd=self.p.proj, env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def f(self, name):
        return os.path.join(self.p.alibi, name)

    def test_begin_clears_last_run_and_starts_recording(self):
        for n in ("run.jsonl", "review.json", "hook_seen", "codex_log_upto"):
            open(self.f(n), "w").write("old")
        os.makedirs(self.f("reviews"), exist_ok=True)
        open(os.path.join(self.f("reviews"), "x.json"), "w").write("{}")
        os.makedirs(self.f("runs"), exist_ok=True)  # past runs must survive
        self.rp("begin", ".alibi", "--host", "codex")
        for n in ("run.jsonl", "review.json", "hook_seen", "codex_log_upto", "reviews"):
            self.assertFalse(os.path.exists(self.f(n)), n)
        self.assertTrue(os.path.isdir(self.f("runs")))
        self.assertTrue(os.path.exists(self.f("active")))
        self.assertEqual(open(self.f("host")).read().strip(), "codex")
        self.assertLess(abs(int(open(self.f("started_at")).read()) - time.time()), 5)
        exclude = open(os.path.join(self.p.proj, ".git", "info", "exclude")).read()
        self.assertIn(".alibi/", exclude.split())
        self.rp("begin", ".alibi", "--host", "codex")  # twice: no duplicate exclude line
        self.assertEqual(open(os.path.join(self.p.proj, ".git", "info", "exclude")).read().split().count(".alibi/"), 1)

    def test_begin_without_host_is_a_claude_run(self):
        open(self.f("host"), "w").write("codex\n")
        self.rp("begin", ".alibi")
        self.assertFalse(os.path.exists(self.f("host")))

    def test_stop_then_resume(self):
        self.rp("begin", ".alibi", "--host", "codex")
        self.rp("stop", ".alibi")
        self.assertFalse(os.path.exists(self.f("active")))
        self.rp("resume", ".alibi")
        self.assertTrue(os.path.exists(self.f("active")))
        self.assertEqual(open(self.f("host")).read().strip(), "codex")  # a redo keeps the run

    def test_stop_fills_steps_from_codex_log(self):
        started = self.p.start_run()
        self.p.session_log(started)
        self.rp("stop", ".alibi")
        self.assertGreater(len(open(self.f("run.jsonl")).read().splitlines()), 0)

    def test_diff_saves_changes_but_not_alibi(self):
        self.rp("begin", ".alibi", "--host", "codex")
        open(os.path.join(self.p.proj, "calc.py"), "w").write("def r(x):\n    return round(x, 2)  # café\n")
        open(os.path.join(self.p.proj, "new.py"), "w").write("x = 1\n")
        out = self.rp("diff", ".alibi")
        patch = open(self.f("patch.diff"), encoding="utf-8").read()
        self.assertIn("round(x, 2)  # café", patch)
        self.assertNotIn(".alibi", patch)
        status = open(self.f("status.txt")).read()
        self.assertIn("new.py", status)
        self.assertNotIn(".alibi", status)
        self.assertIn("2 changed file", out)  # new files are part of the change set
        self.assertIn("x = 1", patch)


class TestPanelInOneCommand(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.start_run()
        os.makedirs(os.path.join(self.p.tmp, ".alibi"), exist_ok=True)
        # Two reviewers from different companies, so they run side by side.
        json.dump({"reviewers": [{"kind": "claude", "model": "auto"}, {"kind": "cli", "tool": "gemini", "model": ""}], "rule": "any-red"},
                  open(os.path.join(self.p.tmp, ".alibi", "config.json"), "w"))

    def tearDown(self):
        self.p.close()

    def fake(self, name, review):
        args = os.path.join(self.p.tmp, name + "-args")
        stdin = os.path.join(self.p.tmp, name + "-stdin")
        self.p.fake_cli(name, f'printf "%s\\n" "$@" > {args}\ncat > {stdin}\nsleep 1\ncat <<"EOF"\n{json.dumps(review)}\nEOF\n')
        return args, stdin

    def test_panel_runs_all_reviewers_with_prompt_on_stdin(self):
        cargs, cstdin = self.fake("codex", REVIEW)
        gargs, gstdin = self.fake("gemini", dict(REVIEW, verdict="AT RISK", top_flag="empty list crashes",
                                                  flags=[{"severity": "red", "text": "empty list crashes", "steps": None}]))
        # A brief bigger than a Windows command line may be.
        brief = json.load(open(os.path.join(self.p.alibi, "brief.json")))
        brief["task"] = "x" * 40000
        json.dump(brief, open(os.path.join(self.p.alibi, "brief.json"), "w"))
        t = time.time()
        r = run([PY, RUN, "panel", ".alibi", "--host", "codex"], cwd=self.p.proj, env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(time.time() - t, 1.9 + 3, "reviewers should run at the same time")
        self.assertIn("claude CLI not found", r.stdout)
        self.assertIn("Combined verdict: AT RISK", r.stdout, r.stdout)
        for args, stdin in ((cargs, cstdin), (gargs, gstdin)):
            a = open(args).read()
            self.assertLess(len(a), 2000, "the prompt must not be on the command line")
            self.assertIn("=== brief.json ===", open(stdin).read())
        self.assertEqual(open(cargs).read().splitlines()[-1], "-")  # codex exec - : read the prompt from stdin
        self.assertTrue(os.path.exists(os.path.join(self.p.alibi, "review.json")))


class TestUtf8OnWindows(unittest.TestCase):
    def test_open_defaults_to_utf8_when_os_is_windows(self):
        code = ("import os, sys; os.name = 'nt'; sys.path.insert(0, %r); import wincompat; "
                "f = open(%r, 'w'); print(f.encoding); f.close()") % (SCRIPTS, os.devnull)
        r = subprocess.run([PY, "-X", "utf8=0", "-c", code], capture_output=True, text=True,
                           env=dict(os.environ, PYTHONUTF8="0", LC_ALL="C", PYTHONCOERCECLOCALE="0"))
        self.assertEqual(r.stdout.strip(), "utf-8", r.stderr)

    def test_every_script_loads_it(self):
        for f in sorted(os.listdir(SCRIPTS)):
            if f.endswith(".py") and f not in ("wincompat.py", "findcli.py"):  # helper modules, not scripts
                self.assertIn("import wincompat", open(os.path.join(SCRIPTS, f)).read(), f)


if __name__ == "__main__":
    unittest.main()


class TestGoogleReviewer(unittest.TestCase):
    """Google reviewers run through the Antigravity CLI (agy), which only takes its prompt as an argument."""

    def setUp(self):
        self.p = Project()
        self.p.start_run()
        os.makedirs(os.path.join(self.p.tmp, ".alibi"), exist_ok=True)
        json.dump({"reviewers": [{"kind": "cli", "tool": "gemini", "model": "", "effort": "high"}], "rule": "any-red"},
                  open(os.path.join(self.p.tmp, ".alibi", "config.json"), "w"))

    def tearDown(self):
        self.p.close()

    def test_agy_reads_prompt_from_a_file(self):
        args = os.path.join(self.p.tmp, "agy-args")
        seen = os.path.join(self.p.tmp, "agy-seen")
        review = dict(REVIEW, verdict="AT RISK", top_flag="x", flags=[{"severity": "red", "text": "x", "steps": None}])
        # The fake agy finds the file named in its -p argument and copies it, as the real one would read it.
        self.p.fake_cli("agy", f'printf "%s\\n" "$@" > {args}\n'
                               f'f=$(printf "%s" "$2" | sed -e "s/^Read the file //" -e "s/ and do exactly.*//")\n'
                               f'cat "$f" > {seen}\ncat <<"EOF"\n{json.dumps(review)}\nEOF\n')
        brief = json.load(open(os.path.join(self.p.alibi, "brief.json")))
        brief["task"] = "x" * 40000
        json.dump(brief, open(os.path.join(self.p.alibi, "brief.json"), "w"))
        r = run([PY, RUN, "panel", ".alibi"], cwd=self.p.proj, env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Combined verdict: AT RISK", r.stdout, r.stdout)
        a = open(args).read().splitlines()
        self.assertLess(len("".join(a)), 2000, "the prompt must not be on the command line")
        self.assertIn("--mode", a); self.assertEqual(a[a.index("--mode") + 1], "auto")
        self.assertIn("--effort", a); self.assertEqual(a[a.index("--effort") + 1], "high")
        self.assertIn("=== brief.json ===", open(seen).read())
        rv = json.load(open(os.path.join(self.p.alibi, "review.json")))
        self.assertIn("Google", json.dumps(rv))

    def test_agy_reviews_a_throwaway_copy(self):
        """agy can't be held to read-only, so whatever it writes must land in a copy, never the project."""
        where = os.path.join(self.p.tmp, "agy-cwd")
        listing = os.path.join(self.p.tmp, "agy-ls")
        open(os.path.join(self.p.proj, "new_uncommitted.py"), "w").write("x = 1\n")
        self.p.fake_cli("agy", f'pwd > {where}\nls -a > {listing}\necho hacked > EVIL.txt\n'
                               f'for f in *.py; do echo hacked >> "$f"; done\ncat <<"EOF"\n{json.dumps(REVIEW)}\nEOF\n')
        before = {f: open(os.path.join(self.p.proj, f)).read() for f in os.listdir(self.p.proj) if f.endswith(".py")}
        r = run([PY, RUN, "panel", ".alibi"], cwd=self.p.proj, env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cwd = open(where).read().strip()
        self.assertNotEqual(os.path.realpath(cwd), os.path.realpath(self.p.proj))
        self.assertFalse(os.path.exists(cwd), "the copy is deleted afterwards")
        seen = open(listing).read().split()
        self.assertIn("new_uncommitted.py", seen)      # the copy has the work as it is now
        self.assertNotIn(".git", seen)
        self.assertFalse(os.path.exists(os.path.join(self.p.proj, "EVIL.txt")))
        after = {f: open(os.path.join(self.p.proj, f)).read() for f in os.listdir(self.p.proj) if f.endswith(".py")}
        self.assertEqual(before, after)
        self.assertFalse([f for f in os.listdir(self.p.alibi) if f.startswith("prompt-")])

    def test_agy_is_never_shown_the_real_project_path(self):
        """Recorded steps name files by full path; the copy's prompt must point at the copy everywhere."""
        seen = os.path.join(self.p.tmp, "agy-prompt")
        real = os.path.realpath(self.p.proj)
        with open(os.path.join(self.p.alibi, "run.jsonl"), "a") as f:
            f.write(json.dumps({"tool": "Edit", "input": {"file_path": os.path.join(self.p.proj, "calc.py")}}) + "\n")
        self.p.fake_cli("agy", f'cat .alibi-review-prompt.md > {seen}\ncat <<"EOF"\n{json.dumps(REVIEW)}\nEOF\n')
        r = run([PY, RUN, "panel", ".alibi"], cwd=self.p.proj, env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        prompt = open(seen).read()
        self.assertIn("calc.py", prompt)
        self.assertNotIn(self.p.proj, prompt)
        self.assertNotIn(real, prompt)

    def test_missing_agy_says_how_to_install(self):
        r = run([PY, RUN, "panel", ".alibi"], cwd=self.p.proj, env=self.p.env())
        self.assertIn("Antigravity CLI (agy) not found", r.stdout + r.stderr)


class TestGoogleModelIds(unittest.TestCase):
    """agy model IDs carry the strength, e.g. gemini-helium-high."""

    def argv_for(self, model, effort):
        p = Project(); p.start_run()
        try:
            os.makedirs(os.path.join(p.tmp, ".alibi"), exist_ok=True)
            json.dump({"reviewers": [{"kind": "cli", "tool": "gemini", "model": model, "effort": effort}], "rule": "any-red"},
                      open(os.path.join(p.tmp, ".alibi", "config.json"), "w"))
            args = os.path.join(p.tmp, "agy-args")
            p.fake_cli("agy", f'printf "%s\\n" "$@" > {args}\ncat <<"EOF"\n{json.dumps(REVIEW)}\nEOF\n')
            run([PY, RUN, "panel", ".alibi"], cwd=p.proj, env=p.env())
            return open(args).read().splitlines()
        finally:
            p.close()

    def test_family_plus_strength(self):
        a = self.argv_for("gemini-helium", "medium")
        self.assertEqual(a[a.index("--model") + 1], "gemini-helium-medium"); self.assertNotIn("--effort", a)

    def test_family_default_strength_is_high(self):
        a = self.argv_for("gemini-4-hydrogen", "")
        self.assertEqual(a[a.index("--model") + 1], "gemini-4-hydrogen-high")

    def test_full_id_kept(self):
        a = self.argv_for("gemini-helium-xhigh", "low")
        self.assertEqual(a[a.index("--model") + 1], "gemini-helium-xhigh")
