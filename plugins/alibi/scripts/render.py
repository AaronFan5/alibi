#!/usr/bin/env python3
"""Render .alibi/review.html from brief.json, run.jsonl, map.jsonl, review.json and patch.diff.
Usage: render.py <alibi_dir>. One self-contained HTML file. Works mid-run (live map) and after review."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import html, json, os, sys

D = sys.argv[1] if len(sys.argv) > 1 else ".alibi"


def load(name, default):
    try:
        with open(os.path.join(D, name)) as f:
            return json.load(f)
    except Exception:
        return default


def jsonl(name):
    try:
        with open(os.path.join(D, name)) as f:
            return [json.loads(l) for l in f if l.strip()]
    except Exception:
        return []


brief = load("brief.json", {"task": "", "qa": []})
rev = load("review.json", {})
steps = jsonl("run.jsonl")
mapitems = jsonl("map.jsonl")
try:
    patch = open(os.path.join(D, "patch.diff")).read()
except Exception:
    patch = ""
live = not rev


def goal_list(b):
    """The run's "done means" checklist. Older briefs only have question/answer pairs: each answer is a goal."""
    gs = b.get("goals")
    if gs:
        return [{"id": g.get("id") or f"g{k}", "text": g.get("text", ""), "q": g.get("q", ""), "a": g.get("a", "")}
                for k, g in enumerate(gs, 1)]
    return [{"id": f"a{k}", "text": qa.get("a", ""), "q": qa.get("q", ""), "a": qa.get("a", "")}
            for k, qa in enumerate(b.get("qa", []), 1)]


goals = goal_list(brief)

# ---- build nodes: reviewer's map if present, else the agent's own live map ----
if rev.get("nodes"):
    nodes = rev["nodes"]
    for n in nodes:
        if n.get("kind") == "goal":
            n["kind"] = "answer"
else:
    nodes = []
    for g in goals:
        nodes.append({"id": g["id"], "kind": "answer", "text": g["text"], "colour": "grey", "links_to": [], "steps": None})
    checks = [m for m in mapitems if m["kind"] == "check"]
    for m in mapitems:
        st = [m["step"], m["step"]]
        if m["kind"] == "decision":
            mine = [c for c in checks if m["id"] in c.get("links_to", [])]
            col = "red" if any(c.get("result") != "pass" for c in mine) else ("green" if mine else "yellow")
        else:
            col = "green" if m.get("result") == "pass" else "red"
        nodes.append({"id": m["id"], "kind": m["kind"], "text": m["text"], "colour": col, "links_to": m.get("links_to", []), "steps": st})
    # an answer is green once a passing check backs a decision for it
    for n in nodes:
        if n["kind"] == "answer":
            ds = [d for d in nodes if d["kind"] == "decision" and n["id"] in d["links_to"]]
            cols = [d["colour"] for d in ds]
            n["colour"] = "red" if "red" in cols else ("green" if cols and all(c == "green" for c in cols) else ("yellow" if cols else "grey"))

answers_rev = {a.get("id"): a for a in (rev.get("goals") or rev.get("answers") or [])}
gbyid = {g["id"]: g for g in goals}
gnodes = [n for n in nodes if n["kind"] == "answer"]
for k, n in enumerate(gnodes):
    a = answers_rev.get(n["id"], {})
    g = gbyid.get(n["id"]) or (goals[k] if k < len(goals) and n["id"] not in gbyid else None)
    if g:
        if g.get("q"):
            n.setdefault("q", g["q"])
        if g.get("a"):
            n.setdefault("full", g["a"])
        n.setdefault("goal", g.get("text", ""))
    if a:
        n["status"] = a.get("status")
        n["evidence"] = a.get("evidence")

# ---- where in the code: split the diff into hunks and tie each box to the hunks it touched ----
import re
hunks = []
cur_file = None
for line in patch.split("\n"):
    if line.startswith("diff --git "):
        m = re.match(r"diff --git a/(.*?) b/(.*)$", line)
        cur_file = m.group(2) if m else None
        continue
    if cur_file is None or line.startswith(("index ", "--- ", "+++ ", "new file", "deleted file", "similarity", "rename ", "old mode", "new mode", "\\")):
        continue
    m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)", line)
    if m:
        hunks.append({"id": "h%d" % (len(hunks) + 1), "file": cur_file, "old": int(m.group(1)), "start": int(m.group(2)),
                      "ctx": m.group(3).strip(), "lines": [], "first": None})
        o, n_ = int(m.group(1)), int(m.group(2))
        continue
    if not hunks:
        continue
    h = hunks[-1]
    t = line[:1]
    if t == "+":
        h["lines"].append(["+", n_, line[1:]]); h["first"] = h["first"] or n_; n_ += 1
    elif t == "-":
        h["lines"].append(["-", o, line[1:]]); h["first"] = h["first"] or n_; o += 1
    else:
        h["lines"].append([" ", n_, line[1:]]); o += 1; n_ += 1

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_\.]{4,}")
for h in hunks:
    changed = " ".join(x[2] for x in h["lines"] if x[0] != " ")
    h["words"] = set(WORD.findall(changed)) - {"return", "import", "assert", "False", "self.", "print"}

def where_for(n):
    st = n.get("steps") or []
    txt = [n.get("text", ""), n.get("full", ""), n.get("evidence", "") or ""]
    if st and st[0]:
        for i in range(st[0] - 1, min(st[1], len(steps))):
            txt.append((steps[i].get("what") or "") + " " + (steps[i].get("edit") or ""))
    blob_ = " ".join(txt)
    scored = []
    for h in hunks:
        sc = sum(1 for w in h["words"] if w in blob_)
        base = os.path.basename(h["file"])
        if h["file"] in blob_ or base in blob_:
            sc += 2
        if sc >= 3:
            scored.append((sc, h["id"]))
    scored.sort(reverse=True)
    if not scored:
        return []
    top = scored[0][0]
    return [i for sc, i in scored[:3] if sc >= max(3, top * 0.6)]

def hunk_span(h):
    nums = [x[1] for x in h["lines"] if x[0] != "-"]
    return (min(nums), max(nums)) if nums else (h["start"], h["start"])


def resolve(where):
    """Reviewer-given [{"file","line"}] -> hunk ids. Unknown places are dropped."""
    out = []
    for w in where or []:
        if not isinstance(w, dict):
            continue
        f, ln = str(w.get("file", "")).lstrip("./"), w.get("line")
        cand = [h for h in hunks if h["file"] == f or h["file"].endswith("/" + f) or f.endswith("/" + h["file"])]
        if not cand:
            continue
        try:
            ln = int(ln)
            inside = [h for h in cand if hunk_span(h)[0] <= ln <= hunk_span(h)[1]]
            best = inside[0] if inside else min(cand, key=lambda h: min(abs(ln - hunk_span(h)[0]), abs(ln - hunk_span(h)[1])))
        except (TypeError, ValueError):
            best = cand[0]
        if best["id"] not in out:
            out.append(best["id"])
    return out


for n in nodes:
    given = resolve(n.get("where")) if isinstance(n.get("where"), list) and n["where"] and isinstance(n["where"][0], dict) else None
    n["where"] = given or where_for(n)
# boxes with no steps of their own (answers, reviewer checks) point at the code of the boxes they link to
for n in nodes:
    if not n["where"]:
        if n["kind"] == "answer":
            ds = [d for d in nodes if d["kind"] == "decision" and n["id"] in d.get("links_to", [])]
        else:
            ds = [d for d in nodes if d["id"] in n.get("links_to", [])]
        seen = []
        for d in ds:
            for w in d["where"]:
                if w not in seen:
                    seen.append(w)
        n["where"] = seen[:3]
flags = rev.get("flags", [])
for f in flags:
    fs = f.get("steps") or []
    given = resolve(f.get("where")) if isinstance(f.get("where"), list) else None
    f["where"] = given or where_for({"text": f.get("text", ""), "steps": [min(fs), max(fs)] if fs else None})
HF = {h["id"]: h["file"] for h in hunks}
istest = lambda hid: bool(re.search(r"(^|/)(tests?/|test_)", HF.get(hid, "")))
for x in nodes + flags:
    x["where"] = sorted(x.get("where") or [], key=istest)
for h in hunks:
    h.pop("words", None)
    h["first"] = h["first"] or h["start"]
project_root = os.path.abspath(os.path.join(D, ".."))

snaps = {m["id"]: m.get("snap") for m in mapitems if m["kind"] == "decision"}
data = {
    "task": brief.get("task", ""),
    "live": live,
    "redo_cmd": "$alibi-redo" if (open(os.path.join(D, "host")).read().strip() if os.path.exists(os.path.join(D, "host")) else "") == "codex" else "/alibi:redo",
    "verdict": rev.get("verdict"),
    "top": rev.get("top_flag"),
    "nodes": nodes,
    "flags": flags,
    "phases": rev.get("phases", []),
    "panel": rev.get("panel") or [],
    "rule": rev.get("rule", ""),
    "map_from": rev.get("map_from", ""),
    "steps": [{"n": i + 1, "tool": s.get("tool", ""), "why": s.get("why") or "", "what": (s.get("what") or "")[:600],
               "out": (s.get("out") or "")[-900:], "t": s.get("t", "")} for i, s in enumerate(steps)],
    "redoable": {k: bool(v) for k, v in snaps.items()},
    "patch": patch[:200000],
    "hunks": hunks[:400],
    "project": os.environ.get("ALIBI_PROJECT_NAME") or os.path.basename(project_root),
    "root": "" if os.environ.get("ALIBI_NO_EDITOR_LINKS") else project_root,
}
blob = json.dumps(data).replace("</", "<\\/")

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Alibi review</title>__REFRESH__
<style>
/* Alibi review page. Plain, dense and neutral, in the spirit of GitHub's PR checks and Linear's issue view. */
:root{color-scheme:light dark;
--bg:#ffffff;--paper:#f6f8fa;--ink:#1f2328;--mute:#59636e;--hair:#d1d9e0;--rule:#d1d9e0;--soft:#f6f8fa;
--g:#1a7f37;--y:#9a6700;--r:#cf222e;--k:#818b98;--onY:#fff;--accent:#0969da;
--codebg:#f6f8fa;--codeink:#1f2328;--addbg:#dafbe1;--delbg:#ffebe9;--addink:#116329;--delink:#82071e;--gut:#8c959f}
@media (prefers-color-scheme:dark){:root{
--bg:#0d1117;--paper:#151b23;--ink:#e6edf3;--mute:#9198a1;--hair:#30363d;--rule:#3d444d;--soft:#151b23;
--g:#3fb950;--y:#d29922;--r:#f85149;--k:#6e7681;--onY:#0d1117;--accent:#4493f8;
--codebg:#0d1117;--codeink:#e6edf3;--addbg:#12261e;--delbg:#25171c;--addink:#7ee787;--delink:#ffa198;--gut:#6e7681}}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif;overflow-x:clip}
.mono,code,pre,.code,.diff pre{font-family:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace}
a{color:var(--accent)}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
code{font-size:85%;background:rgba(129,139,152,.15);padding:.15em .4em;border-radius:6px}
/* top bar */
.bar{background:var(--paper);border-bottom:1px solid var(--hair)}
.barin{display:flex;align-items:center;gap:12px;height:52px}
.brand{display:flex;align-items:center;gap:8px;color:var(--ink);text-decoration:none;font-weight:600;font-size:15px}
.logo{width:20px;height:20px;color:var(--ink)}
.logo .glow{display:none}
.crumb{color:var(--mute);font-size:14px;padding-left:12px;border-left:1px solid var(--hair);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sp{flex:1}
.ghost{color:var(--accent);text-decoration:none;font-size:14px}.ghost:hover{text-decoration:underline}
.pill{font-size:12px;font-weight:500;padding:0 8px;line-height:22px;border-radius:2em;border:1px solid transparent;display:inline-block}
.pill.red{color:#fff;background:var(--r)}.pill.green{color:#fff;background:var(--g)}.pill.grey{color:var(--mute);border-color:var(--rule)}
#vpill .dot{display:none}
/* header */
.band{padding:28px 0 20px;border-bottom:1px solid var(--hair)}
.halo{display:none}
.task{color:var(--mute);font-size:14px;margin:0 0 8px}
.task .lbl{font-weight:600;color:var(--ink);margin-right:6px}
.task .lbl::after{content:":"}
h1{font-size:26px;font-weight:600;line-height:1.25;margin:0;display:flex;align-items:center;gap:10px}
h1::before{content:"";width:12px;height:12px;border-radius:50%;background:var(--k);flex:none}
.band.ok h1::before{background:var(--g)}.band.risk h1::before{background:var(--r)}
.band.live h1::before{background:var(--y)}
.band.risk h1{color:var(--r)}.band.ok h1{color:var(--ink)}
.wi{display:none}
.top{font-size:15px;max-width:80ch;margin:8px 0 0;color:var(--ink)}
.alert{display:block;background:#ffebe9;border:1px solid rgba(207,34,46,.4);color:var(--ink);border-radius:6px;padding:8px 12px;margin:4px 0 12px;font-size:14px}
@media (prefers-color-scheme:dark){.alert{background:rgba(248,81,73,.1);border-color:rgba(248,81,73,.4)}}
.alert b{color:var(--r)}
h2{font-size:20px;font-weight:600;margin:40px 0 12px;padding-bottom:8px;border-bottom:1px solid var(--hair)}
.sub{color:var(--mute);margin:0 0 12px}
/* counts */
.stats{display:flex;flex-wrap:wrap;gap:0;margin:16px 0 0;border:1px solid var(--hair);border-radius:6px}
.stat{flex:1 1 140px;padding:10px 14px;border-right:1px solid var(--hair)}.stat:last-child{border-right:0}
.stat .big{font-size:20px;font-weight:600;line-height:1.3}.stat span{display:block;color:var(--mute);font-size:12px}
/* reviewers */
.panel{border:1px solid var(--hair);border-radius:6px;margin:16px 0;overflow:hidden}
.phd{display:flex;gap:10px;align-items:baseline;padding:8px 14px;background:var(--paper);border-bottom:1px solid var(--hair);font-size:13px}
.phd b{font-weight:600}.phd span{color:var(--mute)}
.prow{display:grid;grid-template-columns:170px 80px 1fr;gap:12px;align-items:baseline;padding:8px 14px;border-top:1px solid var(--hair)}
.prow:first-of-type{border-top:0}
.pname{font-weight:600}
.pv{justify-self:start;border-radius:2em;padding:0 8px;line-height:20px;font-size:12px;font-weight:500;border:1px solid var(--rule)}
.pv.r{background:var(--r);color:#fff;border-color:var(--r)}.pv.g{background:var(--g);color:#fff;border-color:var(--g)}.pv.e{color:var(--mute)}
.ptop{color:var(--mute)}
.by{display:inline-flex;gap:4px;margin-left:8px}
.by i{font-size:11px;font-style:normal;color:var(--mute);border:1px solid var(--rule);border-radius:2em;padding:0 6px}
/* flags, like code-review annotations */
.flags{margin:16px 0 0;padding:0;list-style:none;border:1px solid var(--hair);border-radius:6px;overflow:hidden}
.flags:empty{display:none}
.flags li{display:grid;grid-template-columns:20px minmax(0,1fr);gap:8px;padding:10px 14px;border-top:1px solid var(--hair);cursor:pointer}
.flags li:first-child{border-top:0}
.flags li::before{content:"";width:10px;height:10px;border-radius:50%;margin-top:5px;background:var(--k)}
.flags li.red::before{background:var(--r)}.flags li.yellow::before{background:var(--y)}
.flags li:hover{background:var(--paper)}
.notes{margin-top:16px}
.nlbl{font-size:14px;font-weight:600;margin:0 0 8px}
.notes .flags{margin-top:0}
/* map */
.tabs{display:flex;gap:0;margin:0 0 10px;flex-wrap:wrap;align-items:center}
.tab{height:30px;padding:0 12px;border:1px solid var(--rule);background:var(--paper);color:var(--ink);font:500 13px inherit;font-family:inherit;cursor:pointer}
.tab:first-child{border-radius:6px 0 0 6px}.tab+.tab{border-left:0;border-radius:0 6px 6px 0}
.tab[aria-pressed=true]{background:var(--bg);font-weight:600;box-shadow:inset 0 -2px 0 var(--accent)}
.key{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin-left:auto;align-items:center;color:var(--mute)}
.key svg{vertical-align:middle;margin-right:4px}
.key i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:-1px}
.stage{background:var(--bg);border:1px solid var(--hair);border-radius:6px;position:relative;overflow-x:auto}
svg#g{display:block;user-select:none}
#g path{fill:none;stroke:var(--k);stroke-width:1.2;opacity:.6}#g path.x{stroke-dasharray:3 4;opacity:.4}#g path.hot{opacity:1;stroke:var(--ink);stroke-width:1.8}
#g .n{cursor:pointer}
#g .n circle{stroke:var(--bg);stroke-width:2}
#g .n text{font:13px -apple-system,"Segoe UI",Helvetica,Arial,sans-serif;fill:var(--ink);paint-order:stroke;stroke:var(--bg);stroke-width:4px;stroke-linejoin:round}
#g .n.answer text{font-weight:600}#g .n.root text{font-weight:600;font-size:14px}
#g .n.v circle{stroke:var(--k);stroke-dasharray:2 2}#g .n.v text{fill:var(--mute)}
#g .tid{font:10px ui-monospace,Menlo,Consolas,monospace;fill:var(--mute)}
#g .dim{opacity:.15}
#g .n.sel circle{stroke:var(--accent);stroke-width:3}
.hint{position:absolute;left:10px;bottom:8px;font-size:12px;color:var(--mute)}
.list{border:1px solid var(--hair);border-radius:6px;overflow:hidden}
.row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) minmax(0,1.3fr);border-top:1px solid var(--hair)}
.row:first-child{border-top:0}
.row>div{padding:8px 14px}.row>div+div{border-left:1px solid var(--hair)}
.row.head{background:var(--paper);font-size:12px;font-weight:600;color:var(--mute)}
.it{display:flex;gap:8px;align-items:flex-start;width:100%;text-align:left;background:none;border:0;color:inherit;font:inherit;padding:2px 0;cursor:pointer}
.it:hover{color:var(--accent)}
.sw{flex:none;width:10px;height:10px;border-radius:50%;margin-top:5px}
.sw.green{background:var(--g)}.sw.yellow{background:var(--y)}.sw.red{background:var(--r)}.sw.grey{background:var(--k)}
.it b{font:12px ui-monospace,Menlo,Consolas,monospace;color:var(--mute);margin-right:4px}
/* steps */
.phase{border:1px solid var(--hair);border-radius:6px;margin-bottom:8px}
.phase>summary{cursor:pointer;padding:8px 14px;display:grid;grid-template-columns:16px minmax(0,1fr) auto;gap:8px;align-items:baseline;list-style:none;background:var(--paper);border-radius:6px}
details.phase[open]>summary{border-bottom:1px solid var(--hair);border-radius:6px 6px 0 0}
.phase>summary::-webkit-details-marker{display:none}
.phase>summary b{font-weight:600;font-size:14px}
.phase>summary b::first-letter{text-transform:uppercase}
.phase .rng{font:12px ui-monospace,Menlo,Consolas,monospace;color:var(--mute)}
.phase .s{color:var(--mute)}
.phase .in{padding:0 14px 6px}
.step{border-top:1px solid var(--hair)}.step:first-child{border-top:0}
.step summary{cursor:pointer;padding:6px 0;display:grid;grid-template-columns:16px 44px minmax(0,1fr);list-style:none}
.step summary::-webkit-details-marker{display:none}
.step .n{font:12px ui-monospace,Menlo,Consolas,monospace;color:var(--mute);padding-top:2px}
.step pre{margin:0 0 8px 60px;padding:8px 10px;background:var(--codebg);border:1px solid var(--hair);border-radius:6px;font-size:12px;line-height:1.45;white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto}
.car::before{content:"";display:inline-block;width:0;height:0;border-left:5px solid var(--mute);border-top:4px solid transparent;border-bottom:4px solid transparent;vertical-align:1px}
details[open]>summary .car::before{transform:rotate(90deg)}
.notes>summary{list-style:none;cursor:pointer;color:var(--mute)}.notes>summary::-webkit-details-marker{display:none}
/* diff */
.diff{background:var(--codebg);color:var(--codeink);border:1px solid var(--hair);border-radius:6px;overflow:auto;max-height:70vh}
.diff pre{margin:0;padding:8px 0;font-size:12px;line-height:20px}
.diff .p{background:var(--addbg);color:var(--addink);display:inline-block;width:100%}.diff .m{background:var(--delbg);color:var(--delink);display:inline-block;width:100%}.diff .h{color:var(--mute)}
.fileh{font:600 12px ui-monospace,Menlo,Consolas,monospace;padding:8px 14px;border-bottom:1px solid var(--hair);background:var(--paper);color:var(--ink);position:sticky;top:0}
.hunk{border-bottom:1px solid var(--hair);scroll-margin-top:60px}
.hunk .hh{color:var(--mute);background:rgba(84,174,255,.1);font:12px ui-monospace,Menlo,Consolas,monospace;padding:4px 14px}
.hunk.flash{box-shadow:inset 3px 0 0 var(--y)}
.code{background:var(--codebg);color:var(--codeink);font-size:12px;line-height:20px;overflow-x:auto;margin:0}
.code .l{display:grid;grid-template-columns:44px 14px minmax(0,1fr);white-space:pre}
.code .l>i{font-style:normal;color:var(--gut);text-align:right;padding-right:8px;user-select:none}
.code .l.p{background:var(--addbg)}.code .l.p>b{color:var(--addink)}
.code .l.m{background:var(--delbg)}.code .l.m>b{color:var(--delink)}
.code .l>b{font-weight:400;text-align:center}
.code .gap{color:var(--gut);padding:2px 0 2px 58px;background:rgba(84,174,255,.08)}
.code em{font-style:normal}.code em.k{color:#cf222e}.code em.s{color:#0a3069}.code em.c{color:#59636e}.code em.n{color:#0550ae}.code em.f{color:#8250df}
@media (prefers-color-scheme:dark){.code em.k{color:#ff7b72}.code em.s{color:#a5d6ff}.code em.c{color:#9198a1}.code em.n{color:#79c0ff}.code em.f{color:#d2a8ff}}
footer{color:var(--mute);font-size:12px;padding:24px 0 40px;border-top:1px solid var(--hair);margin-top:40px}
/* side panel */
aside{position:fixed;top:0;right:0;height:100%;width:min(520px,100%);background:var(--bg);border-left:1px solid var(--hair);box-shadow:-8px 0 24px rgba(31,35,40,.12);transform:translateX(100%);transition:transform .15s;z-index:9;display:flex;flex-direction:column}
aside.open{transform:none}
.ah{padding:12px 16px;border-bottom:1px solid var(--hair);display:flex;gap:10px;align-items:center;background:var(--paper)}
.ah h3{margin:0;flex:1;font-size:14px;font-weight:600;color:var(--mute)}
.close{border:1px solid var(--rule);background:var(--bg);color:var(--ink);width:28px;height:28px;font-size:16px;line-height:1;cursor:pointer;border-radius:6px}
.ab{padding:16px;overflow:auto;flex:1}
.chip{display:inline-block;font-size:12px;font-weight:500;padding:0 8px;line-height:20px;border-radius:2em;color:#fff}
.chip.green{background:var(--g)}.chip.yellow{background:var(--y);color:var(--onY)}.chip.red{background:var(--r)}.chip.grey{background:var(--k)}
.ev{border-left:3px solid var(--hair);padding:2px 0 2px 10px;margin:0 0 12px;color:var(--mute)}
.dtitle{font-size:18px;font-weight:600;line-height:1.35;margin:8px 0 14px}
.facts{margin:0 0 8px}
.facts dt{font-size:12px;font-weight:600;color:var(--mute);padding-top:12px;border-top:1px solid var(--hair)}
.facts dd{margin:4px 0 12px}
.facts dd ul{margin:0;padding-left:18px}.facts dd li{margin:2px 0}
.loc{border:1px solid var(--hair);border-radius:6px;margin:0 0 8px;overflow:hidden}
.loc>summary{list-style:none;cursor:pointer;padding:6px 10px;display:flex;gap:10px;align-items:baseline;font:600 12px ui-monospace,Menlo,Consolas,monospace;background:var(--paper)}
.loc>summary::-webkit-details-marker{display:none}
.loc>summary .ln{margin-left:auto;color:var(--mute);font-weight:400}
.loc .acts{display:flex;gap:14px;padding:6px 10px;border-top:1px solid var(--hair);font-size:12px}
.conn a{display:flex;gap:8px;align-items:baseline;color:inherit;text-decoration:none;padding:2px 0}.conn a:hover span{color:var(--accent)}
.conn b{font:12px ui-monospace,Menlo,Consolas,monospace;color:var(--mute)}
.more{border-top:1px solid var(--hair)}.more>summary{list-style:none;cursor:pointer;padding:10px 0;display:flex;gap:8px;align-items:baseline}.more>summary::-webkit-details-marker{display:none}
.links a{font:12px ui-monospace,Menlo,Consolas,monospace;margin-right:8px}
.redo{margin-top:16px;border-top:1px solid var(--hair);padding-top:12px}
.redo h4{margin:0 0 4px;font-size:14px;font-weight:600}
.redo p{margin:0 0 8px;color:var(--mute)}
textarea,input.cmd{width:100%;font:14px inherit;font-family:inherit;border:1px solid var(--rule);border-radius:6px;padding:6px 10px;background:var(--bg);color:var(--ink)}
input.cmd{font:12px ui-monospace,Menlo,Consolas,monospace;margin-top:8px}
.btn{margin-top:8px;height:32px;padding:0 14px;border:1px solid var(--rule);border-radius:6px;background:var(--paper);color:var(--ink);font:500 14px inherit;font-family:inherit;cursor:pointer}
.btn:hover{background:var(--hair)}
.btn.run{background:var(--g);border-color:rgba(31,35,40,.15);color:#fff}.btn.run:hover{filter:brightness(.95)}
.rst{color:var(--mute);margin:8px 0 0}
.redobar{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--bg);border:1px solid var(--hair);border-radius:6px;padding:8px 14px;z-index:30;box-shadow:0 8px 24px rgba(31,35,40,.15);max-width:92vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.redobar .doing{color:var(--mute);font:12px ui-monospace,Menlo,Consolas,monospace}
.spin{display:inline-block;width:10px;height:10px;border:2px solid var(--hair);border-top-color:var(--mute);border-radius:50%;margin-right:8px;vertical-align:-1px;animation:spin 1s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
@media (prefers-reduced-motion:reduce){aside{transition:none}.spin{animation:none}}
@media(max-width:700px){.stat{flex-basis:45%}.row{grid-template-columns:minmax(0,1fr)}.row>div+div{border-left:0;padding-top:0}.row.head{display:none}.phase>summary{grid-template-columns:16px minmax(0,1fr)}.phase .s{grid-column:2}.key{margin-left:0}.crumb{display:none}.prow{grid-template-columns:1fr auto}.ptop{grid-column:1/-1}}
</style></head><body>
<header class="bar"><div class="wrap barin"><a class="brand" href="#" aria-label="Alibi"><svg class="logo" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0Zm0 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13Zm3.03 3.97a.75.75 0 0 1 0 1.06l-3.75 3.75a.75.75 0 0 1-1.06 0L4.47 8.53a.75.75 0 1 1 1.06-1.06l1.22 1.22 3.22-3.22a.75.75 0 0 1 1.06 0Z"/></svg><span>Alibi</span></a><span class="crumb" id="crumb"></span><span class="sp"></span><a class="ghost" href="runs/index.html">Past runs</a><span class="pill" id="vpill"></span></div></header>
<div class="band" id="band"><div class="wrap"><p class="task" id="task"></p><h1 id="verdict"></h1><p class="top" id="top"></p></div></div>
<div class="wrap">
<div class="stats" id="stats"></div><div id="panel"></div>
<ol class="flags" id="flags"></ol><div id="notes"></div>
<h2>Decision map</h2>
<div class="tabs"><button class="tab" id="tg" aria-pressed="true">Map</button><button class="tab" id="tl" aria-pressed="false">List</button>
<div class="key"><span><i style="background:var(--g)"></i>shown working</span><span><i style="background:var(--y)"></i>assumed</span><span><i style="background:var(--r)"></i>shown broken</span><span><i style="background:var(--k)"></i>waiting</span><span><svg width="26" height="10" aria-hidden="true"><line x1="0" y1="5" x2="26" y2="5" stroke="currentColor" stroke-width="1.6"/></svg> leads to</span><span><svg width="26" height="10" aria-hidden="true"><line x1="0" y1="5" x2="26" y2="5" stroke="currentColor" stroke-width="1.6" stroke-dasharray="3 4"/></svg> also supports</span></div></div>
<div class="stage" id="stage"><svg id="g" role="img" aria-label="Network map of the run"></svg><div class="hint" id="hint"></div></div>
<div class="list" id="list" hidden></div>
<h2>Steps</h2><div id="phases"></div>
<h2>Changes</h2><div class="diff"><pre id="diff"></pre></div>
<footer id="foot"></footer>
</div>
<aside id="drawer" aria-hidden="true"><div class="ah"><h3 id="dt"></h3><button class="close" id="dc" aria-label="Close">×</button></div><div class="ab" id="db"></div></aside>
<script id="data" type="application/json">__DATA__</script>
<script>
{
const D=JSON.parse(document.getElementById('data').textContent);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const noEmoji=s=>String(s??'').replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}\u{200D}]/gu,'').replace(/\s{2,}/g,' ').trim();
const md=s=>esc(noEmoji(s)).replace(/`([^`]+)`/g,'<code>$1</code>');
const KW=new Set('def class return if elif else for while in not and or is None True False import from as with try except finally raise yield lambda pass break continue async await self const let var function new this null undefined true false export default fn pub use match struct impl'.split(' '));
const hl=x=>{let o='',i=0;const re=/(#.*$|\/\/.*$)|("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)/g;let m;
 while((m=re.exec(x))){o+=esc(x.slice(i,m.index));const t=m[0];o+=m[1]?`<em class="c">${esc(t)}</em>`:m[2]?`<em class="s">${esc(t)}</em>`:m[3]?`<em class="n">${esc(t)}</em>`:KW.has(t)?`<em class="k">${esc(t)}</em>`:(x[re.lastIndex]==='('?`<em class="f">${esc(t)}</em>`:esc(t));i=re.lastIndex}
 return o+esc(x.slice(i))};
const $=id=>document.getElementById(id);
const N=D.nodes.map(n=>({...n,links_to:(n.links_to||[]).filter(x=>D.nodes.some(m=>m.id===x))})), byId=Object.fromEntries(N.map(n=>[n.id,n]));
const ans=N.filter(n=>n.kind==='answer'),dec=N.filter(n=>n.kind==='decision'),chk=N.filter(n=>n.kind==='check');
const word={green:'shown working',yellow:'assumed',red:'shown broken',grey:'waiting'};
const stepsTxt=s=>s&&s[0]?(s[0]===s[1]?'step '+s[0]:'steps '+s[0]+'-'+s[1]):'';
const cut=(s,n)=>s.length>n?s.slice(0,n-1)+'...':s;
// header
$('task').innerHTML='<span class="lbl">Task</span>'+md(String(D.task||'').replace(/\s*\(full report in [^)]*\)\s*$/i,''));
const band=$('band');const vp=$('vpill');$('crumb').textContent=D.project||'';
if(D.live){band.className='band live';vp.className='pill grey';vp.textContent='Running';$('verdict').textContent='Running';$('top').textContent='The agent adds to this map as it works. The independent review runs when it finishes.'}
else{const ok=D.verdict==='OK';band.className='band '+(ok?'ok':'risk');vp.className='pill '+(ok?'green':'red');vp.innerHTML=ok?'OK':'At risk';$('verdict').innerHTML=ok?'Looks right':'At risk<svg class="wi" viewBox="0 0 24 24" aria-label="warning"><path d="M12 3 2 20h20L12 3z" fill="currentColor"/><path d="M12 9v5" stroke="#0a0a0b" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="17.2" r="1.3" fill="#0a0a0b"/></svg>';$('top').innerHTML=md(D.top||'')}
const shown=ans.filter(a=>a.colour==='green').length;
$('stats').innerHTML=[[shown+'/'+ans.length,'goals shown working'],[dec.length,'decisions'],[chk.length,'checks'],[D.steps.length,'steps']].map(([b,t])=>`<div class="stat"><div class="big">${esc(b)}</div><span>${esc(t)}</span></div>`).join('');
const fl=D.flags.map((f,i)=>({...f,i}));
const multi=(D.panel||[]).length>1;
const li=f=>`<li class="${esc(f.severity)}" data-flag="${f.i}" tabindex="0"><span>${md(f.text)}${multi&&f.by?`<span class="by">${f.by.map(b=>`<i>${esc(b)}</i>`).join('')}</span>`:''}</span></li>`;
if(multi){const RL={'any-red':'any reviewer says At Risk','majority':'majority vote','all':'all must say At Risk'};const vt=v=>v==='AT RISK'?'At Risk':v==='OK'?'OK':'Error';$('panel').innerHTML=`<div class="panel"><div class="phd"><b>Reviewers</b><span>${D.panel.length} independent reviews · combined by ${esc(RL[D.rule]||D.rule)}</span></div>${D.panel.map(p=>`<div class="prow"><span class="pname">${esc(p.label)}</span><span class="pv ${p.verdict==='AT RISK'?'r':p.verdict==='OK'?'g':'e'}">${vt(p.verdict)}</span><span class="ptop">${md(p.top||'')}</span></div>`).join('')}</div>`;}
$('flags').innerHTML=fl.filter(f=>f.severity==='red').map(li).join('');
const yl=fl.filter(f=>f.severity!=='red');
$('notes').innerHTML=yl.length?`<div class="notes"><p class="nlbl">Notes</p><ol class="flags">${yl.map(li).join('')}</ol></div>`:'';
// edges
const E=[];N.forEach(n=>n.links_to.forEach(t=>E.push([n.id,t])));
const nb={};N.forEach(n=>nb[n.id]=new Set([n.id]));E.forEach(([a,b])=>{nb[a].add(b);nb[b].add(a)});
// thread = everything connected through answer->decision->check
function thread(id){const n=byId[id],s=new Set([id]);const up=x=>byId[x].links_to,down=x=>N.filter(m=>m.links_to.includes(x)).map(m=>m.id);
 if(n.kind==='answer'){down(id).forEach(d=>{s.add(d);down(d).forEach(c=>s.add(c))})}
 else if(n.kind==='decision'){up(id).forEach(a=>s.add(a));down(id).forEach(c=>s.add(c))}
 else{up(id).forEach(d=>{s.add(d);if(byId[d].kind==='decision')up(d).forEach(a=>s.add(a))})}
 return s}
// tree layout: task -> your answers -> decisions -> checks (left to right)
const R={root:9,answer:13,decision:9,check:6};
const kids={},parent={};const add=(p,c)=>{(kids[p]=kids[p]||[]).push(c);parent[c]=p};
const ROOT={id:'task',kind:'root',text:'The task',colour:D.live?'grey':(D.verdict==='OK'?'green':'red'),links_to:[]};
const T={task:ROOT,...byId};
ans.forEach(a=>add('task',a.id));
dec.forEach(d=>{const a=d.links_to.find(x=>byId[x]&&byId[x].kind==='answer');add(a||'other',d.id)});
chk.forEach(c=>{const d=c.links_to.find(x=>byId[x]&&byId[x].kind==='decision');const a=!d&&c.links_to.find(x=>byId[x]&&byId[x].kind==='answer');add(d||a||'rev',c.id)});
if(kids.other){T.other={id:'other',kind:'answer',text:'Other work',colour:'grey',links_to:[],virtual:true};add('task','other')}
if(kids.rev){T.rev={id:'rev',kind:'answer',text:"Reviewer's own checks",colour:'grey',links_to:[],virtual:true};add('task','rev')}
const depth=id=>id==='task'?0:T[id].kind==='answer'?1:T[id].kind==='decision'?2:3;
// cross links: extra parents beyond the tree parent, drawn dashed
const X=[];N.forEach(n=>n.links_to.forEach(t=>{if(parent[n.id]!==t&&T[t])X.push([t,n.id])}));
const svg=$('g');let W=0,H=0;const pos={};const ROW=74;
function place(){W=Math.max(svg.parentNode.clientWidth||900,1040);
 const col=[28,W*.14,W*.40,W*.69];let leaf=0;
 const walk=id=>{const ks=kids[id]||[];if(!ks.length){pos[id]={x:col[depth(id)],y:46+leaf++*ROW};return pos[id].y}
  const ys=ks.map(walk);pos[id]={x:col[depth(id)],y:(ys[0]+ys[ys.length-1])/2};return pos[id].y};
 walk('task');H=Math.max(leaf,1)*ROW+20;svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.style.width=W+'px';svg.style.height=H+'px'}
const room=id=>{const d=depth(id);return d===0?W*.12-30:d===3?W*.31-40:W*(d===1?.26:.29)-60};
function draw(){place();
 // nodes first, so labels can be measured and fitted to their column
 svg.innerHTML='<g id="ed"></g>'+Object.keys(pos).map(id=>{const n=T[id],p=pos[id],r=R[n.kind]||8,fill=n.virtual?'var(--paper)':`var(--${({green:'g',yellow:'y',red:'r'}[n.colour]||'k')})`;
  const tag=id==='task'||n.virtual?'':`<tspan class="tid">${esc(id.toUpperCase())}  </tspan>`;
  return `<g class="n ${esc(n.kind)}${n.virtual?' v':''}" data-id="${esc(id)}" transform="translate(${p.x},${p.y})" ${id==='task'||n.virtual?'':'tabindex="0" role="button"'} aria-label="${esc(id+': '+n.text)}"><title>${esc(n.text)}</title><circle r="${r}" fill="${fill}"/><text x="${r+8}" y="4.5">${tag}<tspan class="lb">${esc(n.text)}</tspan></text></g>`}).join('');
 const end={};
 svg.querySelectorAll('.n').forEach(g=>{const id=g.dataset.id,n=T[id],r=R[n.kind]||8,tx=g.querySelector('text'),lb=g.querySelector('.lb'),tg=g.querySelector('.tid');const max=room(id);
  // wrap the label onto up to 3 lines that fit the column
  const ns='http://www.w3.org/2000/svg';const words=noEmoji(n.text).replace(/`/g,'').split(/\s+/);const lines=[];let cur='';
  const fits=t=>{lb.textContent=t;try{return lb.getComputedTextLength()<=max}catch(e){return t.length*7<=max}};
  for(const w of words){const t=cur?cur+' '+w:w;if(fits(t)||!cur)cur=t;else{lines.push(cur);cur=w}}if(cur)lines.push(cur);
  let L=lines.slice(0,3);if(lines.length>3){let t=L[2]+'...';while(!fits(t)&&t.length>4)t=t.slice(0,-2)+'...';L[2]=t}
  L=L.map(t=>{let u=t;while(!fits(u)&&u.length>4)u=u.slice(0,-2)+'...';return u});
  tx.textContent='';const lh=17,y0=4.5-(L.length-1)*lh/2;let wmax=0;
  if(tg){const t=document.createElementNS(ns,'tspan');t.setAttribute('class','tid');t.setAttribute('x',r+8);t.setAttribute('y',y0-15);t.textContent=id.toUpperCase();tx.appendChild(t)}
  L.forEach((t,i)=>{const e=document.createElementNS(ns,'tspan');e.setAttribute('class','lb');e.setAttribute('x',r+8);e.setAttribute('y',y0+i*lh);e.textContent=t;tx.appendChild(e);try{wmax=Math.max(wmax,e.getComputedTextLength())}catch(_){wmax=Math.max(wmax,t.length*7)}});
  end[id]=r+8+wmax+10});
 const elbow=(a,b,dash)=>{const p=pos[a],q=pos[b];const x1=p.x+(end[a]||12),x2=q.x-(R[T[b].kind]||8)-3;const mx=x1+Math.max(24,(x2-x1)/2);
  return `<path data-a="${esc(a)}" data-b="${esc(b)}" class="${dash?'x':''}" d="M${x1},${p.y} C${mx},${p.y} ${x2-Math.max(24,(x2-x1)/2)},${q.y} ${x2},${q.y}"/>`};
 let s='';Object.keys(parent).forEach(c=>{if(pos[c]&&pos[parent[c]])s+=elbow(parent[c],c,false)});X.forEach(([a,b])=>{if(pos[a]&&pos[b])s+=elbow(a,b,true)});
 $('ed').innerHTML=s;$('hint').textContent=N.length?'':'Nothing on the map yet.'}
draw();new ResizeObserver(()=>{const w=Math.max(svg.parentNode.clientWidth,1040);if(Math.abs(w-W)>4)draw()}).observe(svg.parentNode);
function focus(id){const t=id&&byId[id]?thread(id):null;if(t)t.add('task');
 svg.querySelectorAll('.n').forEach(g=>g.classList.toggle('dim',!!t&&!t.has(g.dataset.id)&&!(T[g.dataset.id]&&T[g.dataset.id].virtual&&[...(kids[g.dataset.id]||[])].some(k=>t.has(k)))));
 svg.querySelectorAll('path').forEach(l=>{const a=l.dataset.a,b=l.dataset.b;const on=t&&(t.has(a)||T[a].virtual&&t.has(b))&&t.has(b);l.classList.toggle('dim',!!t&&!on);l.classList.toggle('hot',!!on)})}
svg.addEventListener('pointerover',e=>{const g=e.target.closest('.n');if(g&&byId[g.dataset.id])focus(g.dataset.id)});
svg.addEventListener('pointerleave',()=>{if(!cur)focus(null);else focus(cur.id)});
svg.addEventListener('click',e=>{const g=e.target.closest('.n');if(g&&byId[g.dataset.id])showNode(g.dataset.id)});
svg.addEventListener('keydown',e=>{const g=e.target.closest('.n');if(g&&(e.key==='Enter'||e.key===' ')){e.preventDefault();showNode(g.dataset.id)}});
// list view
const it=n=>`<button class="it" data-id="${esc(n.id)}"><span class="sw ${esc(n.colour)}"></span><span><b>${esc(n.id.toUpperCase())}</b>${md(n.text)}</span></button>`;
const rows=ans.map(a=>{const ds=dec.filter(d=>d.links_to.includes(a.id));const cs=chk.filter(c=>c.links_to.some(x=>ds.some(d=>d.id===x)));return [a,ds,cs]});
const other=dec.filter(d=>!d.links_to.some(x=>byId[x].kind==='answer'));const oc=chk.filter(c=>!rows.some(r=>r[2].includes(c)));
$('list').innerHTML=`<div class="row head"><div>Done means</div><div>The agent decided</div><div>And checked</div></div>`+rows.map(([a,ds,cs])=>`<div class="row"><div>${it(a)}</div><div>${ds.map(it).join('')||'<span class="sub">nothing yet</span>'}</div><div>${cs.map(it).join('')||'<span class="sub">no check</span>'}</div></div>`).join('')+((other.length||oc.length)?`<div class="row"><div><span class="sub">Other work</span></div><div>${other.map(it).join('')}</div><div>${oc.map(it).join('')}</div></div>`:'');
const tg=$('tg'),tl=$('tl');
tg.onclick=()=>{tg.setAttribute('aria-pressed','true');tl.setAttribute('aria-pressed','false');$('stage').hidden=false;$('list').hidden=true;draw()};
tl.onclick=()=>{tl.setAttribute('aria-pressed','true');tg.setAttribute('aria-pressed','false');$('stage').hidden=true;$('list').hidden=false};
// steps
const stepHTML=s=>`<details class="step" id="s${s.n}"><summary><span class="car" aria-hidden="true"></span><span class="n">#${s.n}</span><span>${esc(s.why||s.tool)}</span></summary><pre>${esc(s.tool+': '+s.what)}${s.out?'\n\n→ '+esc(s.out):''}</pre></details>`;
const ph=D.phases.length?D.phases:(D.steps.length?[{name:'All steps',steps:[1,D.steps.length],summary:''}]:[]);
$('phases').innerHTML=ph.map(p=>`<details class="phase"><summary><span class="car" aria-hidden="true"></span><b>${esc(p.name)}</b><span class="rng">${esc(stepsTxt(p.steps))}</span></summary><div class="in">${D.steps.filter(s=>s.n>=p.steps[0]&&s.n<=p.steps[1]).map(stepHTML).join('')}</div></details>`).join('');
const HK=Object.fromEntries((D.hunks||[]).map(h=>[h.id,h]));
const codeLines=(h,trim)=>{let L=h.lines;if(trim){const idx=L.map((x,k)=>x[0]!==' '?k:-1).filter(k=>k>=0);if(idx.length){const a=Math.max(0,idx[0]-2),b=Math.min(L.length,idx[idx.length-1]+3);L=L.slice(a,b).slice(0,40)}}
 return L.map(([t,n,x])=>`<div class="l ${t==='+'?'p':t==='-'?'m':''}"><i>${t==='-'?'':n}</i><b>${t===' '?'':esc(t)}</b><span>${hl(x)}</span></div>`).join('')};
if(D.hunks&&D.hunks.length){let html='',last=null;D.hunks.forEach(h=>{if(h.file!==last){if(last!==null)html+='</div>';html+=`<div class="dfile"><div class="fileh">${esc(h.file)}</div>`;last=h.file}
 html+=`<div class="hunk" id="hunk-${h.id}"><div class="hh">line ${h.first}${h.ctx?' · '+esc(h.ctx):''}</div><div class="code">${codeLines(h,false)}</div></div>`});html+='</div>';$('diff').outerHTML=`<div id="diff">${html}</div>`}
else $('diff').innerHTML=D.patch?D.patch.split('\n').map(l=>{const c=/^(\+\+\+|---|diff |@@)/.test(l)?'h':l[0]==='+'?'p':l[0]==='-'?'m':'';return `<span class="${c}">${esc(l)}</span>`}).join('\n'):'No change yet.';
function jump(hid){close();const el=document.getElementById('hunk-'+hid);if(!el)return;el.scrollIntoView({behavior:'smooth',block:'start'});el.classList.add('flash');setTimeout(()=>el.classList.remove('flash'),2200)}
$('foot').textContent='Built by the Alibi plugin from the .alibi folder in this project. Nothing on this page leaves your machine.';
// drawer
const dr=$('drawer');let cur=null;
const range=s=>s&&s[0]?D.steps.filter(x=>x.n>=s[0]&&x.n<=Math.max(s[1],s[0])):[];
function open(title,body){$('dt').textContent=title;$('db').innerHTML=body;dr.classList.add('open');dr.setAttribute('aria-hidden','false');$('dc').focus()}
function close(){dr.classList.remove('open');dr.setAttribute('aria-hidden','true');cur=null;focus(null);svg.querySelectorAll('.sel').forEach(g=>g.classList.remove('sel'))}
function redoBox(n){return `<div class="redo"><h4>Send this back</h4><p>${LIVE?'Say what is wrong and press Redo. The agent fixes this part in your project, keeping your answers, and this page updates when it is done.':'Say what is wrong. Paste the command into Claude Code in this project and the agent redoes '+(n.kind==='decision'&&D.redoable[n.id]?'from this decision, with the code put back as it was here':'this part')+', keeping your answers.'}</p><textarea id="note" rows="3" placeholder="e.g. dask arrays need the same NaN rule"></textarea>${LIVE?'<button class="btn run" id="run">Redo</button><p class="rst" id="rst"></p>':''}<input class="cmd" id="cmd" readonly aria-label="Command to paste" ${LIVE?'hidden':''}><button class="btn" id="copy" ${LIVE?'hidden':''}>Copy command</button></div>`}
let LIVE=false;fetch('/alibi/status',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(s=>{if(s&&s.claude){LIVE=true;if(s.running)watch()}}).catch(()=>{});
function watch(){const bar=document.getElementById('redobar')||Object.assign(document.body.appendChild(document.createElement('div')),{id:'redobar',className:'redobar'});const tick=async()=>{let s;try{s=await (await fetch('/alibi/status',{cache:'no-store'})).json()}catch(e){return}if(s.running){bar.innerHTML=`<i class="spin"></i>Redoing <b>${esc((s.box||'').toUpperCase())}</b> · ${s.seconds}s${s.doing?` · <span class="doing">${esc(s.doing)}</span>`:''}`;setTimeout(tick,2000)}else if(s.code===0){bar.innerHTML='Redo finished. Reloading...';setTimeout(()=>location.reload(),1200)}else{bar.innerHTML=`Redo stopped (exit ${s.code}). See .alibi/redo.log`}};tick()}
const kindW={answer:'Done means',decision:'The agent decided',check:'The agent checked'};
const locHTML=(hid,k)=>{const h=HK[hid];if(!h)return'';const short=h.file.split('/').slice(-2).join('/');
 const ed=D.root?`<a href="vscode://file/${encodeURI(D.root+'/'+h.file)}:${h.first}">Open in VS Code</a>`:'';
 return `<details class="loc"${k===0?' open':''}><summary><span class="car" aria-hidden="true"></span><span>${esc(short)}</span><span class="ln">line ${h.first}</span></summary><div class="code">${codeLines(h,true)}</div><div class="acts"><a href="#" data-jump="${esc(h.id)}">Show in the full change ↓</a>${ed}</div></details>`};
const bullets=t=>{const parts=String(t).split(/;\s+|\.\s+(?=[A-Z])/).map(x=>x.trim()).filter(Boolean);return parts.length>1?'<ul>'+parts.map(x=>`<li>${esc(x.replace(/\.$/,''))}</li>`).join('')+'</ul>':esc(t)};
function showNode(id){const n=byId[id];if(!n)return;cur=n;focus(id);
 svg.querySelectorAll('.sel').forEach(g=>g.classList.remove('sel'));const g=svg.querySelector(`[data-id="${CSS.escape(id)}"]`);if(g)g.classList.add('sel');
 const links=[...nb[id]].filter(x=>x!==id).map(x=>byId[x]).filter(Boolean);
 let b=`<span class="chip ${esc(n.colour)}">${esc(word[n.colour]||n.colour)}</span><h3 class="dtitle">${md(n.text)}</h3><dl class="facts">`;
 if(n.goal&&n.goal!==n.text)b+=`<dt>Goal</dt><dd>${esc(n.goal)}</dd>`;if(n.full&&n.full!==n.text&&n.full!==n.goal)b+=`<dt>You answered</dt><dd>${esc(n.full)}</dd>`;
 if(n.evidence)b+=`<dt>Proof</dt><dd>${bullets(n.evidence)}</dd>`;
 const W=(n.where||[]).filter(h=>HK[h]);
 b+=`<dt>Where in the code</dt><dd>${W.length?W.map(locHTML).join(''):'<span style="color:var(--mute)">No code change tied to this box.</span>'}</dd>`;
 if(links.length)b+=`<dt>Connected to</dt><dd class="conn">${links.map(m=>`<a href="#" data-go="${esc(m.id)}"><i class="sw ${esc(m.colour)}"></i><b>${esc(m.id.toUpperCase())}</b><span>${esc(m.text)}</span></a>`).join('')}</dd>`;
 b+='</dl>';
 if(n.q)b+=`<details class="more"><summary><span class="car" aria-hidden="true"></span>The question we asked</summary><p>${esc(n.q)}</p></details>`;
 const ss=range(n.steps);if(ss.length)b+=`<details class="more"><summary><span class="car" aria-hidden="true"></span>What the agent ran (${esc(stepsTxt(n.steps))})</summary>${ss.map(stepHTML).join('')}</details>`;
 if(n.kind!=='answer'||!D.live)b+=redoBox(n);
 open(n.id.toUpperCase()+' · '+kindW[n.kind],b);wire()}
function wire(){const note=$('note'),cmd=$('cmd'),cp=$('copy');
 document.querySelectorAll('[data-go]').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();showNode(a.dataset.go)}));document.querySelectorAll('[data-jump]').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();jump(a.dataset.jump)}));if(!note)return;
 const rb=$('run');if(rb)rb.addEventListener('click',async()=>{const t=note.value.trim();if(!t){$('rst').textContent='Write what is wrong first.';return}rb.disabled=true;$('rst').textContent='Starting...';try{const r=await fetch('/alibi/redo',{method:'POST',body:JSON.stringify({box:cur.id,note:t})});const j=await r.json();$('rst').textContent=j.ok?'Started. The agent is working on it.':j.msg;if(j.ok)watch();else rb.disabled=false}catch(e){$('rst').textContent='Could not reach Alibi. Use the command instead.';rb.disabled=false}});
 const upd=()=>{cmd.value=(D.redo_cmd||'/alibi:redo')+' '+cur.id+' '+(note.value.trim()||'(say what is wrong)')};upd();note.addEventListener('input',upd);
 cp.addEventListener('click',async()=>{upd();try{await navigator.clipboard.writeText(cmd.value);cp.textContent='Copied'}catch(e){cmd.select();cp.textContent='Press Ctrl/Cmd+C'}setTimeout(()=>cp.textContent='Copy command',1800)})}
function showFlag(i){const f=D.flags[i];cur={id:'flag'+i,kind:'flag',links_to:[]};const st=f.steps&&f.steps.length?[Math.min(...f.steps),Math.max(...f.steps)]:null;
 const W=(f.where||[]).filter(h=>HK[h]);
 open(f.severity==='red'?'Red flag':'Note',`<span class="chip ${f.severity==='red'?'red':'yellow'}">${f.severity==='red'?'red flag':'note'}</span><h3 class="dtitle">${md(f.text)}</h3><dl class="facts"><dt>Where in the code</dt><dd>${W.length?W.map(locHTML).join(''):'<span style="color:var(--mute)">No code change tied to this flag.</span>'}</dd></dl>`+(range(st).length?`<details class="more"><summary><span class="car" aria-hidden="true"></span>What the agent ran (${esc(stepsTxt(st))})</summary>${range(st).map(stepHTML).join('')}</details>`:'')+redoBox({id:cur.id,kind:'flag'}));wire()}
document.addEventListener('click',e=>{const c=e.target.closest('.it[data-id]');if(c){showNode(c.dataset.id);return}const f=e.target.closest('[data-flag]');if(f)showFlag(+f.dataset.flag)});
document.addEventListener('keydown',e=>{if(e.key==='Escape')close();const f=e.target.closest&&e.target.closest('[data-flag]');if(f&&e.key==='Enter')showFlag(+f.dataset.flag)});
$('dc').addEventListener('click',close);
}
</script></body></html>"""

out = PAGE.replace("__DATA__", blob).replace("__REFRESH__", '<meta http-equiv="refresh" content="15">' if live else "")
with open(os.path.join(D, "review.html"), "w") as f:
    f.write(out)
print(os.path.join(D, "review.html"))
