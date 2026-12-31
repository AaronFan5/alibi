#!/usr/bin/env python3
"""Alibi settings page. Serves a small page on localhost, saves the choices, then exits.

  config_ui.py [--project DIR]     open the page (saves to DIR/.alibi/config.json if --project, else ~/.alibi/config.json)
  config_ui.py show [DIR]          print the settings that apply in DIR
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
import cloud

DEFAULT = {"reviewers": [{"kind": "claude", "model": "auto"}], "rule": "any-red"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
STRENGTHS = [["", "Default"], ["low", "Low"], ["medium", "Medium"], ["high", "High"], ["xhigh", "Extra high"], ["max", "Max"]]
# Company first, then its models. Model ids are what each tool's --model flag takes; "" lets the tool pick.
# "top" marks the ones to offer first where a question can only show a few options.
PRESETS = {
    "claude": {"l": "Claude (Anthropic)", "eff": STRENGTHS, "models": [
        ["auto", "Auto: Sonnet, or Opus for big runs", 1], ["opus", "Opus", 1], ["sonnet", "Sonnet", 1], ["haiku", "Haiku", 0]]},
    "codex": {"l": "OpenAI (Codex)", "eff": STRENGTHS, "models": [
        ["", "Default: Codex picks", 1], ["gpt-6.2-sol", "GPT-6.2 Sol (Plus plan and up)", 1], ["gpt-6.2-astra", "GPT-6.2 Astra", 1],
        ["gpt-6.1-terra", "GPT-6.1 Terra", 0], ["gpt-6.1-sol", "GPT-6.1 Sol", 0], ["gpt-6-astra", "GPT-6 Astra", 0],
        ["gpt-6-luna", "GPT-6 Luna (Free and Go plans)", 0]]},
    # agy names each strength as its own model ID (gemini-helium-high, ...); panel.py joins model + strength.
    "gemini": {"l": "Google (Antigravity)", "eff": STRENGTHS[:5], "models": [
        ["", "Default: Antigravity picks", 1], ["gemini-helium", "Gemini Helium", 1], ["gemini-4-hydrogen", "Gemini Hydrogen", 1]]},
    "custom": {"l": "Other (your own command)", "eff": None, "models": None},
}
RULE_NAMES = {"any-red": "Any reviewer says At Risk", "majority": "Majority vote", "all": "All must say At Risk"}

def paths(project=None):
    g = os.path.join(os.path.expanduser("~"), ".alibi", "config.json")
    p = os.path.join(project, ".alibi", "config.json") if project else None
    return g, p

def load(project=None):
    g, p = paths(project)
    for f in (p, g):
        if f and os.path.exists(f):
            try:
                d = json.load(open(f)); d["_from"] = f; return d
            except Exception:
                pass
    d = dict(DEFAULT); d["_from"] = "default"; return d

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Alibi settings</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{color-scheme:light dark;--bg:#fff;--paper:#f6f8fa;--ink:#1f2328;--mute:#59636e;--hair:#d1d9e0;--rule:#d1d9e0;--g:#1a7f37;--r:#cf222e;--accent:#0969da}
@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--paper:#151b23;--ink:#e6edf3;--mute:#9198a1;--hair:#30363d;--rule:#3d444d;--g:#3fb950;--r:#f85149;--accent:#4493f8}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif}
a{color:var(--accent)}
.bar{background:var(--paper);border-bottom:1px solid var(--hair)}
.barin{display:flex;align-items:center;gap:12px;height:52px;max-width:820px;margin:0 auto;padding:0 24px}
.brand{display:flex;align-items:center;gap:8px;font-weight:600;font-size:15px}
.logo{width:20px;height:20px}
.crumb{color:var(--mute);font-size:14px;padding-left:12px;border-left:1px solid var(--hair)}
.wrap{max-width:820px;margin:0 auto;padding:24px 24px 60px}
h1{font-size:24px;font-weight:600;margin:0 0 4px}
.sub{color:var(--mute);margin:0 0 8px}
h2{font-size:16px;font-weight:600;margin:28px 0 4px;padding-top:20px;border-top:1px solid var(--hair)}
.hint{color:var(--mute);margin:0 0 12px}
.card{border:1px solid var(--hair);border-radius:6px}
.row{display:grid;grid-template-columns:24px minmax(0,1fr) minmax(0,1.3fr) minmax(0,.9fr) 32px;gap:10px;align-items:start;padding:10px 14px;border-top:1px solid var(--hair)}
.row:first-child{border-top:0}
.row>.n,.row>.x{margin-top:22px}
.cell{display:flex;flex-direction:column;gap:4px;min-width:0}
.lab{font-size:12px;font-weight:600}
.sm{font-size:12px;color:var(--mute)}
@media (max-width:640px){.row{grid-template-columns:22px 1fr 32px}.row>.cell{grid-column:2}.row>.x{grid-column:3;grid-row:1}}
.n{font:12px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--mute)}
select,input{width:100%;height:32px;background:var(--bg);color:var(--ink);border:1px solid var(--rule);border-radius:6px;padding:0 10px;font:14px inherit;font-family:inherit}
select:focus,input:focus{outline:2px solid var(--accent);outline-offset:-1px;border-color:var(--accent)}
.x{width:28px;height:28px;border-radius:6px;border:1px solid var(--rule);background:var(--paper);color:var(--mute);font-size:16px;line-height:1;cursor:pointer}
.x:hover{color:var(--r);border-color:var(--r)}
.add{margin-top:8px;height:32px;border:1px solid var(--rule);background:var(--paper);color:var(--ink);border-radius:6px;padding:0 12px;font:500 14px inherit;font-family:inherit;cursor:pointer}
.add:hover{background:var(--hair)}
.opts{display:flex;gap:0;flex-wrap:wrap}
.opt{height:30px;border:1px solid var(--rule);padding:0 12px;cursor:pointer;color:var(--ink);font:13px inherit;font-family:inherit;background:var(--paper)}
#rule .opt:first-child{border-radius:6px 0 0 6px}#rule .opt:last-child{border-radius:0 6px 6px 0}#rule .opt+.opt{border-left:0}
.opt[aria-pressed=true]{background:var(--bg);font-weight:600;box-shadow:inset 0 -2px 0 var(--accent)}
.pair .opt{border-radius:6px}
.note{color:var(--mute);margin-top:8px}
code{font:85% ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:rgba(129,139,152,.15);border-radius:6px;padding:.15em .4em;color:var(--ink)}
.foot{display:flex;gap:12px;align-items:center;margin-top:28px;padding-top:16px;border-top:1px solid var(--hair)}
.save{height:32px;background:var(--g);color:#fff;border:1px solid rgba(31,35,40,.15);border-radius:6px;padding:0 16px;font:500 14px inherit;font-family:inherit;cursor:pointer}
.status{color:var(--g)}
.cl{padding:12px 14px;display:flex;flex-direction:column;gap:12px}
.chk{display:flex;gap:8px;align-items:center;cursor:pointer;font-weight:500}.chk input{width:auto;height:auto}
.pair{display:flex;gap:10px;align-items:center}.pair input{flex:1}
.cost{font-size:12px;color:var(--mute);margin-left:auto}
details summary{color:var(--accent)}
</style></head><body>
<header class="bar"><div class="barin"><div class="brand"><svg class="logo" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0Zm0 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13Zm3.03 3.97a.75.75 0 0 1 0 1.06l-3.75 3.75a.75.75 0 0 1-1.06 0L4.47 8.53a.75.75 0 1 1 1.06-1.06l1.22 1.22 3.22-3.22a.75.75 0 0 1 1.06 0Z"/></svg>Alibi</div><span class="crumb">Settings</span></div></header>
<div class="wrap">
<h1>Settings</h1><p class="sub" id="scope"></p>

<h2>Agent model</h2>
<p class="hint">The model doing the work is chosen in Claude Code or Codex with <code>/model</code>. Alibi can't change it, but it reviews any model's work.</p>

<h2>Reviewers</h2>
<p class="hint">Each reviewer checks the run on its own. Reviewers from different companies make different mistakes, so a mixed panel catches more.</p>
<div class="card" id="rows"></div>
<button class="add" id="add">+ Add reviewer</button>
<p class="note">Pick the company, then one of its models. <b>Default</b> lets that tool choose, which always works with your plan. <b>Strength</b> is how hard the reviewer thinks: higher catches more but takes longer and uses more of your plan.</p>
<p class="note">OpenAI and Google reviewers run through their own command-line tool on your computer, using your account with them. Install it first: Codex <code>npm i -g @openai/codex</code>, Google <a href="https://antigravity.google/docs/cli" target="_blank">Antigravity CLI</a> (<code>agy</code>, sign in once by running <code>agy</code>). Alibi never handles API keys. Inside Codex, Claude reviewers run through the <code>claude</code> command.</p>

<h2>Combined verdict</h2>
<p class="hint">How the reviewers' verdicts become one.</p>
<div class="opts" id="rule"></div>

<h2>Project runs</h2>
<p class="hint">Off by default. When it's on, every review is also saved to Alibi's cloud, and each of your projects gets its own private Project Runs page listing every run (<code>/alibi:runs cloud</code>). Runs always stay on this computer too.</p>
<div class="card cl">
<label class="chk"><input type="checkbox" id="cl_on"> Save every review to the cloud</label>
<details id="cl_adv"><summary class="sm" style="cursor:pointer">Use your own Supabase project instead (advanced)</summary>
<p class="sm">Leave these empty to use Alibi's cloud. To keep runs in your own free <a href="https://supabase.com" target="_blank">Supabase</a> project, run <code>cloud/schema.sql</code> from the Alibi repo in its SQL Editor, then paste its URL and publishable key here. Never paste the secret (service_role) key.</p>
<div class="cell"><span class="lab">Project URL</span><input id="cl_url" placeholder="https://xxxx.supabase.co" autocomplete="off"></div>
<div class="cell" style="margin-top:10px"><span class="lab">Publishable key</span><input id="cl_key" placeholder="sb_publishable_… (Project Settings → API Keys)" autocomplete="off"></div>
</details>
<span class="sm">Each project gets its own private key automatically, so its runs stay separate. To share one project's runs later, run <code>/alibi:runs share</code> in it. </span>
<div class="pair"><button class="opt" id="cl_test" type="button">Test connection</button><span class="sm" id="cl_st"></span></div>
<p class="sm">What is sent: the task, the review (verdict, goals, flags), the review page and the project's folder name, never its full path. Not your code files, though the review page includes the agent's code change.</p>
</div>

<div class="foot"><button class="save" id="save">Save</button><span class="status" id="st"></span><span class="cost" id="cost"></span></div>
</div>
<script>
// Company first, then that company's models. Model ids are what each tool's --model flag takes.
const CO=__PRESETS__;
const OTHER='__other';
const RULES=[['any-red','Any reviewer says At Risk'],['majority','Majority vote'],['all','All must say At Risk']];
let C=__CONFIG__;
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
$('scope').textContent=C._scope==='project'?'Saved for this project only ('+C._path+').':'Saved for all your projects ('+C._path+').';
const co=r=>r.kind==='claude'?'claude':(r.tool||'custom');
// Older settings typed names by hand (e.g. "Sol"): match them to a preset where we can.
function tidy(r){const c=CO[co(r)];if(!c||!c.models||!r.model)return r;const m=r.model.trim().toLowerCase();
 const hit=c.models.find(([v,l])=>v.toLowerCase()===m||l.toLowerCase().split(' (')[0]===m||l.toLowerCase().split(' (')[0].endsWith(' '+m));
 if(hit)r.model=hit[0];return r}
C.reviewers=(C.reviewers||[]).map(tidy);
function opts(list,cur){return list.map(([v,l])=>`<option value="${esc(v)}" ${v===cur?'selected':''}>${esc(l)}</option>`).join('')}
function draw(){
 $('rows').innerHTML=C.reviewers.map((r,i)=>{
  const k=co(r),c=CO[k]||CO.custom;
  const company=`<div class="cell"><span class="lab">Company</span><select data-i="${i}" class="co" aria-label="Reviewer company">${Object.entries(CO).map(([v,x])=>`<option value="${v}" ${v===k?'selected':''}>${x.l}</option>`).join('')}</select></div>`;
  let model,eff;
  if(c.models){
   const preset=!r._other&&c.models.some(([v])=>v===(r.model||''));
   const cur=preset?(r.model||''):OTHER;
   model=`<div class="cell"><span class="lab">Model</span><select data-i="${i}" class="mdl" aria-label="Reviewer model">${opts(c.models,cur)}<option value="${OTHER}" ${cur===OTHER?'selected':''}>Another model ID…</option></select>`+
    (cur===OTHER?`<input data-i="${i}" class="mid" placeholder="exact model ID, e.g. gpt-6.2-sol" value="${esc(r.model||'')}"><span class="sm">Must be the tool's exact ID. A wrong ID makes the review fail.</span>`:'')+`</div>`;
  }else{
   model=`<div class="cell"><span class="lab">Command</span><input data-i="${i}" class="cmd" placeholder="gets the prompt on stdin, e.g. ollama run llama3" value="${esc(r.cmd||'')}"></div>`;
  }
  eff=c.eff?`<div class="cell"><span class="lab">Strength</span><select data-i="${i}" class="eff" aria-label="Reviewer strength">${opts(c.eff,r.effort||'')}</select></div>`:`<div class="cell"><span class="lab">Strength</span><span class="sm" style="padding-top:9px">${k==='gemini'?'Set by Gemini':'—'}</span></div>`;
  return `<div class="row"><span class="n">${String(i+1).padStart(2,'0')}</span>${company}${model}${eff}<button class="x" data-i="${i}" aria-label="Remove reviewer" ${C.reviewers.length<2?'disabled':''}>−</button></div>`}).join('');
 $('rule').innerHTML=RULES.map(([v,l])=>`<button class="opt" data-v="${v}" aria-pressed="${C.rule===v}">${l}</button>`).join('');
 const n=C.reviewers.length;$('cost').textContent=n+' reviewer'+(n>1?'s':'')+' · about '+n+'× the review cost';
 const R=el=>C.reviewers[+el.dataset.i];
 document.querySelectorAll('.co').forEach(s=>s.onchange=e=>{const v=e.target.value;C.reviewers[+s.dataset.i]=v==='claude'?{kind:'claude',model:'auto'}:{kind:'cli',tool:v,model:''};draw()});
 document.querySelectorAll('.mdl').forEach(s=>s.onchange=e=>{const r=R(s);if(e.target.value===OTHER){r.model='';r._other=1}else{r.model=e.target.value;delete r._other}draw();if(e.target.value===OTHER){const m=document.querySelector(`.mid[data-i="${s.dataset.i}"]`);m&&m.focus()}});
 document.querySelectorAll('.mid').forEach(s=>s.oninput=e=>{R(s).model=e.target.value.trim()});
 document.querySelectorAll('.eff').forEach(s=>s.onchange=e=>{const r=R(s);if(e.target.value)r.effort=e.target.value;else delete r.effort});
 document.querySelectorAll('.cmd').forEach(s=>s.oninput=e=>R(s).cmd=e.target.value.trim());
 document.querySelectorAll('.x').forEach(b=>b.onclick=()=>{C.reviewers.splice(+b.dataset.i,1);draw()});
 document.querySelectorAll('#rule .opt').forEach(b=>b.onclick=()=>{C.rule=b.dataset.v;draw()});
}
$('add').onclick=()=>{C.reviewers.push({kind:'claude',model:'sonnet'});draw()};
const CL=C._cloud||{};$('cl_on').checked=!!CL.on;$('cl_url').value=CL.url||'';$('cl_key').value=CL.key||'';if(CL.url)$('cl_adv').open=true;
const cloud=()=>({on:$('cl_on').checked,url:$('cl_url').value.trim(),key:$('cl_key').value.trim()});
$('cl_test').onclick=async()=>{$('cl_st').textContent='Testing…';try{const r=await fetch('/cloud-test',{method:'POST',body:JSON.stringify(cloud())});$('cl_st').textContent=await r.text()}catch(e){$('cl_st').textContent='Could not test.'}};
$('save').onclick=async()=>{const out={reviewers:C.reviewers.map(r=>{const o={...r};delete o._other;return o}),rule:C.rule,cloud:cloud()};const r=await fetch('/save',{method:'POST',body:JSON.stringify(out)});$('st').textContent=r.ok?'Saved. You can close this tab.':'Could not save.'};
draw();
</script></body></html>"""

def clean_cloud(c):
    c = {k: str(c.get(k, "")).strip()[:300] for k in ("url", "key")} | {"on": bool(c.get("on"))}
    if c["url"] and not c["url"].startswith("https://"):
        c["url"] = ""
    return c


def cloud_check(c):
    if not (c["url"] and c["key"]):
        if c["url"] or c["key"]:
            return "For your own Supabase project, fill in both the URL and the publishable key, or leave both empty."
        c = dict(c, url=cloud.DEFAULT_URL, key=cloud.DEFAULT_KEY)
        if not c["key"]:
            return "Alibi's cloud isn't set up in this version yet."
    if "secret" in c["key"] or "service_role" in c["key"]:
        return "That looks like a secret key. Use the publishable key instead."
    code, out = cloud.call(c, "alibi_list_runs", {"project_key": cloud.new_project_key(), "max_rows": 1}, timeout=10)
    if code == 200:
        return "Connected. Press Save to turn it on."
    if code == 404 or "alibi_list_runs" in str(out):
        return "Connected, but Alibi's tables are missing. Run schema.sql in the Supabase SQL Editor."
    if code in (401, 403):
        return f"Supabase refused the key ({code}). Check the publishable key."
    return f"Could not connect ({code or 'no connection'}): {str(out)[:200]}"


def serve(project):
    g, p = paths(project)
    target = p or g
    cur = load(project)
    cur.pop("_from", None)
    cur["_scope"] = "project" if project else "global"
    cur["_path"] = target.replace(os.path.expanduser("~"), "~")
    cur["_cloud"] = {k: v for k, v in cloud.stored().items() if k in ("on", "url", "key")}  # project keys stay off the page
    page = PAGE.replace("__CONFIG__", json.dumps(cur).replace("</", "<\\/")).replace("__PRESETS__", json.dumps(PRESETS))
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            b = page.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        def do_POST(self):
            if self.path == "/cloud-test" and self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost"):
                try:
                    c = clean_cloud(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))))
                    c["on"] = True
                    msg = cloud_check(c)
                except Exception as e:
                    msg = f"Could not test: {e}"
                b = msg.encode("utf-8"); self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers(); self.wfile.write(b); return
            if self.path != "/save" or self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                self.send_response(403); self.end_headers(); return
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                revs = []
                for r in d.get("reviewers", [])[:8]:
                    if not isinstance(r, dict) or r.get("kind") not in ("claude", "cli"):
                        continue
                    r = {k: str(v).strip() for k, v in r.items() if k in ("kind", "tool", "model", "cmd", "effort") and v not in (None, "")}
                    if r.get("effort") not in EFFORTS:
                        r.pop("effort", None)
                    revs.append(r)
                rule = d.get("rule") if d.get("rule") in ("any-red", "majority", "all") else "any-red"
                os.makedirs(os.path.dirname(target), exist_ok=True)
                json.dump({"reviewers": revs or DEFAULT["reviewers"], "rule": rule}, open(target, "w"), indent=2)
                if isinstance(d.get("cloud"), dict):
                    # Always saved for the whole computer, never in a project folder, since it holds the project keys.
                    # Keep the per-project keys already saved; the page only sets on, url and key.
                    c = {**cloud.stored(), **clean_cloud(d["cloud"])}
                    for k in ("url", "key"):
                        if not c.get(k):
                            c.pop(k, None)  # empty means Alibi's cloud
                    cloud.save_settings(c)
                self.send_response(200); self.end_headers(); self.wfile.write(b"ok"); done.set()
            except Exception:
                self.send_response(400); self.end_headers()

    srv = HTTPServer(("127.0.0.1", 0), H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Alibi settings: {url}  (waiting for Save; Ctrl+C to cancel)", flush=True)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from openurl import open_url
    if not open_url(url):
        print('Could not open a browser. Open this link yourself: ' + url, flush=True)
    done.wait(timeout=900)
    srv.shutdown()
    print("Saved to " + target if done.is_set() else "No changes saved.")

if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "show":
        d = load(a[1] if len(a) > 1 else os.getcwd()); print(json.dumps(d, indent=2))
    else:
        proj = None
        if "--project" in a:
            i = a.index("--project"); proj = os.path.abspath(a[i + 1] if len(a) > i + 1 else ".")
        serve(proj)
