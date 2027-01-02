#!/usr/bin/env python3
"""Serve the Alibi review page on localhost so its Redo button can start the agent directly.

  serve.py [ALIBI_DIR] [--no-open]

The page works as a plain file too; then Redo gives a command to paste instead.
Redo runs `claude -p "/alibi:redo <box> <note>"` in the project, with file edits allowed
and shell limited to git and python3. If the run was made in Codex (.alibi/host says "codex"),
it runs `codex exec --sandbox workspace-write` with the alibi-redo skill instead. Stops after 2 hours without requests.
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, re, os, shutil, subprocess, sys, threading, time, webbrowser
from findcli import find_codex  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from localonly import own_page

args = [a for a in sys.argv[1:] if not a.startswith("--")]
D = os.path.abspath(args[0] if args else ".alibi")
PROJ = os.path.dirname(D)
HERE = os.path.dirname(os.path.abspath(__file__))
state = {"proc": None, "box": None, "started": 0, "last": time.time(), "finishing": False, "finish_note": ""}
LOG = os.path.join(D, "redo.log")

def host():
    try: return open(os.path.join(D, "host")).read().strip() or "claude"
    except Exception: return "claude"

def activity():
    """Last thing the background agent did, in plain words, from its stream-json log."""
    last, result = "", None
    if not os.path.exists(LOG):
        return last, result
    for line in open(LOG, errors="replace"):
        try:
            ev = json.loads(line)
        except Exception:
            continue
        if ev.get("type") == "assistant":
            for c in (ev.get("message") or {}).get("content") or []:
                if c.get("type") == "tool_use":
                    i = c.get("input") or {}
                    name = c.get("name", "")
                    what = i.get("file_path") or i.get("path") or i.get("description") or i.get("command") or i.get("pattern") or ""
                    what = os.path.basename(what) if (i.get("file_path") or i.get("path")) else str(what)
                    verb = {"Edit": "Editing", "Write": "Writing", "Read": "Reading", "Bash": "Running", "Grep": "Searching",
                            "Glob": "Looking for files", "Task": "Starting reviewer", "Agent": "Starting reviewer"}.get(name, name)
                    last = (verb + " " + what).strip()[:90]
                elif c.get("type") == "text" and c.get("text", "").strip():
                    last = c["text"].strip().split("\n")[0][:90]
        elif ev.get("type") == "result":
            result = str(ev.get("result") or "")[:600]
        elif str(ev.get("type", "")).startswith("item.") and isinstance(ev.get("item"), dict):
            it = ev["item"]  # codex exec --json
            k = it.get("type") or it.get("item_type") or ""
            if k == "command_execution":
                last = ("Running " + str(it.get("command", "")))[:90]
            elif k == "file_change":
                ch = it.get("changes") or []
                last = ("Editing " + ", ".join(os.path.basename(str(c.get("path", ""))) for c in ch if isinstance(c, dict)))[:90]
            elif k in ("agent_message", "assistant_message") and str(it.get("text", "")).strip():
                last = str(it["text"]).strip().split("\n")[0][:90]
                if ev.get("type") == "item.completed": result = str(it["text"])[:600]
    return last, result

def reviewed_since_redo():
    rj = os.path.join(D, "review.json")
    return os.path.exists(rj) and os.path.getmtime(rj) >= state["started"] - 1


def finish_review():
    """The redo's agent has stopped. If it did not get to review its own change (Codex's and Antigravity's
    safety checks sometimes block that step, and their sandboxes can hide the reviewer CLIs), run the rest of
    the review from here: this server was started by the user, outside any sandbox. It runs the same
    reviewers, with the same settings, that the agent would have run."""
    p = state["proc"]
    try:
        p.wait()
        h = host()
        if reviewed_since_redo() or h == "claude":
            return  # Claude Code's reviewers can be subagents, which only Claude Code itself can run
        state["finishing"] = True
        with open(LOG, "a") as log:
            log.write("\n\nThe agent stopped without a new review. Alibi is running your reviewers itself.\n"); log.flush()
            steps = [["run.py", "stop", D], ["run.py", "diff", D], ["run.py", "panel", D, "--host", h],
                     ["render.py", D], ["runs.py", "save", D]]
            for s in steps:
                r = subprocess.run([sys.executable, os.path.join(HERE, s[0]), *s[1:]], cwd=PROJ, stdout=log,
                                   stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
                if r.returncode != 0:
                    state["finish_note"] = f"Alibi could not finish the review itself ({s[0]} {s[1] if len(s) > 2 else ''} failed). See .alibi/redo.log."
                    return
    except Exception as e:
        state["finish_note"] = f"Alibi could not finish the review itself: {e}"
    finally:
        state["finishing"] = False
        state["pending"] = False


def watch_redo():
    # "pending" covers the moment between the agent stopping and this server deciding whether to review:
    # the page must never see "not running, not reviewed" in that gap.
    state.update(finishing=False, finish_note="", pending=True)
    threading.Thread(target=finish_review, daemon=True).start()


def status():
    p = state["proc"]
    running = bool(p and p.poll() is None) or state["finishing"] or state.get("pending", False)
    tail = ""
    if os.path.exists(LOG):
        tail = open(LOG, errors="replace").read()[-1500:]
    act, result = activity()
    if state["finishing"]:
        act = "the agent is done; Alibi is running your reviewers on the change"
    if state["finish_note"]:
        result = state["finish_note"]
    # A redo can finish without its review (the agent's own approval check may block it, or it may stop early).
    # Then the page still shows the verdict from before the change, so it has to say so.
    reviewed = None
    if p and not running and state["started"]:
        reviewed = reviewed_since_redo()
    return {"reviewed": reviewed, "review_cmd": {"codex": "$alibi-review", "antigravity": "/alibi-review"}.get(host(), "/alibi:review"),
            "running": running, "box": state["box"], "doing": act, "result": result, "code": None if running or not p else p.returncode,
            "seconds": int(time.time() - state["started"]) if state["started"] else 0, "log": tail,
            "claude": bool(find_codex() if host() == "codex" else shutil.which("agy") if host() == "antigravity" else shutil.which("claude")),
            "host": host()}

def start_redo(box, note):
    if state["proc"] and state["proc"].poll() is None:
        return False, "A redo is already running."
    note = " ".join(note.split())[:2000]
    if host() == "codex":
        return start_redo_codex(box, note)
    if host() == "antigravity":
        return start_redo_agy(box, note)
    exe = shutil.which("claude")
    if not exe:
        return False, "Claude Code (the claude command) was not found on this computer."
    prompt = (f"/alibi:redo {box} {note}\n\nThis was started from the review page, so nobody is watching: "
              "do not ask questions, keep the current code (no rollback), and finish by running alibi:review "
              "but do not open a browser.")
    argv = [exe, "-p", prompt, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
            "--allowedTools", "Read,Edit,Write,Glob,Grep,Task,Bash(git:*),Bash(python3:*),Bash(python:*)"]
    log = open(LOG, "w")
    log.write(f"Redo {box}: {note}\n\n"); log.flush()
    state.update(proc=subprocess.Popen(argv, cwd=PROJ, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL),
                 box=box, started=time.time())
    watch_redo()
    return True, "started"

def start_redo_agy(box, note):
    exe = shutil.which("agy")
    if not exe:
        return False, "Antigravity (the agy command) was not found on this computer."
    prompt = (f"/alibi-redo {box} {note}\n\nThis was started from the review page, so nobody is watching: do not ask "
              "questions, keep the current code (no rollback), and finish by running the alibi-review skill but do not "
              "open a browser.")
    argv = [exe, "-p", prompt, "--mode", "auto"]
    log = open(LOG, "w")
    log.write(f"Redo {box}: {note}\n\n"); log.flush()
    state.update(proc=subprocess.Popen(argv, cwd=PROJ, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL),
                 box=box, started=time.time())
    watch_redo()
    return True, "started"


def start_redo_codex(box, note):
    exe = find_codex()
    if not exe:
        return False, "Codex (the codex command) was not found on this computer."
    prompt = (f"Use the alibi-redo skill with these arguments: {box} {note}\n\nThis was started from the review page, "
              "so nobody is watching: do not ask questions, keep the current code (no rollback), and finish by running "
              "the alibi-review skill but do not open a browser.")
    argv = [exe, "exec", "--sandbox", "workspace-write", "--json", prompt]
    log = open(LOG, "w")
    log.write(f"Redo {box}: {note}\n\n"); log.flush()
    state.update(proc=subprocess.Popen(argv, cwd=PROJ, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL),
                 box=box, started=time.time())
    watch_redo()
    return True, "started"

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def local(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")
    def send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store"); self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        state["last"] = time.time()
        if not self.local(): return self.send(403, "{}")
        path = self.path.split("?")[0]
        if path in ("/", "/review.html"):
            f = os.path.join(D, "review.html")
            return self.send(200, open(f, "rb").read(), "text/html; charset=utf-8")
        if path == "/runs/index.html" and os.path.exists(os.path.join(D, "runs", "index.html")):
            return self.send(200, open(os.path.join(D, "runs", "index.html"), "rb").read(), "text/html; charset=utf-8")
        if path == "/alibi/status":
            return self.send(200, json.dumps(status()))
        self.send(404, "{}")
    def do_POST(self):
        state["last"] = time.time()
        if not own_page(self.headers) or self.path != "/alibi/redo": return self.send(403, "{}")
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            box = str(d.get("box", ""))
            if not re.fullmatch(r"(?:[gadc]|flag)\d+", box):
                return self.send(400, json.dumps({"ok": False, "msg": "bad box id"}))
            ok, msg = start_redo(box, str(d.get("note", "")))
            self.send(200 if ok else 409, json.dumps({"ok": ok, "msg": msg}))
        except Exception as e:
            self.send(400, json.dumps({"ok": False, "msg": str(e)}))

def main():
    srv = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("ALIBI_PORT", "0"))), H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    open(os.path.join(D, "serve.url"), "w").write(url)
    print("Alibi review: " + url, flush=True)
    if "--no-open" not in sys.argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from openurl import open_url
        if not open_url(url):
            print('Could not open a browser. Open this link yourself: ' + url, flush=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    while time.time() - state["last"] < 7200 or (state["proc"] and state["proc"].poll() is None):
        time.sleep(5)
    srv.shutdown()

if __name__ == "__main__":
    main()
