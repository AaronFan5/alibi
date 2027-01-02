"""The Antigravity plugin: generated files, and steps recorded from Antigravity's hook format."""
import json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGY = os.path.join(ROOT, "plugins", "alibi-antigravity")
PY = sys.executable


class TestGeneratedPlugin(unittest.TestCase):
    def test_manifest_and_hook(self):
        m = json.load(open(os.path.join(AGY, "plugin.json")))
        claude = json.load(open(os.path.join(ROOT, "plugins", "alibi", ".claude-plugin", "plugin.json")))
        self.assertEqual((m["name"], m["version"]), ("alibi", claude["version"]))
        self.assertTrue(os.path.exists(os.path.join(AGY, m["logo"])))
        h = json.load(open(os.path.join(AGY, "hooks.json")))
        cmd = h["alibi"]["PostToolUse"][0]["hooks"][0]["command"]
        # Runs from the plugin folder, through cmd.exe on Windows: relative path, nothing shell-specific.
        self.assertEqual(cmd, "python3 ./scripts/log_step.py || python ./scripts/log_step.py")

    def test_reviewer_tools_are_a_list_of_antigravity_tools(self):
        t = open(os.path.join(AGY, "agents", "reviewer.md"), encoding="utf-8").read()
        head = t.split("---")[1]
        self.assertIn("tools:\n  - read_file\n  - run_command\n  - write_file\n", head)
        self.assertNotIn("opus", head)

    def test_skills_are_written_for_antigravity(self):
        names = sorted(os.listdir(os.path.join(AGY, "skills")))
        self.assertEqual(names, ["alibi-config", "alibi-redo", "alibi-review", "alibi-runs", "alibi-start"])
        for n in names:
            t = open(os.path.join(AGY, "skills", n, "SKILL.md"), encoding="utf-8").read()
            self.assertIn(f"name: {n}\n", t)
            for bad in ("$alibi-", "${CLAUDE", "$ARGUMENTS", "AskUserQuestion", "--host codex", "codex exec"):
                self.assertNotIn(bad, t, n)
        start = open(os.path.join(AGY, "skills", "alibi-start", "SKILL.md"), encoding="utf-8").read()
        self.assertIn("--host antigravity", start)
        self.assertIn("ask_question", start)


class TestStepsFromAntigravity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alibi-agy-")
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".alibi"))
        open(os.path.join(self.proj, ".alibi", "active"), "w").close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hook(self, name, args, result="ok", error=None):
        ev = {"hookEventName": "PostToolUse", "cwd": self.proj, "workspacePaths": [self.proj], "conversationId": "c1",
              "toolCall": {"id": "t1", "name": name, "args": args}, "result": result, "error": error, "stepIdx": 1}
        # Antigravity runs the hook from the installed plugin folder, not the project.
        return subprocess.run([PY, os.path.join("scripts", "log_step.py")], input=json.dumps(ev), cwd=AGY, capture_output=True, text=True)

    def rows(self):
        f = os.path.join(self.proj, ".alibi", "run.jsonl")
        return [json.loads(l) for l in open(f)] if os.path.exists(f) else []

    def test_records_commands_writes_edits_and_reads(self):
        r = self.hook("run_command", {"CommandLine": "git --version", "WaitMsBeforeAsync": 500, "toolSummary": "Check git"},
                      "Command exited with code 0.\n\nCommand output:\ngit version 2.47")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "{}"))
        self.hook("write_file", {"Path": os.path.join(self.proj, "note.txt"), "Content": "hello", "Overwrite": True}, "Created file.")
        self.hook("edit_file", {"Path": os.path.join(self.proj, "calc.py"), "Target": "a", "Replacement": "b = 2"})
        self.hook("read_file", {"Path": os.path.join(self.proj, "note.txt")}, "Showing lines 1-1 of 1\nhello")
        rows = self.rows()
        self.assertEqual([x["tool"] for x in rows], ["run_command", "write_file", "edit_file", "read_file"])
        self.assertEqual((rows[0]["what"], rows[0]["why"]), ("git --version", "Check git"))
        self.assertIn("git version 2.47", rows[0]["out"])
        self.assertEqual(rows[1]["edit"], "hello")
        self.assertEqual(rows[2]["edit"], "b = 2")
        self.assertTrue(rows[3]["what"].endswith("note.txt"))
        self.assertIsNone(rows[3]["edit"])

    def test_questions_are_not_steps_and_nothing_is_recorded_outside_a_run(self):
        self.hook("ask_question", {"questions": [{"question": "x"}]})
        self.assertEqual(self.rows(), [])
        os.remove(os.path.join(self.proj, ".alibi", "active"))
        r = self.hook("run_command", {"CommandLine": "ls"})
        self.assertEqual((r.returncode, r.stdout.strip(), self.rows()), (0, "{}", []))


if __name__ == "__main__":
    unittest.main()


class TestSandboxedAgent(unittest.TestCase):
    """Antigravity's sandbox can block writes to .git and to the home folder. Alibi must not pretend nothing changed."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alibi-sbx-")
        self.proj = os.path.join(self.tmp, "proj"); self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.proj); os.makedirs(self.bin)
        real = shutil.which("git")
        g = lambda *a, **k: subprocess.run([real, *a], cwd=self.proj, capture_output=True, text=True, **k)
        g("init", "-q"); g("config", "user.email", "t@example.com"); g("config", "user.name", "t")
        open(os.path.join(self.proj, "calc.py"), "w").write("a = 1\n")
        g("add", "-A"); g("commit", "-qm", "first")
        # A git that can't write to .git/objects: it only stores objects when told to put them somewhere else.
        f = os.path.join(self.bin, "git")
        open(f, "w").write('#!/bin/sh\nif [ -z "$GIT_OBJECT_DIRECTORY" ]; then case " $* " in *" add "*|*" write-tree "*) '
                           'echo "error: unable to write: failed to insert into database" >&2; exit 128;; esac; fi\n'
                           f'exec {real} "$@"\n')
        os.chmod(f, 0o755)
        self.env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], HOME=self.tmp, USERPROFILE=self.tmp)
        self.scripts = os.path.join(ROOT, "plugins", "alibi", "scripts")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_py(self, script, *a, env=None):
        return subprocess.run([PY, os.path.join(self.scripts, script), *a], cwd=self.proj, capture_output=True, text=True,
                              env=env or self.env, stdin=subprocess.DEVNULL)

    @unittest.skipIf(os.name == "nt", "uses a shell script as a stand-in for git")
    def test_change_set_is_saved_when_git_folder_cannot_be_written(self):
        self.assertEqual(self.run_py("run.py", "begin", ".alibi", "--host", "antigravity").returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(self.proj, ".alibi", "base")))
        open(os.path.join(self.proj, "calc.py"), "w").write("a = 2\n")
        open(os.path.join(self.proj, "new.py"), "w").write("b = 3\n")
        r = self.run_py("run.py", "diff", ".alibi")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        patch = open(os.path.join(self.proj, ".alibi", "patch.diff")).read()
        self.assertIn("+a = 2", patch); self.assertIn("+b = 3", patch)
        self.assertNotIn(".alibi/", patch)

    @unittest.skipIf(os.name == "nt", "uses a shell script as a stand-in for git")
    def test_failing_snapshot_is_an_error_not_an_empty_diff(self):
        self.run_py("run.py", "begin", ".alibi", "--host", "antigravity")
        os.chmod(os.path.join(self.bin, "git"), 0o755)
        open(os.path.join(self.bin, "git"), "w").write('#!/bin/sh\ncase " $* " in *" add "*|*" write-tree "*) exit 128;; esac\n'
                                                       f'exec {shutil.which("git", path=os.environ["PATH"])} "$@"\n')
        open(os.path.join(self.proj, "calc.py"), "w").write("a = 2\n")
        r = self.run_py("run.py", "diff", ".alibi")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Could not save the change set", r.stdout)

    def test_save_keeps_the_run_when_the_home_folder_cannot_be_written(self):
        d = os.path.join(self.proj, ".alibi"); os.makedirs(d, exist_ok=True)
        json.dump({"verdict": "OK"}, open(os.path.join(d, "review.json"), "w"))
        open(os.path.join(d, "review.html"), "w").write("<html></html>")
        blocked = os.path.join(self.tmp, "a-file"); open(blocked, "w").close()  # ~ is a file: nothing can be made in it
        r = self.run_py("runs.py", "save", ".alibi", env=dict(self.env, HOME=blocked, USERPROFILE=blocked))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Saved in this project only", r.stdout)
        self.assertTrue(os.listdir(os.path.join(d, "runs")))

    def test_saving_the_same_review_twice_keeps_one_copy(self):
        d = os.path.join(self.proj, ".alibi"); os.makedirs(d, exist_ok=True)
        json.dump({"verdict": "OK"}, open(os.path.join(d, "review.json"), "w"))
        open(os.path.join(d, "run.jsonl"), "w").write('{"tool": "run_command"}\n')
        open(os.path.join(d, "review.html"), "w").write("<html></html>")
        blocked = os.path.join(self.tmp, "a-file"); open(blocked, "w").close()
        self.run_py("runs.py", "save", ".alibi", env=dict(self.env, HOME=blocked, USERPROFILE=blocked))  # blocked first try
        import time; time.sleep(1.1)
        r = self.run_py("runs.py", "save", ".alibi")  # the retry outside the sandbox
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.run_py("runs.py", "save", ".alibi")
        runs = [x for x in os.listdir(os.path.join(d, "runs")) if os.path.isdir(os.path.join(d, "runs", x))]
        self.assertEqual(len(runs), 1)
        listed = open(os.path.join(self.tmp, ".alibi", "runs.jsonl")).read().splitlines()
        self.assertEqual(len(listed), 1)
