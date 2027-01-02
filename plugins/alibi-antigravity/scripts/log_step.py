#!/usr/bin/env python3
"""PostToolUse hook: append one line per tool call to .alibi/run.jsonl while an Alibi run is active.
Works with Claude Code, Codex and Antigravity, which each send the tool call in their own shape.
Never blocks the agent: any error exits 0 silently."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, sys, time
try:
    ev = json.load(sys.stdin)
    agy = isinstance(ev.get("toolCall"), dict)  # Antigravity: {toolCall: {name, args}, result, error}
    if agy:
        print("{}", flush=True)  # Antigravity expects a JSON object back; {} means "no opinion"
    root = os.environ.get("CLAUDE_PROJECT_DIR") or ev.get("cwd") or os.getcwd()
    d = os.path.join(root, ".alibi")
    if not os.environ.get("CLAUDE_PROJECT_DIR"):
        # Codex passes the shell's cwd, which can be a subfolder: walk up to the run folder.
        r = os.path.abspath(root)
        while not os.path.exists(os.path.join(r, ".alibi", "active")) and os.path.dirname(r) != r:
            r = os.path.dirname(r)
        if os.path.exists(os.path.join(r, ".alibi", "active")):
            d = os.path.join(r, ".alibi")
    if not os.path.exists(os.path.join(d, "active")):
        sys.exit(0)
    if agy:
        tc = ev["toolCall"]
        a = tc.get("args") if isinstance(tc.get("args"), dict) else {}
        ev = dict(ev, tool_name=tc.get("name", ""), tool_response=ev.get("result") if not ev.get("error") else f"{ev.get('result') or ''}\n[error]\n{ev.get('error')}",
                  tool_input={"command": a.get("CommandLine") or a.get("command"),
                              "file_path": a.get("Path") or a.get("AbsolutePath") or a.get("TargetFile") or a.get("path"),
                              "pattern": a.get("Query") or a.get("Pattern") or a.get("query"), "url": a.get("Url") or a.get("url"),
                              "description": a.get("toolSummary") or a.get("Description") or "",
                              "new_string": a.get("Replacement") or a.get("CodeContent") or a.get("Content") or a.get("content")
                                            or "\n...\n".join(str(x.get("Replacement") or x.get("replacement") or x.get("Content") or "")
                                                               for v in a.values() if isinstance(v, list) for x in v if isinstance(x, dict)) or None})
    tool = ev.get("tool_name", "")
    if (tool.startswith("mcp__") and "AskUserQuestion" in tool) or tool == "ask_question":
        sys.exit(0)
    ti = ev.get("tool_input") or {}
    what = ti.get("command") or ti.get("file_path") or ti.get("pattern") or ti.get("path") or ti.get("url") or ti.get("prompt") or ""
    why = ti.get("description") or ""
    out = ev.get("tool_response")
    if isinstance(out, dict) and ("stdout" in out or "stderr" in out):
        out = (out.get("stdout") or "") + (("\n[stderr]\n" + out["stderr"]) if out.get("stderr") else "")
    elif isinstance(out, dict) and isinstance(out.get("content"), str):
        out = out["content"]
    elif not isinstance(out, str):
        out = json.dumps(out)[:4000] if out is not None else ""
    edit = None
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit") or (agy and ti.get("new_string")):
        edit = (ti.get("new_string") or ti.get("content") or "")[:600]
    elif tool == "apply_patch":  # Codex: the patch text is in tool_input.command
        edit = str(ti.get("command") or ti.get("input") or "")[:600]
        files = [l.split(":", 1)[1].strip() for l in str(ti.get("command") or "").splitlines()
                 if l.startswith(("*** Update File:", "*** Add File:", "*** Delete File:"))]
        what = ", ".join(files) or "patch"
    if not why:
        why = ti.get("justification") or ""
    open(os.path.join(d, "hook_seen"), "w").write(str(time.time()))  # tells codex_log.py the hook worked
    with open(os.path.join(d, "run.jsonl"), "a") as f:
        f.write(json.dumps({"t": time.strftime("%H:%M:%S"), "tool": tool, "what": str(what)[:500],
                            "why": str(why)[:300], "edit": edit, "out": out[-1500:]}) + "\n")
except SystemExit:
    raise
except Exception:
    pass
sys.exit(0)
