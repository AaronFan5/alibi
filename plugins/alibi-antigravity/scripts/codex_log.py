#!/usr/bin/env python3
"""Rebuild .alibi/run.jsonl from OpenAI Codex's own session log.

  codex_log.py [ALIBI_DIR] [--session FILE] [--force]

Codex can run Alibi's step hook, but plugin hooks need the user to trust them first, and
they may not run at all. Codex always writes a session log ("rollout") under
$CODEX_HOME/sessions (default ~/.codex/sessions). This finds the session for this project
that covers the run and writes one run.jsonl line per tool call, in the same format as the hook.

It does nothing if the hook recorded steps during this run (.alibi/hook_seen is newer than the
run's start), unless --force is given. Otherwise it appends the run's steps to run.jsonl, and
remembers the last one it added (.alibi/codex_log_upto) so running it again adds only newer steps.
Never edits project files.
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import glob, json, os, sys, time
from datetime import datetime


def parse_args(a):
    force = "--force" in a
    session = None
    if "--session" in a:
        i = a.index("--session"); session = a[i + 1]; a = a[:i] + a[i + 2:]
    a = [x for x in a if not x.startswith("--")]
    return os.path.abspath(a[0] if a else ".alibi"), session, force


def read_jsonl(path):
    out = []
    try:
        with open(path, errors="replace") as f:
            for l in f:
                l = l.strip()
                if not l:
                    continue
                try:
                    out.append(json.loads(l))
                except Exception:
                    pass
    except Exception:
        pass
    return out


def session_cwd(lines):
    for ln in lines[:20]:
        p = ln.get("payload") if isinstance(ln.get("payload"), dict) else ln
        if ln.get("type") == "session_meta" or (isinstance(p, dict) and "cwd" in p and "id" in p):
            if isinstance(p, dict) and p.get("cwd"):
                return os.path.abspath(p["cwd"])
    for ln in lines[:50]:
        p = ln.get("payload") if isinstance(ln.get("payload"), dict) else {}
        if ln.get("type") == "turn_context" and p.get("cwd"):
            return os.path.abspath(p["cwd"])
    return None


def under(path, root):
    path, root = os.path.abspath(path), os.path.abspath(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def is_helper(lines):
    """Sessions Codex starts on its own behalf for the same folder, which are not the agent's work:
    its approval helper (a "subagent" session) and Alibi's own Codex reviewer."""
    for ln in lines[:80]:
        p = ln.get("payload") if isinstance(ln.get("payload"), dict) else ln
        if ln.get("type") == "session_meta" or (isinstance(p, dict) and "cwd" in p and "id" in p):
            src = p.get("source") if isinstance(p, dict) else None
            if isinstance(src, dict) and "subagent" in src:
                return True
        if "You are one reviewer on a panel" in json.dumps(ln)[:20000]:
            return True
    return False


def last_ts(lines, fallback):
    for ln in reversed(lines[-200:]):
        t = ts(ln)
        if t is not None:
            return t
    return fallback


def find_session(proj, since):
    """The session for this run: the one in the project (or a subfolder) that was written to most recently,
    going by its last entry. A file's modified time is no guide: on Windows it stays at the session's start
    while the session runs. A session in a parent folder is used only if there is none in the project."""
    home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
    files = glob.glob(os.path.join(home, "sessions", "**", "*.jsonl"), recursive=True)
    files.sort(key=lambda f: os.path.getmtime(f), reverse=True)
    here, parent = [], []
    for f in files[:60]:
        lines = read_jsonl(f)
        cwd = session_cwd(lines[:60])
        if not cwd or is_helper(lines):
            continue
        last = last_ts(lines, os.path.getmtime(f))
        if last < since - 60:
            continue
        if under(cwd, proj):
            here.append((last, f))
        elif under(proj, cwd):
            parent.append((last, f))
    best = here or parent
    return max(best)[1] if best else None


def ts(ln):
    t = ln.get("timestamp")
    if not t:
        return None
    try:
        return datetime.fromisoformat(str(t).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def args_of(item):
    a = item.get("arguments")
    if isinstance(a, str):
        try:
            return json.loads(a)
        except Exception:
            return {"raw": a}
    return a if isinstance(a, dict) else {}


def command_text(a):
    c = a.get("command") if "command" in a else a.get("cmd")
    if isinstance(c, list):
        # ["bash", "-lc", "real command"] -> the real command
        if len(c) >= 3 and c[1] in ("-lc", "-c"):
            return c[2]
        return " ".join(str(x) for x in c)
    return str(c or a.get("raw") or "")


def output_text(o):
    if isinstance(o, str):
        try:
            j = json.loads(o)
            if isinstance(j, dict) and "output" in j:
                return str(j["output"])
        except Exception:
            pass
        return o
    if isinstance(o, dict):
        return str(o.get("output") or o.get("content") or json.dumps(o))
    if isinstance(o, list):
        return "\n".join(str(x.get("text", x)) if isinstance(x, dict) else str(x) for x in o)
    return "" if o is None else str(o)


def patch_files(p):
    return [l.split(":", 1)[1].strip() for l in str(p).splitlines()
            if l.startswith(("*** Update File:", "*** Add File:", "*** Delete File:"))]


def convert(lines, since, upto=None):
    """Tool calls from a Codex rollout, oldest first, as run.jsonl records (and the newest timestamp seen).
    Calls at or before `upto` were imported earlier and are skipped."""
    calls, outs, order = {}, {}, []
    for ln in lines:
        t = ts(ln)
        if since and t is not None and t < since - 5:
            continue
        if upto is not None and t is not None and t <= upto:
            continue
        it = ln.get("payload") if isinstance(ln.get("payload"), dict) else ln
        if ln.get("type") not in (None, "response_item") or not isinstance(it, dict):
            continue
        kind = it.get("type")
        cid = it.get("call_id") or it.get("id") or str(len(order))
        if kind == "function_call":
            name = it.get("name", "")
            a = args_of(it)
            if name in ("shell", "shell_command", "exec_command", "container.exec", "local_shell"):
                rec = {"tool": "Bash", "what": command_text(a), "why": a.get("justification") or "", "edit": None}
            elif name == "apply_patch":
                p = a.get("input") or a.get("patch") or a.get("raw") or ""
                rec = {"tool": "apply_patch", "what": ", ".join(patch_files(p)) or "patch", "why": "", "edit": str(p)[:600]}
            else:
                rec = {"tool": name, "what": json.dumps(a)[:500], "why": "", "edit": None}
        elif kind == "custom_tool_call":
            name = it.get("name", "")
            p = it.get("input") or ""
            if name == "apply_patch":
                rec = {"tool": "apply_patch", "what": ", ".join(patch_files(p)) or "patch", "why": "", "edit": str(p)[:600]}
            else:
                rec = {"tool": name, "what": str(p)[:500], "why": "", "edit": None}
        elif kind == "local_shell_call":
            act = it.get("action") or {}
            rec = {"tool": "Bash", "what": command_text(act), "why": "", "edit": None}
        elif kind in ("function_call_output", "custom_tool_call_output", "local_shell_call_output"):
            outs[cid] = output_text(it.get("output"))
            continue
        else:
            continue
        rec["t"] = time.strftime("%H:%M:%S", time.localtime(t)) if t else ""
        rec["_ts"] = t
        calls[cid] = rec
        order.append(cid)
    res, newest = [], upto
    for cid in order:
        r = calls[cid]
        if r["_ts"] is not None:
            newest = r["_ts"] if newest is None else max(newest, r["_ts"])
        res.append({"t": r["t"], "tool": r["tool"], "what": str(r["what"])[:500], "why": str(r["why"])[:300],
                    "edit": r["edit"], "out": outs.get(cid, "")[-1500:]})
    return res, newest


def main():
    d, session, force = parse_args(sys.argv[1:])
    run = os.path.join(d, "run.jsonl")
    since = 0
    try:  # written by the Codex start skill when the run begins
        since = float(open(os.path.join(d, "started_at")).read().strip())
    except Exception:
        brief = os.path.join(d, "brief.json")
        since = os.path.getmtime(brief) if os.path.exists(brief) else 0
    seen = os.path.join(d, "hook_seen")
    if not force and os.path.exists(seen) and os.path.getmtime(seen) >= since:
        print("The step hook recorded this run; nothing to do")
        return
    f = session or find_session(os.path.dirname(d), since)
    if not f:
        print("No Codex session log found for this project. Steps were not recorded.")
        return
    upto_f = os.path.join(d, "codex_log_upto")
    upto = None
    if not force and os.path.exists(upto_f) and os.path.getmtime(upto_f) >= since:
        try: upto = float(open(upto_f).read().strip())
        except Exception: upto = None
    recs, newest = convert(read_jsonl(f), since, upto)
    with open(run, "a") as out:
        for r in recs:
            out.write(json.dumps(r) + "\n")
    if newest is not None:
        open(upto_f, "w").write(str(newest))
    print(f"Recorded {len(recs)} steps from {f}")


if __name__ == "__main__":
    main()
