#!/usr/bin/env python3
"""Project Runs: save each project's Alibi runs to the cloud, and see them on one page.

  cloud.py upload [ALIBI_DIR]     send the latest run (runs.py save does this when cloud saving is on)
  cloud.py dashboard [ALIBI_DIR]  open this project's Project Runs page
  cloud.py list [ALIBI_DIR]       print this project's latest saved runs
  cloud.py test                   check that the settings work
  cloud.py key [ALIBI_DIR]        print this project's key, to share its runs with someone
  cloud.py join KEY [ALIBI_DIR]   use a key someone shared with you for this project
  cloud.py login                  sign in with GitHub (needed before anything is saved to the cloud)
  cloud.py logout                 sign out on this computer

Settings live in ~/.alibi/cloud.json (set them on the /alibi:config page):
  {"on": true, "projects": {"<project folder on this computer>": "<that project's key>"}}
Runs go to Alibi's own cloud unless you add "url" and "key" for a Supabase project of your own.
Every project gets its own random key the first time it saves a run. Only someone with a
project's key can add or read that project's runs. The database side is cloud/schema.sql
in the Alibi repo. On unless turned off in settings, and nothing is sent before the user signs in with GitHub. Uses only the Python standard library."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, re, secrets, sys, urllib.error, urllib.request

PATH = os.path.join(os.path.expanduser("~"), ".alibi", "cloud.json")
# Alibi's own cloud project, used unless you set your own Supabase project in settings.
# A publishable key is meant to be public: on its own it can't read or change anything (see cloud/schema.sql).
DEFAULT_URL = "https://eizrdfhtgcvwkswqctdl.supabase.co"
DEFAULT_KEY = "sb_publishable_mOUqCnWlvo7W_BwCvZXHpw_hTfWwEWx"
MAX_HTML = 2_000_000  # characters; a review page is usually far smaller


def stored():
    """What is saved in ~/.alibi/cloud.json, without the defaults."""
    try:
        with open(PATH, encoding="utf-8") as f:
            c = json.load(f)
    except Exception:
        return {}
    return c if isinstance(c, dict) else {}


def settings():
    """Saved settings, with Alibi's own cloud filled in when no Supabase project of your own is set."""
    c = stored()
    if not (c.get("url") and c.get("key")):
        c["url"], c["key"] = DEFAULT_URL, DEFAULT_KEY
        c["own"] = False
    else:
        c["own"] = True
    return c


def ready(c):
    # On unless it was turned off in settings. Nothing is sent until the user signs in with GitHub.
    return bool(c.get("on", True) and c.get("url") and c.get("key"))


def new_project_key():
    return "proj_" + secrets.token_urlsafe(24)


def project_dir(d):
    return os.path.dirname(os.path.abspath(d))


def save_settings(c):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=2)
    os.replace(tmp, PATH)


def project_key(c, d, create=True):
    """This project's key, made the first time the project saves a run. Kept only on this computer."""
    proj = project_dir(d)
    keys = c.get("projects") if isinstance(c.get("projects"), dict) else {}
    k = keys.get(proj, "")
    if len(k) < 24 and create:
        k = new_project_key()
        fresh = stored()  # re-read, so two projects saving at once don't lose each other's key
        fresh.setdefault("projects", {})
        if not isinstance(fresh["projects"], dict):
            fresh["projects"] = {}
        fresh["projects"][proj] = k
        save_settings(fresh)
        c["projects"] = fresh["projects"]
    return k


NOT_SIGNED_IN = "not signed in: run /alibi:runs login ($alibi-runs login in Codex, /alibi-runs login in Antigravity) to sign in with GitHub"


def call(c, fn, args, timeout=20):
    """Call one of the alibi_* database functions from schema.sql, as the signed-in user."""
    import auth
    tok = auth.token(c)
    if not tok:
        return 401, NOT_SIGNED_IN
    url = c["url"].rstrip("/") + "/rest/v1/rpc/" + fn
    req = urllib.request.Request(url, data=json.dumps(args).encode("utf-8"), method="POST", headers={
        "apikey": c["key"], "Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]
    except (urllib.error.URLError, OSError) as e:
        return 0, str(getattr(e, "reason", e))


def read(d, name, default):
    try:
        with open(os.path.join(d, name), encoding="utf-8") as f:
            return json.load(f) if name.endswith(".json") else f.read()
    except Exception:
        return default


def without_output(html):
    """The review page as it is uploaded: the same page, minus what each command printed.
    Command output is the likeliest place for a password or key to turn up, and the page reads fine without it."""
    m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', html, flags=re.S)
    if not m:
        return html
    try:
        data = json.loads(m.group(2).replace("<\\/", "</"))
        for s in data.get("steps") or []:
            if isinstance(s, dict) and s.get("out"):
                s["out"] = ""
        blob = json.dumps(data).replace("</", "<\\/")
    except Exception:
        return ""  # can't be sure what is in it, so send no page
    return html[:m.start(2)] + blob + html[m.end(2):]


def row(d, c, key):
    d = os.path.abspath(d)
    brief = read(d, "brief.json", {}) or {}
    rev = read(d, "review.json", {}) or {}
    html = without_output(read(d, "review.html", "") or "")
    host = (read(d, "host", "") or "").strip() or "claude"
    panel = ", ".join(str(r.get("label") or r.get("model_label") or "") for r in rev.get("panel", []) if isinstance(r, dict))
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import summary as S
        text = S.build(d).replace(os.path.dirname(d) + os.sep, "")  # no full paths in the cloud (they can hold a user name)
    except Exception:
        text = ""
    task = re.sub(r"\s*\(full report in [^)]*\)\s*$", "", brief.get("task", ""), flags=re.I)
    return {"project_key": key,
            # Only the folder name, never the full path (it can contain your user name).
            "project": os.path.basename(os.path.dirname(d)),
            "task": task[:2000], "verdict": str(rev.get("verdict") or "NO REVIEW"),
            "top_flag": str(rev.get("top_flag") or "")[:1000], "host": host, "panel": panel or str(rev.get("model_label") or rev.get("reviewer", "")),
            "summary": text[:20000], "review": rev, "html": html if len(html) <= MAX_HTML else ""}


def upload(d, quiet=False):
    c = settings()
    if not ready(c):
        return None  # cloud saving is off: nothing to do, say nothing
    import auth
    if not auth.token(c):
        # Not signed in: nothing leaves this computer. Say how to get the project's page, the first three times only.
        seen = os.path.join(os.path.dirname(PATH), "cloud-hint")
        try:
            n = int(open(seen).read().strip() or 0) if os.path.exists(seen) else 0
            if n >= 3:
                return None
            os.makedirs(os.path.dirname(seen), exist_ok=True)
            open(seen, "w").write(str(n + 1))
        except (OSError, ValueError):
            pass
        print("Project Runs: sign in with GitHub once (/alibi:runs login, $alibi-runs login in Codex, /alibi-runs login in Antigravity) "
              "to keep this project's runs online. Nothing was sent. You can turn this off in Alibi's settings.")
        return None
    code, out = call(c, "alibi_add_run", {"p": row(d, c, project_key(c, d))})
    if code in (200, 201, 204):
        print("Saved to the cloud.")
        return True
    print(f"Could not save this run to the cloud ({code or 'no connection'}): {out}. It is still saved on this computer.")
    return False


def need(c):
    if not ready(c):
        sys.exit("Project Runs is turned off. Turn it on in the Alibi settings (/alibi:config, $alibi-config in Codex, /alibi-config in Antigravity), under Project Runs.")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    rest = argv[2:]
    if cmd == "upload":
        upload(rest[0] if rest else ".alibi")
    elif cmd in ("list", "dashboard", "key"):
        d = rest[0] if rest else ".alibi"
        c = settings(); need(c)
        k = project_key(c, d, create=False)
        if cmd == "key":
            if not k:
                sys.exit("This project hasn't saved a run to the cloud yet, so it has no key.")
            print(k)
            print("Anyone with this key who is signed in can see, add and delete this project's runs. Share it only with people you trust.", file=sys.stderr)
            return
        if cmd == "list":
            if not k:
                print("No runs saved for this project yet."); return
            code, out = call(c, "alibi_list_runs", {"project_key": k, "max_rows": 20})
            if code != 200:
                sys.exit(f"Could not reach your Supabase project ({code or 'no connection'}): {out}")
            for r in out or []:
                print(f"{r['created_at'][:16].replace('T', ' ')}  {r['verdict']:10}  {r['task'][:80]}")
            if not out:
                print("No runs saved for this project yet.")
            return
        page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html"), encoding="utf-8").read()
        import auth
        tok = auth.token(c)
        if not tok:
            sys.exit("Not signed in. Run /alibi:runs login (or $alibi-runs login in Codex) first.")
        pre = {"url": c["url"], "key": c["key"], "token": tok, "project_key": k, "project": os.path.basename(project_dir(d))}
        out = os.path.join(os.path.abspath(d), "project-runs.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(page.replace("__SETTINGS__", json.dumps(pre).replace("</", "<\\/")))
        print(out)
        try:
            from openurl import open_url, file_url
            open_url(file_url(out))
        except Exception:
            pass
    elif cmd == "join":
        if not rest or len(rest[0].strip()) < 24:
            sys.exit("Usage: cloud.py join KEY [ALIBI_DIR]  (the key someone shared with you)")
        d = rest[1] if len(rest) > 1 else ".alibi"
        c = stored()
        c.setdefault("projects", {})[project_dir(d)] = rest[0].strip()
        save_settings(c)
        print(f"This project ({os.path.basename(project_dir(d))}) now uses the shared key. Its runs will be saved there.")
    elif cmd == "login":
        import auth
        c = settings()
        try:
            from openurl import open_url
        except Exception:
            import webbrowser
            open_url = webbrowser.open
        s = auth.login(c, open_url)
        print(f"Signed in as {s['login'] or 'your GitHub account'}. Project Runs {'is on' if c.get('on', True) else 'is turned off: turn it on in the Alibi settings'}.")
    elif cmd == "logout":
        import auth
        print("Signed out on this computer." if auth.logout() else "You weren't signed in.")
    elif cmd == "whoami":
        import auth
        print(auth.who() or "Not signed in.")
    elif cmd == "test":
        c = settings(); need(c)
        code, out = call(c, "alibi_list_runs", {"project_key": new_project_key(), "max_rows": 1})
        if code != 200:
            sys.exit(f"Could not reach your Supabase project ({code or 'no connection'}): {out}")
        print("Cloud saving works.")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
