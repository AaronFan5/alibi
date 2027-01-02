#!/usr/bin/env python3
"""Alibi settings page. Serves a small page on localhost, saves the choices, then exits.

  config_ui.py [--project DIR]     open the page (saves to DIR/.alibi/config.json if --project, else ~/.alibi/config.json)
  config_ui.py show [DIR]          print the settings that apply in DIR
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
import cloud
from localonly import local_host, own_page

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

APPROVED = os.path.join(os.path.expanduser("~"), ".alibi", "approved.json")


def cmd_id(project, cmd):
    import hashlib
    return hashlib.sha256((os.path.realpath(project) + "\0" + cmd).encode("utf-8")).hexdigest()


def approved():
    try:
        a = json.load(open(APPROVED))
        return a if isinstance(a, list) else []
    except Exception:
        return []


def approve(project, cmds):
    """Remember that the person at this computer chose these reviewer commands for this project."""
    a = set(approved()) | {cmd_id(project, c) for c in cmds if c}
    os.makedirs(os.path.dirname(APPROVED), exist_ok=True)
    json.dump(sorted(a), open(APPROVED, "w"))


def load(project=None):
    g, p = paths(project)
    for f in (p, g):
        if f and os.path.exists(f):
            try:
                d = json.load(open(f)); d["_from"] = f
            except Exception:
                continue
            if f == p and isinstance(d.get("reviewers"), list):
                # A project's own settings file can arrive with the project (a clone, a download), so a
                # reviewer command in it is only run if it was set on this computer, through the settings page.
                ok = set(approved())
                keep = [r for r in d["reviewers"] if not (isinstance(r, dict) and r.get("cmd")) or cmd_id(project, str(r["cmd"])) in ok]
                if len(keep) != len(d["reviewers"]):
                    d["_skipped"] = len(d["reviewers"]) - len(keep)
                    d["reviewers"] = keep
            return d
    d = dict(DEFAULT); d["_from"] = "default"; return d

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Alibi settings</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Geist:wght@300..800&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:#0a0a0b;--paper:#111113;--ink:#ededef;--mute:#8a8a90;--hair:#222226;--rule:#2c2c31;--g:#3fb950;--r:#f85149}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 Geist,system-ui,sans-serif;-webkit-font-smoothing:antialiased}
.bar{position:sticky;top:0;background:rgba(10,10,11,.72);backdrop-filter:blur(14px);border-bottom:1px solid var(--hair)}
.barin{display:flex;align-items:center;gap:14px;height:58px;max-width:860px;margin:0 auto;padding:0 28px}
.brand{display:flex;align-items:center;gap:10px;font-weight:600;font-size:17px;letter-spacing:-.02em}
.logo{width:26px;height:26px}.logo .r1,.logo .r2,.logo .r3{transform-origin:16px 16px}.logo .r1{animation:spin 14s linear infinite}.logo .r2{animation:spin 9s linear infinite reverse}.logo .r3{animation:spin 6s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}@media (prefers-reduced-motion:reduce){.logo *{animation:none!important}}
.crumb{color:var(--mute);font:13px "Geist Mono",monospace;padding-left:14px;border-left:1px solid var(--hair)}
.wrap{max-width:860px;margin:0 auto;padding:48px 28px 80px}
h1{font-size:56px;font-weight:700;letter-spacing:-.045em;margin:0 0 8px;line-height:1}
.sub{color:var(--mute);margin:0 0 36px}
h2{font-size:20px;font-weight:700;letter-spacing:-.02em;margin:40px 0 6px}
.hint{color:var(--mute);font-size:14px;margin:0 0 14px}
.card{border:1px solid var(--hair);background:var(--paper);border-radius:14px}
.row{display:grid;grid-template-columns:28px minmax(0,1fr) minmax(0,1.3fr) minmax(0,.9fr) 36px;gap:12px;align-items:start;padding:14px 16px;border-top:1px solid var(--hair)}
.row>.n,.row>.x{margin-top:8px}
.cell{display:flex;flex-direction:column;gap:6px;min-width:0}
.lab{font:500 11px "Geist Mono",monospace;color:var(--mute);text-transform:uppercase;letter-spacing:.04em}
.sm{font-size:12.5px;color:var(--mute)}
@media (max-width:640px){.row{grid-template-columns:22px 1fr 32px}.row>.cell{grid-column:2}.row>.x{grid-column:3;grid-row:1}}
.row:first-child{border-top:0}
.n{font:500 12px "Geist Mono",monospace;color:var(--mute)}
select,input{width:100%;background:#0d0d0f;color:var(--ink);border:1px solid var(--rule);border-radius:8px;padding:9px 10px;font:14px Geist,sans-serif}
select:focus,input:focus{outline:2px solid #ededef55;outline-offset:1px}
.x{width:32px;height:32px;border-radius:8px;border:1px solid var(--rule);background:none;color:var(--mute);font-size:18px;cursor:pointer}
.x:hover{color:var(--r);border-color:var(--r)}
.add{margin-top:12px;border:1px dashed var(--rule);background:none;color:var(--ink);border-radius:10px;padding:10px 14px;font:500 14px Geist,sans-serif;cursor:pointer;width:100%}
.add:hover{border-color:var(--ink)}
.opts{display:flex;gap:8px;flex-wrap:wrap}
.opt{border:1px solid var(--rule);border-radius:999px;padding:7px 14px;cursor:pointer;color:var(--mute);font-size:14px;background:none}
.opt[aria-pressed=true]{background:var(--ink);color:#0a0a0b;border-color:var(--ink)}
.note{font-size:13.5px;color:var(--mute);margin-top:8px}
.note code,.hint code{font:12.5px "Geist Mono",monospace;background:#ffffff12;border:1px solid #ffffff14;border-radius:5px;padding:1px 5px;color:var(--ink)}
.foot{display:flex;gap:12px;align-items:center;margin-top:40px}
.save{background:var(--ink);color:#0a0a0b;border:0;border-radius:10px;padding:12px 22px;font:600 15px Geist,sans-serif;cursor:pointer}
.status{color:var(--g);font-size:14px}
.cl{padding:16px;display:flex;flex-direction:column;gap:14px}
.chk{display:flex;gap:10px;align-items:center;font-size:15px;cursor:pointer}.chk input{width:auto}
.pair{display:flex;gap:10px;align-items:center}.pair input{flex:1}
.hint a,.note a{color:var(--ink)}
.cost{font:500 13px "Geist Mono",monospace;color:var(--mute);margin-left:auto}
</style></head><body>
<header class="bar"><div class="barin"><div class="brand"><svg class="logo" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="1.6"><circle class="r1" cx="16" cy="16" r="13" stroke-dasharray="58 24"/><circle class="r2" cx="16" cy="16" r="9" stroke-dasharray="36 21"/><circle class="r3" cx="16" cy="16" r="5" stroke-dasharray="20 11"/></g><circle cx="16" cy="16" r="1.7" fill="currentColor"/></svg>Alibi</div><span class="crumb">settings</span></div></header>
<div class="wrap">
<h1>Settings</h1><p class="sub" id="scope"></p>

<h2>Agent Model</h2>
<p class="hint">The model doing the work is chosen in Claude Code or Codex with <code>/model</code>. Alibi can't change it, but it reviews any model's work.</p>

<h2>Reviewers</h2>
<p class="hint">Each reviewer checks the run on its own. Reviewers from different companies make different mistakes, so a mixed panel catches more.</p>
<div class="card" id="rows"></div>
<button class="add" id="add">+ Add reviewer</button>
<p class="note">Pick the company, then one of its models. <b>Default</b> lets that tool choose, which always works with your plan. <b>Strength</b> is how hard the reviewer thinks: higher catches more but takes longer and uses more of your plan.</p>
<p class="note">OpenAI and Google reviewers run through their own command-line tool on your computer, using your account with them. Install it first: Codex <code>npm i -g @openai/codex</code>, Google <a href="https://antigravity.google/docs/cli" target="_blank">Antigravity CLI</a> (<code>agy</code>, sign in once by running <code>agy</code>). Alibi never handles API keys. Inside Codex, Claude reviewers run through the <code>claude</code> command.</p>

<h2>Combined Verdict</h2>
<p class="hint">How the reviewers' verdicts become one.</p>
<div class="opts" id="rule"></div>

<h2>Project Runs</h2>
<p class="hint">On by default. Once you sign in with GitHub, every review is also saved to Alibi's cloud, and each of your projects gets its own private Project Runs page listing every run (<code>/alibi:runs cloud</code>). Runs always stay on this computer too.</p>
<div class="card cl">
<label class="chk"><input type="checkbox" id="cl_on"> Save every review to the cloud</label>
<details id="cl_adv"><summary class="sm" style="cursor:pointer">Use your own Supabase project instead (advanced)</summary>
<p class="sm">Leave these empty to use Alibi's cloud. To keep runs in your own free <a href="https://supabase.com" target="_blank">Supabase</a> project, run <code>cloud/schema.sql</code> from the Alibi repo in its SQL Editor, then paste its URL and publishable key here. Never paste the secret (service_role) key.</p>
<div class="cell"><span class="lab">Project URL</span><input id="cl_url" placeholder="https://xxxx.supabase.co" autocomplete="off"></div>
<div class="cell" style="margin-top:10px"><span class="lab">Publishable key</span><input id="cl_key" placeholder="sb_publishable_… (Project Settings → API Keys)" autocomplete="off"></div>
</details>
<span class="sm">Each project gets its own private key automatically, so its runs stay separate. To share one project's runs later, run <code>/alibi:runs share</code> in it. </span>
<div class="pair"><button class="opt" id="cl_login" type="button">Sign in with GitHub</button><span class="sm" id="cl_who"></span></div>
<div class="pair"><button class="opt" id="cl_test" type="button">Test connection</button><span class="sm" id="cl_st"></span></div>
<p class="sm">What is sent: the task, your answers to Alibi's questions, the review (verdict, goals, flags), the review page and the project's folder name, never its full path. The review page includes the agent's code changes and the commands it ran, but not what those commands printed. Your other code files are not sent.</p>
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
const CL=C._cloud||{};$('cl_on').checked=CL.on!==false;$('cl_url').value=CL.url||'';$('cl_key').value=CL.key||'';if(CL.url)$('cl_adv').open=true;
const who=w=>{$('cl_who').textContent=w?'Signed in as '+w+'.':'Not signed in. You need to sign in before anything is saved to the cloud.';$('cl_login').textContent=w?'Switch account':'Sign in with GitHub'};who(C._who);
$('cl_login').onclick=async()=>{$('cl_who').textContent='Finish signing in in the tab that just opened…';try{const r=await fetch('/cloud-login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cloud())});const t=await r.text();if(r.ok)who(t);else $('cl_who').textContent=t}catch(e){$('cl_who').textContent='Could not sign in.'}};
const cloud=()=>({on:$('cl_on').checked,url:$('cl_url').value.trim(),key:$('cl_key').value.trim()});
$('cl_test').onclick=async()=>{$('cl_st').textContent='Testing…';try{const r=await fetch('/cloud-test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cloud())});$('cl_st').textContent=await r.text()}catch(e){$('cl_st').textContent='Could not test.'}};
$('save').onclick=async()=>{const out={reviewers:C.reviewers.map(r=>{const o={...r};delete o._other;return o}),rule:C.rule,cloud:cloud()};const r=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(out)});$('st').textContent=r.ok?'Saved. You can close this tab.':'Could not save.'};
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
    if out == cloud.NOT_SIGNED_IN:
        return "Sign in with GitHub first (the button above), then test again."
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
    import auth
    cur["_who"] = auth.who()
    cur["_cloud"] = {k: v for k, v in cloud.stored().items() if k in ("on", "url", "key")}  # project keys stay off the page
    page = PAGE.replace("__CONFIG__", json.dumps(cur).replace("</", "<\\/")).replace("__PRESETS__", json.dumps(PRESETS))
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            if not local_host(self.headers):
                self.send_response(403); self.end_headers(); return
            b = page.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        def do_POST(self):
            if not own_page(self.headers):
                self.send_response(403); self.end_headers(); return
            if self.path == "/cloud-test":
                try:
                    c = clean_cloud(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))))
                    c["on"] = True
                    msg = cloud_check(c)
                except Exception as e:
                    msg = f"Could not test: {e}"
                b = msg.encode("utf-8"); self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers(); self.wfile.write(b); return
            if self.path == "/cloud-login":
                try:
                    import auth
                    c = clean_cloud(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))))
                    if not (c["url"] and c["key"]):
                        c.update(url=cloud.DEFAULT_URL, key=cloud.DEFAULT_KEY)
                    from openurl import open_url
                    s = auth.login(c, open_url)
                    code, msg = 200, s["login"] or "your GitHub account"
                except BaseException as e:  # login exits with a message on failure
                    code, msg = 400, str(e) or "Could not sign in."
                b = msg.encode("utf-8"); self.send_response(code)
                self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers(); self.wfile.write(b); return
            if self.path != "/save":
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
                if project:
                    approve(project, [r.get("cmd") for r in revs])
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
