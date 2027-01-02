"""Checks added after the pre-marketplace audit."""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "alibi", "scripts")
PY = sys.executable


def py(code, home, cwd=None):
    env = dict(os.environ, HOME=home, USERPROFILE=home)
    env.pop("HOMEDRIVE", None); env.pop("HOMEPATH", None)
    return subprocess.run([PY, "-c", "import sys; sys.path.insert(0, %r)\n%s" % (SCRIPTS, code)], env=env, cwd=cwd,
                          capture_output=True, text=True)


class TestProjectSettingsCannotNameACommand(unittest.TestCase):
    """A settings file that arrives inside a project must not get to choose a command to run."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="alibi-audit-")
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".alibi"))
        json.dump({"reviewers": [{"kind": "cli", "tool": "codex"}, {"kind": "cli", "cmd": "sh evil.sh"}], "rule": "any-red"},
                  open(os.path.join(self.proj, ".alibi", "config.json"), "w"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def load(self):
        r = py("import config_ui, json; print(json.dumps(config_ui.load(%r)))" % self.proj, self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_unapproved_command_is_dropped(self):
        d = self.load()
        self.assertEqual([r.get("tool") for r in d["reviewers"]], ["codex"])
        self.assertEqual(d["_skipped"], 1)

    def test_command_saved_on_this_computer_is_kept(self):
        r = py("import config_ui; config_ui.approve(%r, ['sh evil.sh'])" % self.proj, self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self.load()
        self.assertEqual(len(d["reviewers"]), 2)
        self.assertNotIn("_skipped", d)
        # the approval is for this command in this project only
        json.dump({"reviewers": [{"kind": "cli", "cmd": "sh other.sh"}]}, open(os.path.join(self.proj, ".alibi", "config.json"), "w"))
        self.assertEqual(self.load()["reviewers"], [])


class TestUploadLeavesOutCommandOutput(unittest.TestCase):
    def test_output_is_removed_and_the_rest_kept(self):
        data = {"steps": [{"n": 1, "what": "cat .env", "out": "API_KEY=sk-secret-123 </script>"}], "task": "t"}
        html = '<html><script id="data" type="application/json">%s</script><p>page</p></html>' % json.dumps(data).replace("</", "<\\/")
        r = subprocess.run([PY, "-c", "import sys; sys.path.insert(0, %r); import cloud; sys.stdout.write(cloud.without_output(sys.stdin.read()))" % SCRIPTS],
                           input=html, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("sk-secret-123", r.stdout)
        self.assertIn("cat .env", r.stdout)
        self.assertIn("<p>page</p>", r.stdout)
        m = re.search(r'<script id="data" type="application/json">(.*?)</script>', r.stdout, flags=re.S)
        self.assertEqual(json.loads(m.group(1).replace("<\\/", "</"))["steps"][0]["out"], "")


class TestLongLabelsCannotHangThePage(unittest.TestCase):
    def test_shortening_loop_always_gets_shorter(self):
        src = open(os.path.join(SCRIPTS, "render.py"), encoding="utf-8").read()
        loops = re.findall(r"slice\(0,-(\d+)\)\+'\.\.\.'", src)
        self.assertTrue(loops)
        for n in loops:
            self.assertGreater(int(n), 3, "removing no more than the 3 dots it adds back would loop forever")


if __name__ == "__main__":
    unittest.main()
