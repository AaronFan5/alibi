"""Project Runs: runs.py save sends the run to the project's Supabase runs when cloud saving is turned on."""
import json, os, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from test_codex import PY, SCRIPTS, Project, run

TOKEN = "user-access-token"
KEY = "sb_publishable_test"


class FakeSupabase:
    """The three alibi_* functions from cloud/schema.sql, in memory, behind Supabase's /rest/v1/rpc/ URLs."""

    def __init__(self):
        self.rows, self.calls = [], []
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                fn = self.path.rsplit("/", 1)[-1]
                fake.calls.append((self.path, dict(self.headers), body))
                if self.path.startswith("/auth/v1/token"):
                    if self.headers.get("apikey") != KEY or body.get("refresh_token") != "refresh-1":
                        return self.out(400, {"message": "bad refresh token"})
                    return self.out(200, {"access_token": TOKEN, "refresh_token": "refresh-2", "expires_in": 3600,
                                          "user": {"user_metadata": {"user_name": "octocat"}}})
                if self.headers.get("apikey") != KEY or self.headers.get("Authorization") != "Bearer " + TOKEN:
                    return self.out(401, {"message": "Invalid API key or not signed in"})
                if fn == "alibi_add_run":
                    p = body["p"]
                    if len(p.get("project_key", "")) < 24:
                        return self.out(400, {"message": "project key too short"})
                    p = dict(p, id=str(len(fake.rows) + 1), created_at="2026-12-25T10:00:00+00:00")
                    fake.rows.append(p)
                    return self.out(200, p["id"])
                if fn == "alibi_list_runs":
                    rows = [{k: r[k] for k in ("id", "created_at", "project", "task", "verdict", "top_flag", "host", "panel")}
                            for r in fake.rows if r["project_key"] == body["project_key"]]
                    return self.out(200, rows[::-1][:body.get("max_rows", 500)])
                return self.out(404, {"message": f"Could not find the function public.{fn}"})

            def out(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


class TestCloudSaving(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.start_run()
        self.fake = FakeSupabase()
        json.dump({"verdict": "AT RISK", "top_flag": "Empty list crashes",
                   "goals": [{"id": "g1", "text": "rounds", "status": "BROKEN", "evidence": "x"}],
                   "flags": [{"severity": "red", "text": "Empty list crashes"}],
                   "panel": [{"label": "OpenAI Codex", "verdict": "AT RISK"}]},
                  open(os.path.join(self.p.alibi, "review.json"), "w"))
        open(os.path.join(self.p.alibi, "review.html"), "w").write("<html>review page</html>")

    def tearDown(self):
        self.fake.close()
        self.p.close()

    def settings(self, signed_in=True, expired=False, **kw):
        os.makedirs(os.path.join(self.p.tmp, ".alibi"), exist_ok=True)
        c = {"on": True, "url": self.fake.url, "key": KEY}
        c.update(kw)
        json.dump(c, open(os.path.join(self.p.tmp, ".alibi", "cloud.json"), "w"))
        if signed_in:
            json.dump({"url": c["url"], "access_token": "old-token" if expired else TOKEN, "refresh_token": "refresh-1",
                       "expires_at": 0 if expired else 4102444800, "login": "octocat"},
                      open(os.path.join(self.p.tmp, ".alibi", "session.json"), "w"))

    def test_not_signed_in_saves_nothing(self):
        self.settings(signed_in=False)
        out = self.save()
        self.assertIn("sign in with GitHub once", out)
        self.assertEqual(self.fake.rows, [])

    def test_expired_login_is_renewed(self):
        self.settings(expired=True)
        self.assertIn("Saved to the cloud.", self.save())
        s = json.load(open(os.path.join(self.p.tmp, ".alibi", "session.json")))
        self.assertEqual((s["access_token"], s["refresh_token"], s["login"]), (TOKEN, "refresh-2", "octocat"))

    def save(self):
        r = run([PY, os.path.join(SCRIPTS, "runs.py"), "save", self.p.alibi], env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_on_without_own_project_uses_alibi_cloud(self):
        os.makedirs(os.path.join(self.p.tmp, ".alibi"), exist_ok=True)
        json.dump({"on": True}, open(os.path.join(self.p.tmp, ".alibi", "cloud.json"), "w"))
        code = "import sys; sys.path.insert(0, %r); import cloud; c = cloud.settings(); print(c['url'], c['own'])" % SCRIPTS
        r = run([PY, "-c", code], env=self.p.env())
        self.assertIn("https://eizrdfhtgcvwkswqctdl.supabase.co False", r.stdout, r.stderr)

    def test_on_by_default_but_sends_nothing_until_signed_in(self):
        out = self.save()
        self.assertEqual(self.fake.calls, [])
        self.assertIn("sign in with GitHub once", out)
        self.assertIn("Nothing was sent.", out)
        self.save(); self.save()
        self.assertNotIn("sign in", self.save())  # a hint, not a nag: shown three times, then never

    def test_on_by_default_once_signed_in(self):
        self.settings()
        f = os.path.join(self.p.tmp, ".alibi", "cloud.json")
        c = json.load(open(f)); del c["on"]; json.dump(c, open(f, "w"))
        self.assertIn("Saved to the cloud.", self.save())
        self.assertEqual(len(self.fake.rows), 1)

    def test_turned_off_sends_nothing_and_says_nothing(self):
        self.settings(on=False)
        out = self.save()
        self.assertEqual(self.fake.calls, [])
        self.assertNotIn("cloud", out.lower()); self.assertNotIn("Project Runs", out)

    def test_save_sends_the_run(self):
        self.settings()
        out = self.save()
        self.assertIn("Saved to the cloud.", out)
        self.assertEqual(len(self.fake.rows), 1)
        r = self.fake.rows[0]
        self.assertTrue(r["project_key"].startswith("proj_") and len(r["project_key"]) >= 30)
        saved = json.load(open(os.path.join(self.p.tmp, ".alibi", "cloud.json")))
        self.assertEqual(saved["projects"][self.p.proj], r["project_key"])  # made once, kept on this computer
        self.assertEqual(r["verdict"], "AT RISK")
        self.assertEqual(r["top_flag"], "Empty list crashes")
        self.assertEqual(r["panel"], "OpenAI Codex")
        self.assertEqual(r["html"], "<html>review page</html>")
        self.assertEqual(r["project"], "proj")  # the folder name only, never the full path
        self.assertNotIn(self.p.tmp, json.dumps({k: v for k, v in r.items() if k != "review"}))
        self.assertIn("Alibi review: AT RISK", r["summary"])

    def test_list_and_test(self):
        self.settings()
        self.save()
        r = run([PY, os.path.join(SCRIPTS, "cloud.py"), "list", self.p.alibi], env=self.p.env())
        self.assertIn("AT RISK", r.stdout, r.stderr)
        r = run([PY, os.path.join(SCRIPTS, "cloud.py"), "test"], env=self.p.env())
        self.assertIn("Cloud saving works.", r.stdout, r.stderr)

    def test_bad_key_does_not_break_the_save(self):
        self.settings(key="wrong")
        out = self.save()
        self.assertIn("Could not save this run to the cloud (401)", out)
        self.assertIn("still saved on this computer", out)
        self.assertTrue(os.path.isdir(os.path.join(self.p.alibi, "runs")))

    def test_no_connection_does_not_break_the_save(self):
        self.settings(url="http://127.0.0.1:9")
        out = self.save()
        self.assertIn("Could not save this run to the cloud (no connection)", out)

    def test_each_project_has_its_own_runs(self):
        self.settings()
        self.save()
        other = Project(); other.start_run()
        try:
            open(os.path.join(other.alibi, "review.json"), "w").write('{"verdict": "OK"}')
            env = self.p.env()  # same HOME, so the same settings file
            run([PY, os.path.join(SCRIPTS, "runs.py"), "save", other.alibi], env=env)
            keys = {r["project_key"] for r in self.fake.rows}
            self.assertEqual(len(keys), 2, "two projects, two keys")
            r = run([PY, os.path.join(SCRIPTS, "cloud.py"), "list", other.alibi], env=env)
            self.assertIn("OK", r.stdout)
            self.assertNotIn("AT RISK", r.stdout)  # the first project's run isn't listed here
        finally:
            other.close()

    def test_share_and_join(self):
        self.settings()
        self.save()
        k = run([PY, os.path.join(SCRIPTS, "cloud.py"), "key", self.p.alibi], env=self.p.env()).stdout.strip()
        self.assertTrue(k.startswith("proj_"), k)
        other = Project(); other.start_run()
        try:
            r = run([PY, os.path.join(SCRIPTS, "cloud.py"), "join", k, other.alibi], env=self.p.env())
            self.assertIn("now uses the shared key", r.stdout, r.stderr)
            r = run([PY, os.path.join(SCRIPTS, "cloud.py"), "list", other.alibi], env=self.p.env())
            self.assertIn("AT RISK", r.stdout)  # sees the shared project's run
        finally:
            other.close()

    def test_turning_off_keeps_project_keys(self):
        self.settings()
        self.save()
        path = os.path.join(self.p.tmp, ".alibi", "cloud.json")
        before = json.load(open(path))["projects"]
        code = ("import sys; sys.path.insert(0, %r); import cloud; "
                "cloud.save_settings({**cloud.settings(), 'on': False, 'url': 'https://x.supabase.co', 'key': 'k'})") % SCRIPTS
        r = run([PY, "-c", code], env=self.p.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.load(open(path))["projects"], before)

    def test_dashboard_page_has_settings_filled_in(self):
        self.settings()
        r = run([PY, os.path.join(SCRIPTS, "cloud.py"), "dashboard", self.p.alibi], env=self.p.env(BROWSER="true"))
        self.assertEqual(r.returncode, 0, r.stderr)
        page = open(r.stdout.strip().splitlines()[0], encoding="utf-8").read()
        self.assertIn("proj_", page)
        self.assertIn("Project Runs", page)
        self.assertNotIn("__SETTINGS__", page)
        # The page must call the database as the signed-in user, not with the public key alone.
        self.assertIn('"token": "%s"' % TOKEN, page)
        self.assertIn("token:(PRE&&PRE.token)", page)
        self.assertIn("'Bearer '+(s.token||s.key)", page)


if __name__ == "__main__":
    unittest.main()
