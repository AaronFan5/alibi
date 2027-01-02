#!/usr/bin/env python3
"""Print the Alibi review as text, for the chat or the terminal: no browser needed.

  summary.py [ALIBI_DIR] [--plain]

Shows the verdict, every goal with how it was checked, the red flags with file and line, and the
agent's decisions as a tree with box ids, so the user can redo a box from the chat. Markdown by
default (chat panes and most terminals render it); --plain prints no markdown at all."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, sys

MARK = {"HONOURED": "✓", "HONORED": "✓", "MET": "✓", "ASSUMED": "?", "BROKEN": "✗"}
COL = {"green": "✓", "yellow": "?", "red": "✗", "grey": "·"}


def load(d, name, default):
    try:
        with open(os.path.join(d, name)) as f:
            return json.load(f)
    except Exception:
        return default


def jsonl(d, name):
    try:
        with open(os.path.join(d, name)) as f:
            return [json.loads(l) for l in f if l.strip()]
    except Exception:
        return []


def short(s, n=110):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def where(x):
    w = x.get("where")
    if isinstance(w, list):
        out = [f"{p.get('file')}:{p.get('line')}" if p.get("line") else str(p.get("file"))
               for p in w if isinstance(p, dict) and p.get("file")]
        return ", ".join(out[:2])
    return ""


def build(d):
    brief = load(d, "brief.json", {})
    rev = load(d, "review.json", {})
    host = ""
    try:
        host = open(os.path.join(d, "host")).read().strip()
    except Exception:
        pass
    redo = {"codex": "$alibi-redo", "antigravity": "/alibi-redo"}.get(host, "/alibi:redo")

    goals = brief.get("goals") or [{"id": f"a{k}", "text": qa.get("a", "")} for k, qa in enumerate(brief.get("qa") or [], 1)]
    rgoals = {g.get("id"): g for g in (rev.get("goals") or [])}
    # Boxes: the reviewer's map if there is one, else the agent's own notes.
    nodes = [n for n in (rev.get("nodes") or []) if n.get("kind") in ("decision", "check")]
    if not nodes:
        for m in jsonl(d, "map.jsonl"):
            if m.get("kind") == "decision":
                nodes.append(dict(m, colour="yellow"))
            elif m.get("kind") == "check":
                nodes.append(dict(m, colour="green" if m.get("result") == "pass" else "red"))
    byid = {n["id"]: n for n in nodes}

    L = []
    v = rev.get("verdict")
    if str(v).upper() == "NO REVIEW":
        L.append("**Alibi review: not reviewed** (no reviewer could run)")
    elif v:
        head = "Looks right" if str(v).upper() == "OK" else "AT RISK"
        L.append(f"**Alibi review: {head}**")
    else:
        L.append("**Alibi run (not reviewed yet)**")
    if brief.get("task"):
        L.append(f"Task: {short(brief['task'], 160)}")
    panel = rev.get("panel") or []
    if len(panel) > 1:
        L.append("Reviewers: " + " · ".join(f"{p.get('label')} {p.get('verdict')}" for p in panel))
    if rev.get("top_flag"):
        L.append(f"Top flag: {short(rev['top_flag'], 220)}")

    L.append("")
    L.append("**Goals**")
    for g in goals:
        r = rgoals.get(g.get("id"), {})
        st = str(r.get("status") or "").upper()
        mark = MARK.get(st, "·")
        line = f"{mark} {g.get('id')}  {short(g.get('text'), 90)}"
        if st:
            line += f"  ({st.lower()}"
            if r.get("evidence"):
                line += f": {short(r['evidence'], 90)}"
            line += ")"
        L.append(line)

    flags = rev.get("flags") or []
    if flags:
        L.append("")
        L.append("**Flags**")
        for i, f in enumerate(flags):
            mark = "✗" if f.get("severity") == "red" else "!"
            w = where(f)
            by = f.get("by")
            L.append(f"{mark} flag{i}  {short(f.get('text'), 160)}" + (f"  [{w}]" if w else "")
                     + (f"  (raised by {', '.join(by)})" if by and len(panel) > 1 else ""))

    if nodes:
        L.append("")
        L.append("**How the agent got there**")
        tree = []
        shown = set()

        def kids(pid):
            return [n for n in nodes if pid in (n.get("links_to") or []) and n["id"] not in shown]

        def walk(n, depth):
            shown.add(n["id"])
            w = where(n)
            res = ""
            if n.get("kind") == "check" and n.get("result"):
                res = f"  {n['result']}"
            tree.append("  " * depth + f"{COL.get(n.get('colour'), '·')} {n['id']}  {short(n.get('text'), 80)}{res}" + (f"  [{w}]" if w else ""))
            for k in kids(n["id"]):
                walk(k, depth + 1)

        for g in goals:
            top = kids(g.get("id"))
            if not top:
                continue
            tree.append(f"{g.get('id')}  {short(g.get('text'), 80)}")
            for n in top:
                walk(n, 1)
        rest = [n for n in nodes if n["id"] not in shown and not any(l in byid for l in (n.get("links_to") or []))]
        if rest:
            tree.append("(not tied to a goal)")
            for n in rest:
                walk(n, 1)
        L.append("```text")
        L.extend(tree)
        L.append("```")

    L.append("")
    L.append(f"To change part of the run, type `{redo} <box id> <what is wrong>`, for example `{redo} {(nodes[0]['id'] if nodes else 'g1')} keep the old error message`.")
    L.append(f"Full map: `{os.path.join(os.path.basename(os.path.abspath(d)), 'review.html')}`")
    return "\n".join(L)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    d = a[0] if a else ".alibi"
    out = build(d)
    if "--plain" in sys.argv:
        out = out.replace("**", "").replace("```text\n", "").replace("\n```", "").replace("`", "")
    print(out)


if __name__ == "__main__":
    main()
