#!/usr/bin/env python3
"""Keep every Alibi run, and list them.

  runs.py save [ALIBI_DIR]   archive the current run into ALIBI_DIR/runs/<time>/ and rebuild both lists
  runs.py index [ALIBI_DIR]  rebuild ALIBI_DIR/runs/index.html (this project's runs)
  runs.py all                rebuild ~/.alibi/index.html (every project on this machine)
  runs.py gate [ALIBI_DIR]   exit 1 if the latest run is AT RISK (for a pre-push hook or CI)

Runs stay on this machine, unless cloud saving is turned on in settings (see cloud.py)."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import re
import html, json, os, shutil, sys, time

HOME_DIR = os.path.join(os.path.expanduser("~"), ".alibi")
KEEP = ["brief.json", "review.json", "review.html", "patch.diff", "map.jsonl", "run.jsonl", "status.txt"]


def load(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return default


def summary(d, run_id, project):
    brief = load(os.path.join(d, "brief.json"), {}) or {}
    rev = load(os.path.join(d, "review.json"), {}) or {}
    goals = rev.get("goals") or rev.get("answers") or []
    ok = sum(1 for g in goals if g.get("status") == "HONOURED")
    nsteps = 0
    try:
        nsteps = sum(1 for l in open(os.path.join(d, "run.jsonl")) if l.strip())
    except Exception:
        pass
    reds = sum(1 for f in rev.get("flags", []) if f.get("severity") == "red")
    return {"id": run_id, "project": project, "task": re.sub(r"\s*\(full report in [^)]*\)\s*$", "", brief.get("task", ""), flags=re.I)[:300],
            "verdict": rev.get("verdict") or "NO REVIEW", "top": rev.get("top_flag") or "",
            "goals_ok": ok, "goals_total": len(goals), "red_flags": reds, "steps": nsteps,
            "reviewer": rev.get("reviewer", ""), "started": brief.get("started", ""),
            "finished": time.strftime("%Y-%m-%d %H:%M")}


def save(d):
    d = os.path.abspath(d)
    project = os.path.dirname(d)
    run_id = time.strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(d, "runs", run_id)
    os.makedirs(dest, exist_ok=True)
    for f in KEEP:
        if os.path.exists(os.path.join(d, f)):
            shutil.copy2(os.path.join(d, f), os.path.join(dest, f))
    s = summary(d, run_id, project)
    with open(os.path.join(dest, "summary.json"), "w") as f:
        json.dump(s, f)
    os.makedirs(HOME_DIR, exist_ok=True)
    with open(os.path.join(HOME_DIR, "runs.jsonl"), "a") as f:
        f.write(json.dumps({**s, "page": os.path.join(dest, "review.html")}) + "\n")
    index(d)
    build_all()
    print(os.path.join(d, "runs", "index.html"))
    try:  # also send it to the team's cloud project, if that is turned on in settings (off by default)
        import cloud
        cloud.upload(d)
    except Exception as e:
        print(f"Could not save this run to the cloud: {e}. It is still saved on this computer.")


def project_runs(d):
    root = os.path.join(d, "runs")
    out = []
    if os.path.isdir(root):
        for r in sorted(os.listdir(root), reverse=True):
            s = load(os.path.join(root, r, "summary.json"))
            if s:
                s["page"] = os.path.join(r, "review.html")
                out.append(s)
    return out


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{color-scheme:light dark;--bg:#fff;--paper:#f6f8fa;--ink:#1f2328;--mute:#59636e;--hair:#d1d9e0;--rule:#d1d9e0;--g:#1a7f37;--y:#9a6700;--r:#cf222e;--k:#818b98;--accent:#0969da}
@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--paper:#151b23;--ink:#e6edf3;--mute:#9198a1;--hair:#30363d;--rule:#3d444d;--g:#3fb950;--y:#d29922;--r:#f85149;--k:#6e7681;--accent:#4493f8}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif}
a{color:var(--accent)}
.bar{background:var(--paper);border-bottom:1px solid var(--hair)}
.barin{display:flex;align-items:center;gap:12px;height:52px;max-width:1080px;margin:0 auto;padding:0 24px}
.brand{display:flex;align-items:center;gap:8px;color:var(--ink);text-decoration:none;font-weight:600;font-size:15px}
.logo{width:20px;height:20px;color:var(--ink)}
.crumb{color:var(--mute);font-size:14px;padding-left:12px;border-left:1px solid var(--hair)}
.sp{flex:1}
.wrap{max-width:1080px;margin:0 auto;padding:24px 24px 60px}
h1{font-size:24px;font-weight:600;margin:0 0 4px}
.sub{color:var(--mute);margin:0 0 16px}
.sum,.stats{display:flex;gap:24px;margin:0 0 16px;color:var(--mute);font-size:13px}
.sum div,.stats div{display:flex;gap:6px;align-items:baseline}
.sum b,.stats b{color:var(--ink);font-weight:600;font-size:14px}
.tools{display:flex;gap:8px;align-items:center;margin:0 0 12px;flex-wrap:wrap}
.filters{display:flex;gap:0;margin:0 0 12px}
.filters button{height:30px;padding:0 12px;border:1px solid var(--rule);background:var(--paper);color:var(--ink);font:500 13px inherit;font-family:inherit;cursor:pointer}
.filters button:first-child{border-radius:6px 0 0 6px}.filters button:last-child{border-radius:0 6px 6px 0}.filters button+button{border-left:0}
.filters button[aria-pressed=true]{background:var(--bg);font-weight:600;box-shadow:inset 0 -2px 0 var(--accent)}
input{height:32px;background:var(--bg);color:var(--ink);border:1px solid var(--rule);border-radius:6px;padding:0 10px;font:14px inherit;font-family:inherit;width:100%}
input:focus{outline:2px solid var(--accent);outline-offset:-1px;border-color:var(--accent)}
.filter input{max-width:320px}
button.primary,#go{height:32px;padding:0 14px;border:1px solid rgba(31,35,40,.15);border-radius:6px;background:var(--g);color:#fff;font:500 14px inherit;font-family:inherit;cursor:pointer}
.card,.box{border:1px solid var(--hair);border-radius:6px;overflow:hidden}
.set{padding:12px 14px;display:grid;grid-template-columns:1fr 1fr 1fr auto;gap:10px;align-items:end;margin-bottom:16px;overflow:visible}
@media (max-width:760px){.set{grid-template-columns:1fr}}
.lab{display:block;font-size:12px;font-weight:600;margin-bottom:4px}
table{width:100%;border-collapse:collapse}
th{text-align:left;font-size:12px;font-weight:600;color:var(--mute);padding:8px 14px;background:var(--paper);border-bottom:1px solid var(--hair)}
td{padding:10px 14px;border-top:1px solid var(--hair);vertical-align:top}
tbody tr:first-child td{border-top:0}
tr.run{cursor:pointer}tr.run:hover td{background:var(--paper)}
.v{display:inline-flex;align-items:center;gap:6px;font-size:13px;white-space:nowrap}
.v::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--k)}
.v.ok::before,.v.OK::before{background:var(--g)}.v.risk::before,.v.AT::before{background:var(--r)}
.v.risk,.v.AT{color:var(--r);font-weight:500}
.t,.task{font-weight:600;color:var(--ink)}.f,.top{color:var(--mute);font-size:13px;margin-top:2px}
a.task{text-decoration:none}a.task:hover{color:var(--accent);text-decoration:underline}
.m,.mono{font:12px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--mute);white-space:nowrap}
code{font:85% ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:rgba(129,139,152,.15);padding:.15em .4em;border-radius:6px}
.msg,.empty{padding:24px;color:var(--mute);text-align:center}
.del{height:24px;padding:0 8px;background:var(--paper);border:1px solid var(--rule);color:var(--mute);border-radius:6px;font:12px inherit;font-family:inherit;cursor:pointer}
.del:hover{color:var(--r);border-color:var(--r)}
.del.sure{color:#fff;background:var(--r);border-color:var(--r)}
@media(max-width:700px){.hide-s{display:none}}
</style></head><body><header class="bar"><div class="barin"><a class="brand" href="#"><svg class="logo" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0Zm0 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13Zm3.03 3.97a.75.75 0 0 1 0 1.06l-3.75 3.75a.75.75 0 0 1-1.06 0L4.47 8.53a.75.75 0 1 1 1.06-1.06l1.22 1.22 3.22-3.22a.75.75 0 0 1 1.06 0Z"/></svg><span>Alibi</span></a><span class="crumb">Past runs</span><span class="sp"></span></div></header><div class="wrap">
<h1>__H1__</h1><p class="sub">__SUB__</p>
<div class="sum" id="sum"></div>
<div class="filters"><button data-f="all" aria-pressed="true">All</button><button data-f="AT RISK" aria-pressed="false">At risk</button><button data-f="OK" aria-pressed="false">OK</button></div>
<div class="box"><table><thead><tr><th>Verdict</th><th>Task</th>__PROJTH__<th class="hide-s">Goals</th><th class="hide-s">When</th></tr></thead><tbody id="rows"></tbody></table></div>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
const R=JSON.parse(document.getElementById('data').textContent),ALL=__ALL__;
const md=s=>esc(s).replace(/`([^`]+)`/g,'<code>$1</code>');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const risk=R.filter(r=>r.verdict==='AT RISK').length,ok=R.filter(r=>r.verdict==='OK').length;
const g=R.reduce((a,r)=>[a[0]+r.goals_ok,a[1]+r.goals_total],[0,0]);
document.getElementById('sum').innerHTML=[[R.length,'runs'],[risk,'at risk'],[ok,'OK'],[g[1]?Math.round(100*g[0]/g[1])+'%':'-','goals shown working']].map(([b,t])=>`<div><b>${b}</b><span>${t}</span></div>`).join('');
function draw(f){const rows=R.filter(r=>f==='all'||r.verdict===f);
 document.getElementById('rows').innerHTML=rows.length?rows.map(r=>`<tr class="run" data-href="${esc(r.page)}"><td><span class="v ${esc(r.verdict.split(' ')[0])}">${r.verdict==='AT RISK'?'At risk':esc(r.verdict)}</span></td><td><a class="task" href="${esc(r.page)}">${md(r.task||'(no task text)')}</a>${r.top?`<div class="top">${md(r.top)}</div>`:''}</td>${ALL?`<td class="mono">${esc((r.project||'').split('/').pop())}</td>`:''}<td class="mono hide-s">${r.goals_total?r.goals_ok+'/'+r.goals_total:'-'}${r.red_flags?` · ${r.red_flags} red`:''}</td><td class="mono hide-s">${esc(r.finished||'')}</td></tr>`).join(''):`<tr><td colspan="5" class="empty">No runs here yet.</td></tr>`;
 document.querySelectorAll('tr.run').forEach(t=>t.addEventListener('click',e=>{if(e.target.tagName!=='A')location.href=t.dataset.href}))}
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed',x===b));draw(b.dataset.f)}));
draw('all');
</script></body></html>"""


def page(runs, title, h1, sub, all_projects):
    blob = json.dumps(runs).replace("</", "<\\/")
    return (PAGE.replace("__TITLE__", html.escape(title)).replace("__H1__", html.escape(h1)).replace("__SUB__", html.escape(sub))
            .replace("__PROJTH__", '<th>Project</th>' if all_projects else "").replace("__ALL__", "true" if all_projects else "false")
            .replace("__DATA__", blob))


def index(d):
    d = os.path.abspath(d)
    runs = project_runs(d)
    os.makedirs(os.path.join(d, "runs"), exist_ok=True)
    name = os.path.basename(os.path.dirname(d))
    with open(os.path.join(d, "runs", "index.html"), "w") as f:
        f.write(page(runs, f"Alibi runs: {name}", "Past runs", f"{name}: every Alibi run in this project, newest first.", False))


def build_all():
    runs = []
    try:
        for l in open(os.path.join(HOME_DIR, "runs.jsonl")):
            if l.strip():
                r = json.loads(l)
                if os.path.exists(r.get("page", "")):
                    runs.append(r)
    except Exception:
        pass
    runs.sort(key=lambda r: r.get("id", ""), reverse=True)
    os.makedirs(HOME_DIR, exist_ok=True)
    with open(os.path.join(HOME_DIR, "index.html"), "w") as f:
        f.write(page(runs, "Alibi: all runs", "All Runs", "Every Alibi run on this machine, newest first.", True))
    return os.path.join(HOME_DIR, "index.html")


def gate(d):
    runs = project_runs(os.path.abspath(d))
    cur = load(os.path.join(d, "review.json"), {}) or {}
    verdict = cur.get("verdict") or (runs[0]["verdict"] if runs else None)
    top = cur.get("top_flag") or (runs[0]["top"] if runs else "")
    if verdict == "AT RISK":
        print(f"Alibi: latest run is AT RISK. {top}\nOpen {os.path.join(d, 'review.html')} before pushing.")
        sys.exit(1)
    print(f"Alibi: latest run is {verdict or 'not reviewed'}.")


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    d = a[1] if len(a) > 1 else ".alibi"
    if cmd == "save":
        save(d)
    elif cmd == "index":
        index(d)
        print(os.path.join(d, "runs", "index.html"))
    elif cmd == "all":
        print(build_all())
    elif cmd == "gate":
        gate(d)
    else:
        print(__doc__)
