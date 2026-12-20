#!/usr/bin/env python3
"""Alibi settings page. Serves a small page on localhost, saves the choices, then exits.

  config_ui.py [--project DIR]     open the page (saves to DIR/.alibi/config.json if --project, else ~/.alibi/config.json)
  config_ui.py show [DIR]          print the settings that apply in DIR
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

DEFAULT = {"reviewers": [{"kind": "claude", "model": "auto"}], "rule": "any-red"}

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
.row{display:grid;grid-template-columns:28px 1fr 1fr 36px;gap:12px;align-items:center;padding:14px 16px;border-top:1px solid var(--hair)}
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
.cost{font:500 13px "Geist Mono",monospace;color:var(--mute);margin-left:auto}
</style></head><body>
<header class="bar"><div class="barin"><div class="brand"><svg class="logo" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="1.6"><circle class="r1" cx="16" cy="16" r="13" stroke-dasharray="58 24"/><circle class="r2" cx="16" cy="16" r="9" stroke-dasharray="36 21"/><circle class="r3" cx="16" cy="16" r="5" stroke-dasharray="20 11"/></g><circle cx="16" cy="16" r="1.7" fill="currentColor"/></svg>Alibi</div><span class="crumb">settings</span></div></header>
<div class="wrap">
<h1>Settings</h1><p class="sub" id="scope"></p>

<h2>Agent Model</h2>
<p class="hint">The model doing the work is chosen in Claude Code with <code>/model</code>. Alibi can't change it, but it reviews any model's work.</p>

<h2>Reviewers</h2>
<p class="hint">Each reviewer checks the run on its own. Reviewers from different companies make different mistakes, so a mixed panel catches more.</p>
<div class="card" id="rows"></div>
<button class="add" id="add">+ Add reviewer</button>
<p class="note">Non-Claude reviewers run through their own command-line tool on your computer, using your account with them. Install it first: Codex <code>npm i -g @openai/codex</code>, Gemini <code>npm i -g @google/gemini-cli</code>. Alibi never handles API keys.</p>

<h2>Combined Verdict</h2>
<p class="hint">How the reviewers' verdicts become one.</p>
<div class="opts" id="rule"></div>

<div class="foot"><button class="save" id="save">Save</button><span class="status" id="st"></span><span class="cost" id="cost"></span></div>
</div>
<script>
const CAT=[
 {v:'claude:auto',l:'Claude Auto (Sonnet or Opus by run size)'},
 {v:'claude:opus',l:'Claude Opus'},{v:'claude:sonnet',l:'Claude Sonnet'},{v:'claude:haiku',l:'Claude Haiku'},
 {v:'cli:codex',l:'OpenAI (Codex CLI)'},{v:'cli:gemini',l:'Google (Gemini CLI)'},{v:'cli:custom',l:'Other (custom command)'}];
const RULES=[['any-red','Any reviewer says At Risk'],['majority','Majority vote'],['all','All must say At Risk']];
let C=__CONFIG__;
const $=id=>document.getElementById(id);
$('scope').textContent=C._scope==='project'?'Saved for this project only ('+C._path+').':'Saved for all your projects ('+C._path+').';
function key(r){return r.kind+':'+(r.kind==='claude'?r.model:r.tool)}
function draw(){
 $('rows').innerHTML=C.reviewers.map((r,i)=>{
  const k=key(r);const sel=`<select data-i="${i}" class="pick">${CAT.map(c=>`<option value="${c.v}" ${c.v===k?'selected':''}>${c.l}</option>`).join('')}</select>`;
  let extra='';
  if(r.kind==='cli'&&r.tool!=='custom')extra=`<input data-i="${i}" class="mdl" placeholder="model (optional, tool default)" value="${r.model||''}">`;
  else if(r.kind==='cli')extra=`<input data-i="${i}" class="cmd" placeholder="command, prompt on stdin, e.g. ollama run llama3" value="${r.cmd||''}">`;
  else extra='<span class="note" style="margin:0">runs inside Claude Code</span>';
  return `<div class="row"><span class="n">${String(i+1).padStart(2,'0')}</span>${sel}${extra}<button class="x" data-i="${i}" aria-label="Remove reviewer" ${C.reviewers.length<2?'disabled':''}>−</button></div>`}).join('');
 $('rule').innerHTML=RULES.map(([v,l])=>`<button class="opt" data-v="${v}" aria-pressed="${C.rule===v}">${l}</button>`).join('');
 const n=C.reviewers.length;$('cost').textContent=n+' reviewer'+(n>1?'s':'')+' · about '+n+'× the review cost';
 document.querySelectorAll('.pick').forEach(s=>s.onchange=e=>{const [kind,x]=e.target.value.split(':');C.reviewers[+s.dataset.i]=kind==='claude'?{kind,model:x}:{kind,tool:x};draw()});
 document.querySelectorAll('.mdl').forEach(s=>s.oninput=e=>C.reviewers[+s.dataset.i].model=e.target.value.trim());
 document.querySelectorAll('.cmd').forEach(s=>s.oninput=e=>C.reviewers[+s.dataset.i].cmd=e.target.value.trim());
 document.querySelectorAll('.x').forEach(b=>b.onclick=()=>{C.reviewers.splice(+b.dataset.i,1);draw()});
 document.querySelectorAll('.opt').forEach(b=>b.onclick=()=>{C.rule=b.dataset.v;draw()});
}
$('add').onclick=()=>{C.reviewers.push({kind:'claude',model:'sonnet'});draw()};
$('save').onclick=async()=>{const out={reviewers:C.reviewers,rule:C.rule};const r=await fetch('/save',{method:'POST',body:JSON.stringify(out)});$('st').textContent=r.ok?'Saved. You can close this tab.':'Could not save.'};
draw();
</script></body></html>"""

def serve(project):
    g, p = paths(project)
    target = p or g
    cur = load(project)
    cur.pop("_from", None)
    cur["_scope"] = "project" if project else "global"
    cur["_path"] = target.replace(os.path.expanduser("~"), "~")
    page = PAGE.replace("__CONFIG__", json.dumps(cur).replace("</", "<\\/"))
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            b = page.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        def do_POST(self):
            if self.path != "/save" or self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                self.send_response(403); self.end_headers(); return
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                revs = [r for r in d.get("reviewers", []) if isinstance(r, dict) and r.get("kind") in ("claude", "cli")][:8]
                rule = d.get("rule") if d.get("rule") in ("any-red", "majority", "all") else "any-red"
                os.makedirs(os.path.dirname(target), exist_ok=True)
                json.dump({"reviewers": revs or DEFAULT["reviewers"], "rule": rule}, open(target, "w"), indent=2)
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
