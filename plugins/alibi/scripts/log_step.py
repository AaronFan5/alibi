#!/usr/bin/env python3
"""PostToolUse hook: append one line per tool call to .alibi/run.jsonl while an Alibi run is active.
Never blocks the agent: any error exits 0 silently."""
import json, os, sys, time
try:
    ev = json.load(sys.stdin)
    root = os.environ.get("CLAUDE_PROJECT_DIR") or ev.get("cwd") or os.getcwd()
    d = os.path.join(root, ".alibi")
    if not os.path.exists(os.path.join(d, "active")):
        sys.exit(0)
    tool = ev.get("tool_name", "")
    if tool.startswith("mcp__") and "AskUserQuestion" in tool:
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
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        edit = (ti.get("new_string") or ti.get("content") or "")[:600]
    with open(os.path.join(d, "run.jsonl"), "a") as f:
        f.write(json.dumps({"t": time.strftime("%H:%M:%S"), "tool": tool, "what": str(what)[:500],
                            "why": str(why)[:300], "edit": edit, "out": out[-1500:]}) + "\n")
except SystemExit:
    raise
except Exception:
    pass
sys.exit(0)
