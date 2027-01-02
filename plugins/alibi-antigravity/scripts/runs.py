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
    # Saving the same review again (a retry after a blocked first try) reuses its archive, not a second copy.
    try:
        last = sorted(x for x in os.listdir(os.path.join(d, "runs")) if os.path.isdir(os.path.join(d, "runs", x)))[-1]
        same = lambda f: os.path.exists(os.path.join(d, f)) and os.path.exists(os.path.join(d, "runs", last, f)) and \
            open(os.path.join(d, f), "rb").read() == open(os.path.join(d, "runs", last, f), "rb").read()
        if same("review.json") and same("run.jsonl"):
            run_id = last
    except (OSError, IndexError):
        pass
    dest = os.path.join(d, "runs", run_id)
    os.makedirs(dest, exist_ok=True)
    for f in KEEP:
        if os.path.exists(os.path.join(d, f)):
            shutil.copy2(os.path.join(d, f), os.path.join(dest, f))
    s = summary(d, run_id, project)
    with open(os.path.join(dest, "summary.json"), "w") as f:
        json.dump(s, f)
    index(d)
    try:
        os.makedirs(HOME_DIR, exist_ok=True)
        page = os.path.join(dest, "review.html")
        listed = os.path.exists(os.path.join(HOME_DIR, "runs.jsonl")) and any(
            json.dumps(page)[1:-1] in l for l in open(os.path.join(HOME_DIR, "runs.jsonl"), encoding="utf-8", errors="replace"))
        with open(os.path.join(HOME_DIR, "runs.jsonl"), "a") as f:
            if not listed: f.write(json.dumps({**s, "page": os.path.join(dest, "review.html")}) + "\n")
        build_all()
    except OSError as e:
        # An agent's sandbox can block writing outside the project. The run is still kept in the project.
        print(f"Saved in this project only: could not write to {HOME_DIR} ({e.__class__.__name__}). "
              "To add it to the all-projects list and Project Runs, run this command again outside the sandbox.")
        print(os.path.join(d, "runs", "index.html"))
        return
    print(os.path.join(d, "runs", "index.html"))
    try:  # also send it to the team's cloud project, unless that is turned off in settings (nothing is sent before sign-in)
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
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Geist:wght@300..800&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{--bg:#f3f2ee;--paper:#fff;--ink:#111;--mute:#6b6a65;--hair:#d9d7cf;--g:#1f7a4d;--y:#e0a100;--r:#c8102e;--k:#8b8a85}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Geist,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:40px 28px}
h1{font-weight:900;font-stretch:70%;font-size:64px;line-height:.95;margin:16px 0 12px;text-transform:uppercase}
.sum{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-top:1.5px solid var(--ink);border-bottom:1.5px solid var(--ink);margin:24px 0 30px}
.sum div{padding:14px 16px 14px 0}.sum div+div{padding-left:16px;border-left:1px solid var(--hair)}
.sum b{display:block;font-weight:800;font-stretch:75%;font-size:36px;line-height:1}.sum span{color:var(--mute);font-size:13px}
.filters{display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap}
.filters button{border:1.5px solid var(--ink);background:none;padding:6px 12px;font:500 13px Geist;cursor:pointer;color:var(--ink)}
.filters button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
table{width:100%;border-collapse:collapse}
th{font:600 11px "Geist Mono",monospace;text-transform:uppercase;letter-spacing:.06em;color:var(--mute);text-align:left;padding:8px 10px 8px 0;border-bottom:1.5px solid var(--ink)}
td{padding:14px 10px 14px 0;border-bottom:1px solid var(--hair);vertical-align:top}
tr.run{cursor:pointer}tr.run:hover td{background:#ebe9e2}
.v{display:inline-block;font:600 12px "Geist Mono",monospace;padding:3px 8px;color:#fff;white-space:nowrap}
.v.OK{background:var(--g)}.v.AT{background:var(--r)}.v.NO{background:var(--k)}
.task{font-weight:600}.top{color:var(--mute);font-size:13.5px;margin-top:3px}
.mono{font:12px "Geist Mono",monospace;color:var(--mute);white-space:nowrap}
code{font:.9em "Geist Mono",monospace;background:rgba(127,127,127,.16);padding:.05em .35em}
a{color:inherit}.empty{color:var(--mute);padding:30px 0}
@media(max-width:700px){.sum{grid-template-columns:repeat(2,minmax(0,1fr))}.hide-s{display:none}h1{font-size:44px}}

:root{color-scheme:dark;--bg:#0a0a0b;--paper:#111113;--ink:#ededef;--mute:#8a8a90;--hair:#222226;--rule:#2c2c31;--g:#3fb950;--y:#d9a520;--r:#f85149;--k:#6e6e75}
body{font:15px/1.55 Geist,system-ui,sans-serif;letter-spacing:-.005em;-webkit-font-smoothing:antialiased;background:var(--bg);color:var(--ink)}
.bar{position:sticky;top:0;z-index:5;background:rgba(10,10,11,.72);backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px);border-bottom:1px solid var(--hair)}
.barin{display:flex;align-items:center;gap:14px;height:58px;max-width:1180px;margin:0 auto;padding:0 28px}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);text-decoration:none;font-weight:600;font-size:17px;letter-spacing:-.02em}
.logo{width:26px;height:26px;color:var(--ink);overflow:visible}
.logo .glow{opacity:.12;animation:pulse 4s ease-in-out infinite;transform-origin:16px 16px}
.logo .r1{transform-origin:16px 16px;animation:spin 14s linear infinite}.logo .r2{transform-origin:16px 16px;animation:spin 9s linear infinite reverse}.logo .r3{transform-origin:16px 16px;animation:spin 6s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}@keyframes pulse{50%{opacity:.32;transform:scale(1.12)}}
@media (prefers-reduced-motion:reduce){.logo *{animation:none!important}}
.crumb{color:var(--mute);font:13px "Geist Mono",monospace;padding-left:14px;border-left:1px solid var(--hair)}
.sp{flex:1}
h1{font-weight:600!important;font-stretch:100%!important;letter-spacing:-.04em!important;text-transform:none!important;line-height:1.02!important}
code{background:#ffffff12!important;border:1px solid #ffffff14;border-radius:5px}

.wrap{max-width:1180px!important;padding:48px 28px!important}
h1{font-size:56px!important;margin:8px 0 10px!important}
.sum{border:1px solid var(--hair)!important;border-radius:14px;background:var(--paper);overflow:hidden}
.sum div{padding:18px 20px!important}.sum b{font-weight:600!important;font-stretch:100%!important;font-size:30px!important}
.filters button{border:1px solid var(--rule)!important;border-radius:999px;color:var(--mute)!important;font:500 13.5px Geist,sans-serif!important}
.filters button[aria-pressed=true]{background:var(--ink)!important;color:#0a0a0b!important;border-color:var(--ink)!important}
th{border-bottom:1px solid var(--rule)!important;color:var(--mute)!important}td{border-bottom:1px solid var(--hair)!important}
tr.run:hover td{background:#151518!important}
.v{border-radius:999px;font:500 12px Geist,sans-serif!important;padding:3px 10px!important;border:1px solid}
.v.OK{background:#3fb9501a!important;color:var(--g)!important;border-color:#3fb95055}.v.AT{background:var(--r)!important;color:#fff!important;border-color:var(--r)!important;font-weight:600!important}
h1{font-weight:700!important;letter-spacing:-.045em!important}.v.NO{background:none!important;color:var(--mute)!important;border-color:var(--rule)}
.top{color:var(--mute)!important}
</style></head><body><header class="bar"><div class="barin"><a class="brand" href="#"><svg class="logo" viewBox="0 0 32 32" aria-hidden="true"><defs><radialGradient id="lg" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs><circle class="glow" cx="16" cy="16" r="15" fill="url(#lg)"/><g fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="1.6"><circle class="r1" cx="16" cy="16" r="13" stroke-dasharray="58 24"/><circle class="r2" cx="16" cy="16" r="9" stroke-dasharray="36 21"/><circle class="r3" cx="16" cy="16" r="5" stroke-dasharray="20 11"/></g><circle cx="16" cy="16" r="1.7" fill="currentColor"/></svg><span>Alibi</span></a><span class="crumb">past runs</span><span class="sp"></span></div></header><div class="wrap">
<h1>__H1__</h1><p style="color:var(--mute);margin:0">__SUB__</p>
<div class="sum" id="sum"></div>
<div class="filters"><button data-f="all" aria-pressed="true">All</button><button data-f="AT RISK" aria-pressed="false">At Risk</button><button data-f="OK" aria-pressed="false">OK</button></div>
<table><thead><tr><th>Verdict</th><th>Task</th>__PROJTH__<th class="hide-s">Goals</th><th class="hide-s">When</th></tr></thead><tbody id="rows"></tbody></table>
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
 document.getElementById('rows').innerHTML=rows.length?rows.map(r=>`<tr class="run" data-href="${esc(r.page)}"><td><span class="v ${esc(r.verdict.split(' ')[0])}">${r.verdict==='AT RISK'?'At Risk':esc(r.verdict)}</span></td><td><a class="task" href="${esc(r.page)}">${md(r.task||'(no task text)')}</a>${r.top?`<div class="top">${md(r.top)}</div>`:''}</td>${ALL?`<td class="mono">${esc((r.project||'').split('/').pop())}</td>`:''}<td class="mono hide-s">${r.goals_total?r.goals_ok+'/'+r.goals_total:'-'}${r.red_flags?` · ${r.red_flags} red`:''}</td><td class="mono hide-s">${esc(r.finished||'')}</td></tr>`).join(''):`<tr><td colspan="5" class="empty">No runs here yet.</td></tr>`;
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
