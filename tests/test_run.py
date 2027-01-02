"""run.py begin/diff: the change set is only what changed during the run."""
import os, subprocess, sys, tempfile, unittest, shutil

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "alibi", "scripts")
PY = sys.executable


def git(cwd, *a):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd, capture_output=True, text=True)


class TestBaseline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alibi-run-")
        open(os.path.join(self.tmp, "calc.py"), "w").write("def total(p):\n    return round(sum(p), 1)\n")
        git(self.tmp, "init", "-q"); git(self.tmp, "add", "."); git(self.tmp, "commit", "-qm", "init")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_py(self, *a):
        r = subprocess.run([PY, os.path.join(SCRIPTS, "run.py"), *a, os.path.join(self.tmp, ".alibi")], cwd=self.tmp,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_edits_from_before_the_run_are_left_out(self):
        p = os.path.join(self.tmp, "calc.py")
        open(p, "w").write("def total(p):\n    return round(sum(p), 2)\n")  # uncommitted, before the run
        self.run_py("begin")
        with open(p, "a") as f:
            f.write("def disc(x):\n    return x\n")
        open(os.path.join(self.tmp, "new.py"), "w").write("x = 1\n")
        self.run_py("diff")
        patch = open(os.path.join(self.tmp, ".alibi", "patch.diff")).read()
        self.assertIn("+def disc(x):", patch)
        self.assertIn("new.py", patch)  # new files are part of the change set
        self.assertNotIn("-    return round(sum(p), 1)", patch)  # not blamed on the agent
        self.assertEqual(git(self.tmp, "diff", "--cached", "--name-only").stdout, "")  # user's index untouched

    def test_without_a_start_snapshot_it_compares_with_the_last_commit(self):
        os.makedirs(os.path.join(self.tmp, ".alibi"))
        open(os.path.join(self.tmp, "calc.py"), "a").write("# x\n")
        self.run_py("diff")
        self.assertIn("+# x", open(os.path.join(self.tmp, ".alibi", "patch.diff")).read())


class TestFindCodex(unittest.TestCase):
    def test_finds_the_codex_app_sandbox_copy_when_not_on_path(self):
        home = tempfile.mkdtemp(prefix="alibi-codexhome-")
        try:
            os.makedirs(os.path.join(home, ".sandbox-bin"))
            exe = os.path.join(home, ".sandbox-bin", "codex")
            open(exe, "w").write("#!/bin/sh\n")
            code = "import sys; sys.path.insert(0, %r); import findcli; print(findcli.find_codex())" % SCRIPTS
            env = dict(os.environ, CODEX_HOME=home, PATH=os.path.dirname(PY))
            r = subprocess.run([PY, "-c", code], capture_output=True, text=True, env=env)
            self.assertEqual(r.stdout.strip(), exe, r.stderr)
        finally:
            shutil.rmtree(home, ignore_errors=True)


class TestCodexInstallFolderWithSpaces(unittest.TestCase):
    def test_path_is_not_cut_at_a_space(self):
        sys.path.insert(0, SCRIPTS)
        import findcli
        out = "C:\\Program Files\\WindowsApps\\OpenAI.Codex_26.1.0_x64__abc\r\n\r\n"
        got = findcli.appx_candidates(out)
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith("C:\\Program Files\\WindowsApps\\OpenAI.Codex_26.1.0_x64__abc"))
        self.assertTrue(got[0].endswith("codex.exe"))


if __name__ == "__main__":
    unittest.main()


class TestMapnoteIds(unittest.TestCase):
    def test_goal_ids_with_commas_or_spaces(self):
        tmp = tempfile.mkdtemp(prefix="alibi-map-")
        try:
            git(tmp, "init", "-q")
            m = os.path.join(SCRIPTS, "mapnote.py")
            for args in (["decide", "one", "--for", "g1,g2"], ["decide", "two", "--for", "g3", "g4"],
                         ["check", "three", "--verifies", "d1, d2", "--result", "pass"]):
                r = subprocess.run([PY, m, *args], cwd=tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            import json
            rows = [json.loads(l) for l in open(os.path.join(tmp, ".alibi", "map.jsonl"))]
            self.assertEqual([x["links_to"] for x in rows], [["g1", "g2"], ["g3", "g4"], ["d1", "d2"]])
            self.assertEqual(rows[2]["result"], "pass")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestCachesAreNotChanges(unittest.TestCase):
    def test_pycache_is_left_out_of_the_change_set(self):
        tmp = tempfile.mkdtemp(prefix="alibi-pyc-")
        try:
            open(os.path.join(tmp, "calc.py"), "w").write("a = 1\n")
            git(tmp, "init", "-q"); git(tmp, "add", "."); git(tmp, "commit", "-qm", "init")
            run = lambda *a: subprocess.run([PY, os.path.join(SCRIPTS, "run.py"), *a, ".alibi"], cwd=tmp, capture_output=True,
                                            text=True, stdin=subprocess.DEVNULL)
            run("begin")
            open(os.path.join(tmp, "calc.py"), "w").write("a = 2\n")
            os.makedirs(os.path.join(tmp, "__pycache__")); os.makedirs(os.path.join(tmp, "pkg", "__pycache__"))
            open(os.path.join(tmp, "__pycache__", "calc.cpython-313.pyc"), "wb").write(b"\x00\x01")
            open(os.path.join(tmp, "pkg", "__pycache__", "x.pyc"), "wb").write(b"\x00\x01")
            r = run("diff")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            patch = open(os.path.join(tmp, ".alibi", "patch.diff")).read()
            self.assertIn("+a = 2", patch)
            self.assertNotIn("pycache", patch); self.assertNotIn(".pyc", patch)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
