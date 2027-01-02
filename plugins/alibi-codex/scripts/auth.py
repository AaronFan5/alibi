"""Sign in to Alibi's cloud with GitHub.

The first `login` opens GitHub in your browser. After you approve, Supabase sends the browser back
to a one-time page on this computer (127.0.0.1:54213), which hands Alibi a login. The login is kept in
~/.alibi/session.json and renewed automatically; `logout` deletes it. Alibi never sees your GitHub password.
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import base64, hashlib, json, os, secrets, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = 54213
PATH = os.path.join(os.path.expanduser("~"), ".alibi", "session.json")


def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) and s.get("access_token") else None
    except Exception:
        return None


def save(s):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, PATH)


def logout():
    try:
        os.remove(PATH)
        return True
    except FileNotFoundError:
        return False


def _token(c, grant, body):
    url = c["url"].rstrip("/") + "/auth/v1/token?grant_type=" + grant
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"apikey": c["key"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def _keep(c, t):
    user = t.get("user") or {}
    meta = user.get("user_metadata") or {}
    s = {"url": c["url"], "access_token": t["access_token"], "refresh_token": t["refresh_token"],
         "expires_at": int(t.get("expires_at") or time.time() + int(t.get("expires_in") or 3600)),
         "login": meta.get("user_name") or meta.get("preferred_username") or user.get("email") or ""}
    save(s)
    return s


def token(c):
    """A current access token for this Supabase project, renewed if it is about to run out. None if not signed in."""
    s = load()
    if not s or s.get("url", "").rstrip("/") != c["url"].rstrip("/"):
        return None
    if s["expires_at"] - time.time() > 60:
        return s["access_token"]
    try:
        old = s.get("login", "")
        s = _keep(c, _token(c, "refresh_token", {"refresh_token": s["refresh_token"]}))
        if not s["login"] and old:
            s["login"] = old
            save(s)
        return s["access_token"]
    except Exception:
        return None


def who():
    s = load()
    return (s or {}).get("login") or ""


def login(c, open_browser, timeout=300):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    got = {}
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            ok = "code" in got
            msg = ("Signed in to Alibi. You can close this tab." if ok else
                   "Sign-in didn't finish: " + (got.get("error_description") or got.get("error") or "no code came back") + ".")
            b = f"<!doctype html><meta charset=utf-8><title>Alibi</title><body style='font:16px system-ui;padding:40px;background:#0a0a0b;color:#ededef'><p>{msg}</p>".encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            if self.path.startswith("/cb"):
                done.set()

    try:
        srv = HTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        raise SystemExit(f"Port {PORT} is busy, so the sign-in page can't come back to Alibi. Close whatever uses it and try again.")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    redirect = f"http://127.0.0.1:{PORT}/cb"
    url = (c["url"].rstrip("/") + "/auth/v1/authorize?" + urllib.parse.urlencode(
        {"provider": "github", "redirect_to": redirect, "code_challenge": challenge, "code_challenge_method": "s256"}))
    print("Opening GitHub in your browser to sign in. If it doesn't open, go to:\n" + url, flush=True)
    open_browser(url)
    ok = done.wait(timeout)
    srv.shutdown()
    if not ok:
        raise SystemExit("Sign-in timed out. Run it again when you're ready.")
    if "code" not in got:
        raise SystemExit("Sign-in didn't finish: " + (got.get("error_description") or got.get("error") or "no code came back"))
    try:
        t = _token(c, "pkce", {"auth_code": got["code"], "code_verifier": verifier})
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Sign-in failed ({e.code}): {e.read().decode('utf-8', 'replace')[:300]}")
    return _keep(c, t)
