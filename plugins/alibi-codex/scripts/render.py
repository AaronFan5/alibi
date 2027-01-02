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
    "redo_cmd": {"codex": "$alibi-redo", "antigravity": "/alibi-redo"}.get(open(os.path.join(D, "host")).read().strip() if os.path.exists(os.path.join(D, "host")) else "", "/alibi:redo"),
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
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@300..800&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;
--bg:light-dark(#f3f2ee,#141414);--paper:light-dark(#ffffff,#1c1c1c);--ink:light-dark(#111111,#f1f0ec);--mute:light-dark(#5f5e5a,#a3a29d);--rule:light-dark(#111111,#f1f0ec);--hair:light-dark(#d6d4cd,#333333);
--g:#1f7a4d;--y:#e0a100;--r:#c8102e;--k:#8b8a85;--onY:#111}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Geist,"Helvetica Neue",Arial,sans-serif;font-stretch:100%;overflow-x:clip}
.mono,code{font-family:"Geist Mono",ui-monospace,monospace}
.wrap{max-width:1240px;margin:0 auto;padding:0 20px}
h1,h2,.big{font-stretch:68%;font-weight:850;letter-spacing:-.01em;line-height:1.02;margin:0}
h2{font-size:clamp(30px,4vw,44px);margin:56px 0 6px}
.sub{color:var(--mute);margin:0 0 18px;max-width:68ch}
.band{color:#fff;padding:44px 0 30px}
.band.risk{background:var(--r)}.band.ok{background:var(--g)}.band.live{background:var(--ink);color:var(--bg)}
.task{font:13px "Geist Mono",monospace;opacity:.85;margin:0 0 14px}
code{font:.92em "Geist Mono",monospace;background:rgba(127,127,127,.16);padding:.05em .35em;border-radius:2px}
.code em{font-style:normal}.code em.k{color:#ff9e64}.code em.s{color:#c3e88d}.code em.c{color:#7f8c98;font-style:italic}.code em.n{color:#f78c6c}.code em.f{color:#82aaff}
.l.p em,.l.m em{filter:brightness(1.1)}
.code,.diff,#diff,.ab,.stage{scrollbar-width:thin;scrollbar-color:#555 transparent}
.stage{scrollbar-color:#bbb transparent}
::-webkit-scrollbar{width:10px;height:10px}::-webkit-scrollbar-track{background:transparent}::-webkit-scrollbar-thumb{background:#8884;border-radius:5px;border:2px solid transparent;background-clip:padding-box}::-webkit-scrollbar-thumb:hover{background:#888a;background-clip:padding-box}
h1{font-size:clamp(52px,9vw,104px);text-transform:uppercase}
.top{font-size:19px;max-width:62ch;margin:14px 0 0}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-bottom:1px solid var(--rule)}
.stat{padding:16px 16px 14px 0;border-right:1px solid var(--hair)}.stat+.stat{padding-left:16px}.stat:last-child{border-right:0}
.stat .big{font-size:40px}.stat span{display:block;color:var(--mute);font-size:14px}
.flags{margin:22px 0 0;padding:0;list-style:none;counter-reset:f}
.flags li{border-top:1px solid var(--hair);padding:12px 0;display:grid;grid-template-columns:48px minmax(0,1fr);gap:8px;cursor:pointer}
.flags li:last-child{border-bottom:1px solid var(--hair)}
.flags li::before{counter-increment:f;content:counter(f,decimal-leading-zero);font:600 13px "Geist Mono",monospace;padding-top:3px}
.flags li.red::before{color:var(--r)}.flags li.yellow::before{color:var(--y)}
.flags li:hover{background:var(--paper)}
.notes{margin-top:10px}.notes>summary{cursor:pointer;font-size:14px;color:var(--mute);padding:6px 0}
.tabs{display:flex;gap:8px;margin:0 0 12px;flex-wrap:wrap;align-items:center}
.tab{min-height:44px;padding:0 18px;border:1.5px solid var(--rule);background:none;color:var(--ink);font:700 15px Geist,sans-serif;cursor:pointer;border-radius:2px}
.tab[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.key{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;margin-left:auto;align-items:center}
.key svg{vertical-align:middle;margin-right:4px}
.key i{display:inline-block;width:12px;height:12px;margin-right:6px;vertical-align:-1px}
.key .sz{font:12px "Geist Mono",monospace;color:var(--mute)}
.stage{background:var(--paper);border:1.5px solid var(--rule);position:relative;overflow-x:auto}
svg#g{display:block;user-select:none}
#g path{fill:none;stroke:var(--ink);stroke-width:1.3;opacity:.55;transition:opacity .15s}#g path.x{stroke-dasharray:3 4;opacity:.35}#g path.hot{opacity:1;stroke-width:2}
#g .n{cursor:pointer;transition:opacity .15s}
#g .n circle{stroke:var(--ink);stroke-width:1.5}
#g .n text{font:500 14px Geist,sans-serif;fill:var(--ink);paint-order:stroke;stroke:var(--paper);stroke-width:4px;stroke-linejoin:round}
#g .n.answer text{font-weight:800;font-size:15.5px}#g .n.root text{font-weight:800;font-size:17px}#g .n.v circle{stroke-dasharray:2 2}#g .n.v text{fill:var(--mute)}#g .tid{font:600 10.5px "Geist Mono",monospace;fill:var(--mute)}
#g .dim{opacity:.12}
#g .n.sel circle{stroke-width:4}
.hint{position:absolute;left:12px;bottom:10px;font:12px "Geist Mono",monospace;color:var(--mute)}
.list{border-top:1.5px solid var(--rule)}
.row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) minmax(0,1.3fr);border-bottom:1px solid var(--hair)}
.row>div{padding:12px 14px 12px 0}.row>div+div{padding-left:14px;border-left:1px solid var(--hair)}
.row.head{font:600 12px "Geist Mono",monospace;color:var(--mute)}
.it{display:flex;gap:10px;align-items:flex-start;width:100%;text-align:left;background:none;border:0;color:inherit;font:inherit;padding:4px 0;cursor:pointer}
.it:hover{text-decoration:underline}
.sw{flex:none;width:12px;height:12px;margin-top:6px}
.sw.green{background:var(--g)}.sw.yellow{background:var(--y)}.sw.red{background:var(--r)}.sw.grey{background:var(--k)}
.it b{font:600 12px "Geist Mono",monospace;margin-right:6px}
.phase{border-top:1px solid var(--hair)}.phase:last-child{border-bottom:1px solid var(--hair)}
.phase>summary{cursor:pointer;padding:14px 0;display:grid;grid-template-columns:22px minmax(0,1fr) auto;gap:10px;align-items:baseline;list-style:none}
.phase>summary::-webkit-details-marker{display:none}
.phase>summary b{font-stretch:75%;font-weight:800;font-size:20px;text-transform:capitalize}
.phase .rng{font:12px "Geist Mono",monospace;color:var(--mute)}
.phase .s{color:var(--mute)}
.phase .in{padding:0 0 12px}
.step{border-top:1px dashed var(--hair)}
.step summary{cursor:pointer;padding:8px 0;display:grid;grid-template-columns:22px 52px minmax(0,1fr);list-style:none}
.car::before{content:"";display:inline-block;width:0;height:0;border-left:6px solid currentColor;border-top:4.5px solid transparent;border-bottom:4.5px solid transparent;transition:transform .15s;vertical-align:1px}
details[open]>summary .car::before{transform:rotate(90deg)}
summary:hover .car::before{border-left-color:var(--r)}
.notes>summary{list-style:none}.notes>summary::-webkit-details-marker{display:none}.notes .car{margin-right:10px}
.step summary::-webkit-details-marker{display:none}
.step .n{font:600 12px "Geist Mono",monospace;padding-top:3px}
.step pre{margin:0 0 10px 74px;padding:10px;background:var(--bg);font:12px/1.45 "Geist Mono",monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto}
.diff{background:#111;color:#e9e8e3;border:1.5px solid var(--rule);overflow:auto;max-height:70vh}
.diff pre{margin:0;padding:14px;font:12.5px/1.5 "Geist Mono",monospace}
.diff .p{color:#7bd88f}.diff .m{color:#ff7a85}.diff .h{color:#9aa0a6}
footer{color:var(--mute);font-size:13px;padding:40px 0;border-top:1px solid var(--hair);margin-top:56px}
aside{position:fixed;top:0;right:0;height:100%;width:min(520px,100%);background:var(--paper);border-left:1.5px solid var(--rule);transform:translateX(100%);transition:transform .18s;z-index:9;display:flex;flex-direction:column}
aside.open{transform:none}
.ah{padding:18px 20px 14px;border-bottom:1.5px solid var(--rule);display:flex;gap:10px;align-items:flex-start}
.ah h3{margin:0;flex:1;font-stretch:70%;font-weight:850;font-size:30px;line-height:1}
.close{border:1.5px solid var(--rule);background:none;color:var(--ink);min-width:44px;min-height:44px;font-size:20px;cursor:pointer;border-radius:2px}
.ab{padding:16px 20px;overflow:auto;flex:1}
.chip{display:inline-block;font:600 12px "Geist Mono",monospace;padding:3px 8px;color:#fff}
.chip.green{background:var(--g)}.chip.yellow{background:var(--y);color:var(--onY)}.chip.red{background:var(--r)}.chip.grey{background:var(--k)}
.ev{border-left:3px solid var(--ink);padding:4px 0 4px 12px;margin:0 0 14px;font-size:15px}
.dtitle{font:800 24px/1.15 Geist,sans-serif;font-stretch:80%;margin:10px 0 18px}
.facts{margin:0 0 8px;display:grid;grid-template-columns:minmax(0,1fr);gap:0}
.facts dt{font:600 11px "Geist Mono",monospace;text-transform:uppercase;letter-spacing:.06em;color:var(--mute);padding-top:14px;border-top:1px solid var(--hair)}
.facts dd{margin:6px 0 14px;font-size:15px;line-height:1.45}
.facts dd ul{margin:0;padding-left:18px}.facts dd li{margin:3px 0}
.loc{border:1.5px solid var(--rule);margin:0 0 8px}
.loc>summary{list-style:none;cursor:pointer;padding:9px 10px;display:flex;gap:10px;align-items:baseline;font:600 13px "Geist Mono",monospace}
.loc>summary::-webkit-details-marker{display:none}
.loc>summary .ln{margin-left:auto;color:var(--mute);font-weight:500}
.loc .acts{display:flex;gap:14px;padding:8px 10px;border-top:1px solid var(--hair);font-size:13px}
.loc .acts a{color:inherit}
.code{background:#111;color:#e9e8e3;font:12px/1.55 "Geist Mono",monospace;overflow-x:auto;margin:0}
.code .l{display:grid;grid-template-columns:44px 14px minmax(0,1fr);white-space:pre}
.code .l>i{font-style:normal;color:#77766f;text-align:right;padding-right:8px;user-select:none}
.code .l.p{background:rgba(31,122,77,.28)}.code .l.p>b{color:#7bd88f}
.code .l.m{background:rgba(200,16,46,.25)}.code .l.m>b{color:#ff7a85}
.code .l>b{font-weight:400;text-align:center}
.code .gap{color:#77766f;padding:2px 0 2px 58px}
.conn a{display:flex;gap:8px;align-items:baseline;color:inherit;text-decoration:none;padding:3px 0}.conn a:hover span{text-decoration:underline}
.conn b{font:600 12px "Geist Mono",monospace}
.more{border-top:1px solid var(--hair)}.more>summary{list-style:none;cursor:pointer;padding:12px 0;font-size:14px;display:flex;gap:10px;align-items:baseline}.more>summary::-webkit-details-marker{display:none}
.fileh{font:600 13px "Geist Mono",monospace;padding:10px 14px;border-bottom:1px solid #333;color:#fff;background:#1c1c1c;position:sticky;top:0}
.hunk{border-bottom:1px solid #2a2a2a;scroll-margin-top:60px;transition:box-shadow .3s}
.hunk .hh{color:#9aa0a6;font:12px "Geist Mono",monospace;padding:6px 14px}
.hunk.flash{box-shadow:inset 4px 0 0 var(--y),0 0 0 3px var(--y)}
.links a{color:inherit;font:600 13px "Geist Mono",monospace;margin-right:8px}
.redo{margin-top:18px;border-top:1.5px solid var(--rule);padding-top:14px}
.redo h4{margin:0 0 4px;font-stretch:75%;font-weight:800;font-size:22px}
.redo p{margin:0 0 10px;font-size:14px;color:var(--mute)}
textarea,input.cmd{width:100%;font:16px Geist,sans-serif;border:1.5px solid var(--rule);border-radius:2px;padding:10px;background:var(--bg);color:var(--ink)}
input.cmd{font:13px "Geist Mono",monospace;margin-top:8px}
.btn{margin-top:10px;min-height:44px;padding:0 20px;border:0;border-radius:2px;background:var(--ink);color:var(--bg);font:700 15px Geist,sans-serif;cursor:pointer;outline:1px dashed var(--bg);outline-offset:-5px}
:focus-visible{outline:2px solid var(--r);outline-offset:2px}
@media (prefers-reduced-motion:reduce){aside{transition:none}}
@media(max-width:700px){.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.stat:nth-child(2){border-right:0}.stat:nth-child(3){padding-left:0}.row{grid-template-columns:minmax(0,1fr)}.row>div+div{border-left:0;padding-left:0;padding-top:0}.row.head{display:none}.phase>summary{grid-template-columns:minmax(0,1fr) auto}.phase .s{grid-column:1/-1}.key{margin-left:0}}

/* ---- sleek dark theme ---- */
:root{color-scheme:dark;--bg:#0a0a0b;--paper:#111113;--ink:#ededef;--mute:#8a8a90;--hair:#222226;--rule:#2c2c31;--g:#3fb950;--y:#d9a520;--r:#f85149;--k:#6e6e75;--onY:#111}
body{font:15px/1.55 Geist,system-ui,sans-serif;letter-spacing:-.005em;-webkit-font-smoothing:antialiased}
.wrap{max-width:1180px;padding:0 28px}
h1,h2,.big{font-stretch:100%;font-weight:600;letter-spacing:-.035em;line-height:1.05}
h2{font-size:26px;margin:64px 0 16px}
.bar{position:sticky;top:0;z-index:5;background:rgba(10,10,11,.72);backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px);border-bottom:1px solid var(--hair)}
.barin{display:flex;align-items:center;gap:14px;height:58px}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);text-decoration:none;font-weight:600;font-size:17px;letter-spacing:-.02em}
.logo{width:26px;height:26px;color:var(--ink);overflow:visible}
.logo .glow{opacity:.12;animation:pulse 4s ease-in-out infinite;transform-origin:16px 16px}
.logo .r1{transform-origin:16px 16px;animation:spin 14s linear infinite}
.logo .r2{transform-origin:16px 16px;animation:spin 9s linear infinite reverse}
.logo .r3{transform-origin:16px 16px;animation:spin 6s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}@keyframes pulse{50%{opacity:.32;transform:scale(1.12)}}
@media (prefers-reduced-motion:reduce){.logo *{animation:none!important}}
.crumb{color:var(--mute);font:13px "Geist Mono",monospace;padding-left:14px;border-left:1px solid var(--hair);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sp{flex:1}
.ghost{color:var(--mute);text-decoration:none;font-size:14px;padding:6px 12px;border-radius:8px}.ghost:hover{color:var(--ink);background:#ffffff0d}
.pill{font:500 12.5px Geist,sans-serif;padding:4px 11px;border-radius:999px;border:1px solid}
.pill.red{color:var(--r);background:#f851491a;border-color:#f8514955}.pill.green{color:var(--g);background:#3fb9501a;border-color:#3fb95055}.pill.grey{color:var(--mute);border-color:var(--rule)}
.band,.band.risk,.band.ok,.band.live{background:none;color:var(--ink);padding:84px 0 56px;position:relative;overflow:hidden;border-bottom:1px solid var(--hair)}
.halo{position:absolute;left:50%;top:-40%;width:900px;height:520px;transform:translateX(-10%);border-radius:50%;filter:blur(90px);opacity:.22;pointer-events:none;background:var(--k)}
.band.risk .halo{background:var(--r)}.band.ok .halo{background:var(--g)}
.band .wrap{position:relative}
.task{font:13px "Geist Mono",monospace;color:var(--mute);opacity:1;margin:0 0 18px}
h1{font-size:clamp(48px,7vw,84px);text-transform:none}
.band.risk h1{background:linear-gradient(180deg,#fff 30%,#ffb4ae);-webkit-background-clip:text;background-clip:text;color:transparent}
.band.ok h1{background:linear-gradient(180deg,#fff 30%,#aef0bb);-webkit-background-clip:text;background-clip:text;color:transparent}
.top{font-size:18px;line-height:1.55;color:#c9c9ce;max-width:64ch;margin:18px 0 0}
.stats{border:1px solid var(--hair);border-radius:14px;margin-top:28px;background:var(--paper);overflow:hidden}
.stat{padding:20px 22px;border-right:1px solid var(--hair)}.stat+.stat{padding-left:22px}
.stat .big{font-size:34px;font-weight:600}.stat span{font-size:13px}
.flags{margin-top:18px;display:grid;gap:10px}
.flags li,.flags li:last-child{border:1px solid var(--hair);border-radius:12px;background:var(--paper);padding:14px 16px;grid-template-columns:40px minmax(0,1fr);transition:border-color .15s,background .15s}
.flags li:hover{background:#151518;border-color:var(--rule)}
.flags li::before{font:500 12.5px "Geist Mono",monospace}
.notes>summary{color:var(--mute)}
.tab{min-height:36px;padding:0 16px;border:1px solid var(--rule);border-radius:999px;font:500 14px Geist,sans-serif;color:var(--mute)}
.tab[aria-pressed=true]{background:var(--ink);color:#0a0a0b;border-color:var(--ink)}
.key{color:var(--mute);font-size:12.5px}.key i{border-radius:50%}
.stage{background:#0d0d0f radial-gradient(#ffffff10 1px,transparent 1px) 0 0/22px 22px;border:1px solid var(--hair);border-radius:14px}
#g path{stroke:#9a9aa3;opacity:.45}#g path.hot{stroke:var(--ink);opacity:1;stroke-width:1.8}
#g .n circle{stroke:#0d0d0f;stroke-width:2.5}
#g .n text{font:450 13.5px Geist,sans-serif;fill:#d6d6db;stroke:#0d0d0f}
#g .n.answer text{font-weight:600;font-size:14.5px;fill:var(--ink)}#g .n.root text{font-weight:600;font-size:16px;fill:var(--ink)}
#g .tid{font:500 10px "Geist Mono",monospace;fill:var(--mute)}
#g .n.sel circle{stroke:var(--ink);stroke-width:2.5}
#g .n:hover circle{filter:drop-shadow(0 0 6px currentColor)}
.list{border:1px solid var(--hair);border-radius:14px;overflow:hidden;background:var(--paper)}
.row>div{padding:12px 16px}.row>div+div{padding-left:16px}
.sw{border-radius:50%;width:10px;height:10px}
.phase,.phase:last-child{border:1px solid var(--hair);border-radius:12px;background:var(--paper);margin-bottom:8px;padding:0 16px}
.phase>summary b{font-stretch:100%;font-weight:600;font-size:16px;text-transform:none}
.phase>summary{padding:14px 0}
.step{border-top:1px solid var(--hair)}
.step pre{background:#0a0a0b;border:1px solid var(--hair);border-radius:8px;font-family:"Geist Mono",monospace}
.diff{background:#0d0d0f;border:1px solid var(--hair);border-radius:14px;color:#d6d6db}
.fileh{background:#141417;border-bottom:1px solid var(--hair);font-family:"Geist Mono",monospace;font-weight:500}
.hunk{border-bottom:1px solid var(--hair)}
.code{background:#0d0d0f;font-family:"Geist Mono",monospace}
.code .l.p{background:#3fb9501f}.code .l.m{background:#f851491c}
.code .l.p>b{color:var(--g)}.code .l.m>b{color:var(--r)}
.hunk.flash{box-shadow:inset 3px 0 0 var(--y),0 0 0 1px var(--y)}
footer{border-top:1px solid var(--hair)}
aside{background:rgba(17,17,19,.92);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border-left:1px solid var(--rule);box-shadow:-30px 0 60px #0008}
.ah{border-bottom:1px solid var(--hair)}
.ah h3{font-stretch:100%;font-weight:600;font-size:18px;letter-spacing:-.02em;line-height:1.4;color:var(--mute)}
.close{border:1px solid var(--rule);border-radius:8px;min-width:36px;min-height:36px;font-size:18px;color:var(--mute)}
.close:hover{color:var(--ink)}
.chip{border-radius:999px;font:500 12px Geist,sans-serif;padding:3px 10px;border:1px solid}
.chip.green{background:#3fb9501a;color:var(--g);border-color:#3fb95055}.chip.yellow{background:#d9a5201a;color:var(--y);border-color:#d9a52055}.chip.red{background:#f851491a;color:var(--r);border-color:#f8514955}.chip.grey{background:none;color:var(--mute);border-color:var(--rule)}
.dtitle{font:600 22px/1.25 Geist,sans-serif;letter-spacing:-.025em;font-stretch:100%}
.facts dt{font:500 11px "Geist Mono",monospace;border-top:1px solid var(--hair)}
.loc{border:1px solid var(--rule);border-radius:10px;overflow:hidden}
.loc>summary{font-family:"Geist Mono",monospace;font-weight:500;background:#141417}
.loc .acts a{color:var(--mute)}.loc .acts a:hover{color:var(--ink)}
.redo{border-top:1px solid var(--hair)}
.redo h4{font-stretch:100%;font-weight:600;font-size:17px}
textarea,input.cmd{border:1px solid var(--rule);border-radius:10px;background:#0a0a0b;font-family:Geist,sans-serif}
input.cmd{font-family:"Geist Mono",monospace}
.btn{border-radius:999px;background:var(--ink);color:#0a0a0b;outline:0;font:500 14px Geist,sans-serif;min-height:38px;box-shadow:0 0 0 1px #fff3,0 8px 24px #ffffff14}
.btn:hover{background:#fff}
code{background:#ffffff12;border:1px solid #ffffff14;border-radius:5px}
summary:hover .car::before{border-left-color:var(--ink)}
@media(max-width:700px){.crumb{display:none}.band{padding:56px 0 40px}}
.phase>summary b::first-letter{text-transform:uppercase}
:focus-visible{outline:2px solid #ededef88!important;outline-offset:2px}

.band h1,.band.risk h1,.band.ok h1{background:none!important;-webkit-background-clip:initial!important;background-clip:initial!important;color:var(--ink)!important;font-weight:700!important;font-size:clamp(56px,8vw,96px)!important;letter-spacing:-.045em!important;display:flex;align-items:center;gap:18px}
.band.risk h1{color:var(--r)!important}
.band.ok h1{color:var(--g)!important}
.wi{width:.42em;height:.42em;flex:none;margin-left:.12em;align-self:center}
.band h1{gap:0!important}
.band .task{font:500 15px Geist,sans-serif!important;color:#c9c9ce!important;letter-spacing:0}
.band .task .lbl{font:500 11px "Geist Mono",monospace;text-transform:uppercase;letter-spacing:.08em;color:var(--mute);border:1px solid var(--rule);border-radius:6px;padding:2px 7px;margin-right:10px;vertical-align:2px}
.alert{display:inline-flex;gap:8px;align-items:baseline;background:#f851491f;border:1px solid #f8514966;color:#ffd7d4;border-radius:10px;padding:10px 14px;margin:4px 0 18px;font-size:15px}
.alert b{color:var(--r);font-weight:700}
#vpill.red{background:var(--r)!important;color:#fff!important;border-color:var(--r)!important;font-weight:600}
#vpill .dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#fff;margin-right:7px;vertical-align:1px;animation:blink 1.6s ease-in-out infinite}
@keyframes blink{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){#vpill .dot{animation:none}}
h2{font-weight:700!important;letter-spacing:-.03em!important}
.nlbl{font:500 11px "Geist Mono",monospace;text-transform:uppercase;letter-spacing:.08em;color:var(--mute);margin:22px 0 10px}

.panel{border:1px solid var(--hair);background:var(--paper);border-radius:14px;margin:14px 0 18px;overflow:hidden}
.phd{display:flex;gap:12px;align-items:baseline;padding:14px 18px;border-bottom:1px solid var(--hair)}
.phd b{font-weight:700}.phd span{color:var(--mute);font-size:13.5px}
.prow{display:grid;grid-template-columns:170px 90px 1fr;gap:14px;align-items:baseline;padding:12px 18px;border-top:1px solid var(--hair)}
.prow:first-of-type{border-top:0}
.pname{font-weight:600}
.pv{justify-self:start;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:600;border:1px solid}
.pv.r{background:var(--r);color:#fff;border-color:var(--r)}.pv.g{color:var(--g);border-color:#3fb95066;background:#3fb9501a}.pv.e{color:var(--mute);border-color:var(--rule)}
.ptop{color:#b5b5bb;font-size:14px}
.by{display:inline-flex;gap:6px;margin-left:10px;vertical-align:1px}
.by i{font:500 11px "Geist Mono",monospace;font-style:normal;color:var(--mute);border:1px solid var(--rule);border-radius:6px;padding:1px 6px}
.btn.run{background:var(--ink);color:#0a0a0b;border-color:var(--ink);font-weight:600}
.rst{font-size:13.5px;color:var(--mute);margin:8px 0 0}
.redobar{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:#16161a;border:1px solid var(--rule);border-radius:999px;padding:10px 18px;font-size:14px;z-index:30;box-shadow:0 10px 30px #0008}
.redobar a{color:var(--ink)}
.redobar .doing{color:var(--mute);font-family:"Geist Mono",monospace;font-size:12.5px}
.redobar{max-width:92vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.redobar.stale{white-space:normal;border-radius:14px;border-color:#e5484d;max-width:min(92vw,720px);line-height:1.45}
.redobar.stale .why{color:var(--mute);font-size:12.5px;margin-top:6px;max-height:6em;overflow:auto}
.spin{display:inline-block;width:11px;height:11px;border:2px solid var(--mute);border-top-color:var(--ink);border-radius:50%;margin-right:9px;vertical-align:-1px;animation:spin 1s linear infinite}
</style></head><body>
<header class="bar"><div class="wrap barin"><a class="brand" href="#" aria-label="Alibi"><svg class="logo" viewBox="0 0 32 32" aria-hidden="true"><defs><radialGradient id="lg" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs><circle class="glow" cx="16" cy="16" r="15" fill="url(#lg)"/><g fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="1.6"><circle class="r1" cx="16" cy="16" r="13" stroke-dasharray="58 24"/><circle class="r2" cx="16" cy="16" r="9" stroke-dasharray="36 21"/><circle class="r3" cx="16" cy="16" r="5" stroke-dasharray="20 11"/></g><circle cx="16" cy="16" r="1.7" fill="currentColor"/></svg><span>Alibi</span></a><span class="crumb" id="crumb"></span><span class="sp"></span><a class="ghost" href="runs/index.html">Past runs</a><span class="pill" id="vpill"></span></div></header>
<div class="band" id="band"><div class="halo"></div><div class="wrap"><p class="task" id="task"></p><h1 id="verdict"></h1><p class="top" id="top"></p></div></div>
<div class="wrap">
<div class="stats" id="stats"></div><div id="panel"></div>
<ol class="flags" id="flags"></ol><div id="notes"></div>
<h2>Run Breakdown</h2>
<div class="tabs"><button class="tab" id="tg" aria-pressed="true">Map</button><button class="tab" id="tl" aria-pressed="false">List</button>
<div class="key"><span><i style="background:var(--g)"></i>shown working</span><span><i style="background:var(--y)"></i>assumed</span><span><i style="background:var(--r)"></i>shown broken</span><span><i style="background:var(--k)"></i>waiting</span><span><svg width="26" height="10" aria-hidden="true"><line x1="0" y1="5" x2="26" y2="5" stroke="currentColor" stroke-width="1.6"/></svg> leads to</span><span><svg width="26" height="10" aria-hidden="true"><line x1="0" y1="5" x2="26" y2="5" stroke="currentColor" stroke-width="1.6" stroke-dasharray="3 4"/></svg> also supports</span></div></div>
<div class="stage" id="stage"><svg id="g" role="img" aria-label="Network map of the run"></svg><div class="hint" id="hint"></div></div>
<div class="list" id="list" hidden></div>
<h2>Every Step</h2><div id="phases"></div>
<h2>The Change</h2><div class="diff"><pre id="diff"></pre></div>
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
else if(D.verdict==='NO REVIEW'){band.className='band live';vp.className='pill grey';vp.textContent='Not reviewed';$('verdict').textContent='Not Reviewed';$('top').innerHTML=md(D.top||'No reviewer could run.')}
else{const ok=D.verdict==='OK';band.className='band '+(ok?'ok':'risk');vp.className='pill '+(ok?'green':'red');vp.innerHTML=ok?'OK':'<i class="dot"></i>At Risk';$('verdict').innerHTML=ok?'Looks Right':'At Risk<svg class="wi" viewBox="0 0 24 24" aria-label="warning"><path d="M12 3 2 20h20L12 3z" fill="currentColor"/><path d="M12 9v5" stroke="#0a0a0b" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="17.2" r="1.3" fill="#0a0a0b"/></svg>';$('top').innerHTML=md(D.top||'')}
const shown=ans.filter(a=>a.colour==='green').length;
$('stats').innerHTML=[[shown+'/'+ans.length,'goals shown working'],[dec.length,'decisions'],[chk.length,'checks'],[D.steps.length,'steps']].map(([b,t])=>`<div class="stat"><div class="big">${esc(b)}</div><span>${esc(t)}</span></div>`).join('');
const fl=D.flags.map((f,i)=>({...f,i}));
const multi=(D.panel||[]).length>1;
const li=f=>`<li class="${esc(f.severity)}" data-flag="${f.i}" tabindex="0"><span>${md(f.text)}${multi&&f.by?`<span class="by">${f.by.map(b=>`<i>${esc(b)}</i>`).join('')}</span>`:''}</span></li>`;
if(multi){const RL={'any-red':'any reviewer says At Risk','majority':'majority vote','all':'all must say At Risk'};const vt=v=>v==='AT RISK'?'At Risk':v==='OK'?'OK':'Error';$('panel').innerHTML=`<div class="panel"><div class="phd"><b>Reviewers</b><span>${D.panel.length} independent reviews · combined by ${esc(RL[D.rule]||D.rule)}</span></div>${D.panel.map(p=>`<div class="prow"><span class="pname">${esc(p.label)}</span><span class="pv ${p.verdict==='AT RISK'?'r':p.verdict==='OK'?'g':'e'}">${vt(p.verdict)}</span><span class="ptop">${md(p.top||'')}</span></div>`).join('')}</div>`;}
$('flags').innerHTML=fl.filter(f=>f.severity==='red').map(li).join('');
const yl=fl.filter(f=>f.severity!=='red');
$('notes').innerHTML=yl.length?`<div class="notes"><p class="nlbl">Smaller notes</p><ol class="flags">${yl.map(li).join('')}</ol></div>`:'';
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
const ROOT={id:'task',kind:'root',text:'The task',colour:(D.live||D.verdict==='NO REVIEW')?'grey':(D.verdict==='OK'?'green':'red'),links_to:[]};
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
  let L=lines.slice(0,3);if(lines.length>3){let t=L[2]+'...';while(!fits(t)&&t.length>4)t=t.slice(0,-4)+'...';L[2]=t}
  L=L.map(t=>{let u=t;while(!fits(u)&&u.length>4)u=u.slice(0,-4)+'...';return u});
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
let LIVE=false;fetch('/alibi/status',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(s=>{if(s&&s.claude){LIVE=true;if(s.running||s.reviewed===false)watch()}}).catch(()=>{});
function watch(){const bar=document.getElementById('redobar')||Object.assign(document.body.appendChild(document.createElement('div')),{id:'redobar',className:'redobar'});const tick=async()=>{let s;try{s=await (await fetch('/alibi/status',{cache:'no-store'})).json()}catch(e){return}if(s.running){bar.innerHTML=`<i class="spin"></i>Redoing <b>${esc((s.box||'').toUpperCase())}</b> · ${s.seconds}s${s.doing?` · <span class="doing">${esc(s.doing)}</span>`:''}`;setTimeout(tick,2000)}else if(s.reviewed===false){bar.className='redobar stale';bar.innerHTML=`<b>Code changed, not reviewed yet.</b> The redo of ${esc((s.box||'').toUpperCase())} ${s.code===0?'finished':'stopped (exit '+s.code+')'} without a new review, so the verdict on this page is from before the change. Type <code>${esc(s.review_cmd||'/alibi:review')}</code> to review again.${s.result?`<div class="why">${esc(s.result)}</div>`:''}`}else if(s.code===0){bar.innerHTML='Redo finished. Reloading...';setTimeout(()=>location.reload(),1200)}else{bar.innerHTML=`Redo stopped (exit ${s.code}). See .alibi/redo.log`}};tick()}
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
 const rb=$('run');if(rb)rb.addEventListener('click',async()=>{const t=note.value.trim();if(!t){$('rst').textContent='Write what is wrong first.';return}rb.disabled=true;$('rst').textContent='Starting...';try{const r=await fetch('/alibi/redo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({box:cur.id,note:t})});const j=await r.json();$('rst').textContent=j.ok?'Started. The agent is working on it.':j.msg;if(j.ok)watch();else rb.disabled=false}catch(e){$('rst').textContent='Could not reach Alibi. Use the command instead.';rb.disabled=false}});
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
