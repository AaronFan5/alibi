#!/usr/bin/env python3
"""Alibi's run bookkeeping, in Python so it works the same in any shell (bash, zsh, PowerShell, cmd).

  run.py begin  [ALIBI_DIR] [--host codex]   start a fresh run: clear the last run's files, start recording
  run.py resume [ALIBI_DIR]                  start recording again (for a redo), keeping the run's files
  run.py stop   [ALIBI_DIR]                  stop recording; for a Codex run, fill in steps from Codex's log
  run.py diff   [ALIBI_DIR]                  save the change set to patch.diff and status.txt
  run.py panel  [ALIBI_DIR] [--deep|--lite] [--host codex]
                                             run every reviewer from the settings at once, then combine
  run.py serve  [ALIBI_DIR]                  start the review page server on its own, print its link, return
                                             (it keeps running after the agent's command ends)
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, shutil, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_FILES = ["run.jsonl", "review.json", "map.jsonl", "patch.diff", "status.txt", "brief.json", "review.html",
             "host", "started_at", "hook_seen", "codex_log_upto", "base"]

# Left out of the change set: Alibi's own folder, and caches that running the tests creates.
LEAVE_OUT = [":(exclude).alibi", ":(exclude,glob)**/__pycache__/**", ":(exclude,glob)**/*.pyc", ":(exclude,glob)**/.pytest_cache/**"]


def touch(p):
    open(p, "a").close()
    os.utime(p, None)


def write(p, text):
    with open(p, "w") as f:
        f.write(text)


def git(proj, *a, env=None):
    # Snapshots made where .git can't be written (an agent's sandbox) live in .alibi/objects: let git read them.
    extra = os.path.join(proj, ".alibi", "objects")
    if os.path.isdir(extra) and "GIT_OBJECT_DIRECTORY" not in (env or {}):
        env = dict(env or os.environ)
        env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = os.pathsep.join(
            [extra] + ([env["GIT_ALTERNATE_OBJECT_DIRECTORIES"]] if env.get("GIT_ALTERNATE_OBJECT_DIRECTORIES") else []))
    try:
        r = subprocess.run(["git", *a], cwd=proj, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env)
        return r.returncode, r.stdout
    except FileNotFoundError:
        return 127, ""


def exclude(proj):
    """Keep .alibi/ out of git status, without touching the user's .gitignore."""
    code, out = git(proj, "rev-parse", "--git-path", "info/exclude")
    if code != 0 or not out.strip():
        return
    p = os.path.join(proj, out.strip())
    try:
        cur = open(p).read() if os.path.exists(p) else ""
        if ".alibi/" not in cur.split():
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "a") as f:
                f.write(("" if cur.endswith("\n") or not cur else "\n") + ".alibi/\n")
    except OSError:
        pass


def snapshot(proj):
    """Store the working tree as it is right now (tracked, changed and new files, minus ignored ones)
    as a git tree, without touching the user's index or making a commit. Returns the tree id or ''."""
    import tempfile
    fd, idx = tempfile.mkstemp(prefix="alibi-index-")
    os.close(fd)
    os.remove(idx)
    env = dict(os.environ, GIT_INDEX_FILE=idx)
    try:
        if git(proj, "rev-parse", "--verify", "-q", "HEAD")[0] == 0:
            git(proj, "read-tree", "HEAD", env=env)
        c1, _ = git(proj, "add", "-A", "--", ".", env=env)  # .alibi/ is left out of the diff later
        code, out = git(proj, "write-tree", env=env)
        if c1 == 0 and code == 0 and out.strip():
            return out.strip()
        # .git could not be written (some agents sandbox it). Keep the snapshot's objects in .alibi instead.
        code, real = git(proj, "rev-parse", "--git-path", "objects")
        if code != 0 or not real.strip():
            return ""
        mine = os.path.join(proj, ".alibi", "objects")
        os.makedirs(mine, exist_ok=True)
        env2 = dict(env, GIT_OBJECT_DIRECTORY=mine,
                    GIT_ALTERNATE_OBJECT_DIRECTORIES=os.path.abspath(os.path.join(proj, real.strip())))
        try:
            os.remove(idx)
        except OSError:
            pass
        if git(proj, "rev-parse", "--verify", "-q", "HEAD")[0] == 0:
            git(proj, "read-tree", "HEAD", env=env2)
        c1, _ = git(proj, "add", "-A", "--", ".", env=env2)
        code, out = git(proj, "write-tree", env=env2)
        return out.strip() if c1 == 0 and code == 0 else ""
    finally:
        try:
            os.remove(idx)
        except OSError:
            pass


def begin(d, host):
    os.makedirs(d, exist_ok=True)
    shutil.rmtree(os.path.join(d, "reviews"), ignore_errors=True)
    shutil.rmtree(os.path.join(d, "objects"), ignore_errors=True)
    for f in RUN_FILES:
        try:
            os.remove(os.path.join(d, f))
        except FileNotFoundError:
            pass
    touch(os.path.join(d, "active"))
    if host != "claude":
        write(os.path.join(d, "host"), host + "\n")
    write(os.path.join(d, "started_at"), str(int(time.time())) + "\n")
    proj = os.path.dirname(os.path.abspath(d))
    exclude(proj)
    # Remember the files as they are now, so edits made before the run aren't blamed on the agent.
    base = snapshot(proj)
    if base:
        write(os.path.join(d, "base"), base + "\n")
    print(f"Alibi run started in {d} (recording steps).")


def resume(d):
    os.makedirs(d, exist_ok=True)
    touch(os.path.join(d, "active"))
    write(os.path.join(d, "started_at"), str(int(time.time())) + "\n")
    print("Recording again.")


def stop(d):
    try:
        os.remove(os.path.join(d, "active"))
    except FileNotFoundError:
        pass
    host = (open(os.path.join(d, "host")).read().strip() if os.path.exists(os.path.join(d, "host")) else "claude")
    if host == "codex":
        subprocess.run([sys.executable, os.path.join(HERE, "codex_log.py"), d])
    print("Recording stopped.")


def diff(d):
    proj = os.path.dirname(os.path.abspath(d))
    base = open(os.path.join(d, "base")).read().strip() if os.path.exists(os.path.join(d, "base")) else ""
    now = snapshot(proj) if base else ""
    if base and not now:
        # Never hand reviewers an empty change set as if nothing changed.
        print("Could not save the change set: git could not store a snapshot of the project (no permission to write "
              "in .git or .alibi?). Run this command again outside the sandbox, then continue.")
        return 1
    if base and now:
        # Only what changed during the run, including new files.
        code, patch = git(proj, "diff", base, now, "--", ".", *LEAVE_OUT)
    else:
        code, patch = git(proj, "diff", "HEAD", "--", ".", *LEAVE_OUT)
    if code != 0 and not patch:
        print("Could not save the change set: git diff failed. Run this command again outside the sandbox, then continue.")
        return 1
    scode, status = git(proj, "status", "--short", "--", ".", *LEAVE_OUT)
    changed = [l for l in status.splitlines() if l[:2].strip() and not l.startswith("??")]
    if not patch.strip() and ((changed and not base) or scode != 0):
        # git says files changed but gave no diff (seen inside an agent's sandbox): never review that as "no changes".
        print("Could not save the change set: git reported changed files but returned no diff. "
              "Run this command again outside the sandbox, then continue.")
        return 1
    write(os.path.join(d, "patch.diff"), patch)
    write(os.path.join(d, "status.txt"), status)
    files = len([l for l in patch.splitlines() if l.startswith("diff --git")])
    new = len([l for l in status.splitlines() if l.startswith("??")])
    print(f"Saved the change set: {files} changed file(s), {new} new untracked file(s) listed in status.txt.")


def panel(d, force, host):
    import panel as P
    revs, rule = P.plan(d, force, host)
    shutil.rmtree(os.path.join(d, "reviews"), ignore_errors=True)
    os.makedirs(os.path.join(d, "reviews"), exist_ok=True)
    todo = []
    for r in revs:
        if r.get("agent"):
            # A Claude Code subagent: the Claude skill runs these itself, a script can't.
            print(f"{r['name']}: skipped here (runs as a Claude Code subagent)")
            continue
        if r.get("note"):
            print(f"{r['name']}: note: {r['note']}")
        todo.append(r)
    print(f"Running {len(todo)} reviewer(s) at once. Each can take several minutes.", flush=True)
    threads = [threading.Thread(target=P.ext, args=(d, r["name"], r.get("tool") or "custom", r.get("model") or None, r.get("cmd"), r.get("effort") or None))
               for r in todo]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    P.combine(d)
    try:
        j = json.load(open(os.path.join(d, "review.json")))
        print("Combined verdict:", j.get("verdict"))
    except Exception:
        pass


def serve(d):
    """Start serve.py detached from this process, so an agent that cleans up its commands' children
    (Codex does) doesn't take the review page down with it."""
    url_file = os.path.join(d, "serve.url")
    try:
        os.remove(url_file)
    except FileNotFoundError:
        pass
    log = open(os.path.join(d, "serve.log"), "w")
    argv = [sys.executable, os.path.join(HERE, "serve.py"), d]
    kw = dict(stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, cwd=os.path.dirname(os.path.abspath(d)))
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            # Also leave the agent's job object, if it lets us, so closing the job doesn't kill the server.
            subprocess.Popen(argv, creationflags=flags | 0x01000000, **kw)  # CREATE_BREAKAWAY_FROM_JOB
        except OSError:
            subprocess.Popen(argv, creationflags=flags, **kw)
    else:
        subprocess.Popen(argv, start_new_session=True, **kw)
    for _ in range(100):
        if os.path.exists(url_file):
            url = open(url_file).read().strip()
            if url:
                print("Alibi review: " + url)
                print("If the link stops working, open the file instead: " + os.path.abspath(os.path.join(d, "review.html")))
                return 0
        time.sleep(0.1)
    print("The review server did not start (see .alibi/serve.log). Open the file instead: "
          + os.path.abspath(os.path.join(d, "review.html")))
    return 1


def main(a):
    if not a or a[0] not in ("begin", "resume", "stop", "diff", "panel", "serve"):
        print(__doc__)
        return 1
    host = "claude"
    if "--host" in a:
        i = a.index("--host")
        host = a[i + 1] if i + 1 < len(a) else "claude"
        a = a[:i] + a[i + 2:]
    force = "opus" if "--deep" in a else ("sonnet" if "--lite" in a else None)
    pos = [x for x in a[1:] if not x.startswith("--")]
    d = pos[0] if pos else ".alibi"
    r = {"begin": lambda: begin(d, host), "resume": lambda: resume(d), "stop": lambda: stop(d),
     "diff": lambda: diff(d), "panel": lambda: panel(d, force, host if "--host" in sys.argv else None),
     "serve": lambda: serve(d)}[a[0]]()
    return r or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
