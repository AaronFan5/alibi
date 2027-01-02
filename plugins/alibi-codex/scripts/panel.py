#!/usr/bin/env python3
"""Alibi reviewer panel.

  panel.py plan [ALIBI_DIR] [--host codex]     list the reviewers to run (one JSON per line)
  panel.py ext ALIBI_DIR NAME TOOL [MODEL] [--cmd CMD] [--effort LEVEL]   run a reviewer through its CLI
  panel.py combine [ALIBI_DIR]                 merge .alibi/reviews/*.json into .alibi/review.json
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, re, shlex, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config_ui import load

HERE = os.path.dirname(os.path.abspath(__file__))

def project_of(d):
    return os.path.dirname(os.path.abspath(d))

def auto_model(d):
    try: patch = open(os.path.join(d, "patch.diff")).read()
    except Exception: patch = ""
    lines = sum(1 for l in patch.splitlines() if l[:1] in "+-" and l[:3] not in ("+++", "---"))
    try: goals = len(json.load(open(os.path.join(d, "brief.json"))).get("goals") or [])
    except Exception: goals = 0
    return "opus" if lines > 150 or goals > 4 else "sonnet"

def host_of(d, host=None):
    """Which agent made the run: "claude" (Claude Code, the default), "codex" or "antigravity"."""
    if host: return host
    try: return open(os.path.join(d, "host")).read().strip() or "claude"
    except Exception: return "claude"

def plan(d, force=None, host=None):
    cfg = load(project_of(d))
    revs = cfg.get("reviewers") or [{"kind": "claude", "model": "auto"}]
    out, seen = [], {}
    for r in revs:
        r = dict(r)
        if r["kind"] == "claude":
            m = r.get("model", "auto")
            if m == "auto": m = force or auto_model(d)
            r["model"] = m
            base = m
            r["agent"] = "alibi:reviewer" if m == "opus" else "alibi:reviewer-lite"
            h = host_of(d, host)
            if h != "claude":
                # No Claude subagents outside Claude Code: use the claude CLI if it is installed, else the
                # host's own tool. The name stays the same so combine() finds the file.
                r.pop("agent", None)
                r["kind"] = "cli"
                if shutil.which("claude"):
                    r["tool"] = "claude"
                elif h == "antigravity":
                    r["tool"] = "gemini"; r["model"] = ""; r["note"] = "claude CLI not found; Antigravity reviews instead"
                else:
                    r["tool"] = "codex"; r["model"] = ""; r["note"] = "claude CLI not found; Codex reviews instead"
        else:
            base = r.get("tool", "custom")
        seen[base] = seen.get(base, 0) + 1
        r["name"] = base if seen[base] == 1 else f"{base}-{seen[base]}"
        out.append(r)
    if cfg.get("_skipped"):
        print(f"Skipped {cfg['_skipped']} reviewer command(s) from this project's .alibi/config.json, because they were not "
              "set on this computer. To use them, open the settings with --project and press Save.", file=sys.stderr)
    return out, cfg.get("rule", "any-red")

def reviewer_instructions():
    t = open(os.path.join(HERE, "..", "agents", "reviewer.md")).read()
    return t.split("---", 2)[2] if t.startswith("---") else t

def cut(s, n):
    return s if len(s) <= n else s[:n] + f"\n...[cut {len(s)-n} chars]"

def scratch_copy(proj):
    """A throwaway copy of the project as it is right now (no .git, no ignored files), for a reviewer
    whose CLI can't be held to read-only. Returns the copy's folder, or '' if it could not be made."""
    import io, tarfile, tempfile
    from run import snapshot
    tmp = tempfile.mkdtemp(prefix="alibi-review-")
    try:
        tree = snapshot(proj)
        if tree:
            env = dict(os.environ)
            extra = os.path.join(proj, ".alibi", "objects")  # where snapshots go when .git can't be written
            if os.path.isdir(extra):
                env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = extra
            tar = subprocess.run(["git", "-C", proj, "archive", "--format=tar", tree], capture_output=True, env=env).stdout
            with tarfile.open(fileobj=io.BytesIO(tar)) as t:
                try:
                    t.extractall(tmp, filter="data")
                except TypeError:  # Python before 3.12 has no filter argument
                    t.extractall(tmp)
        else:
            skip = shutil.ignore_patterns(".git", ".alibi", "node_modules", "__pycache__", ".venv", "venv")
            shutil.copytree(proj, tmp, ignore=skip, dirs_exist_ok=True)
        return tmp
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        return ""


def repoint(text, old, new):
    """Replace every spelling of the folder `old` in `text` with `new`: backslashes, forward slashes and the
    doubled backslashes JSON uses, in any letter case on Windows. The recorded steps name files by full path,
    and a reviewer working on a copy should never be shown where the real project is."""
    for a, b in ((old, new), (old.replace("\\", "/"), new.replace("\\", "/")),
                 (old.replace("\\", "\\\\"), new.replace("\\", "\\\\"))):
        if a:
            text = re.sub(re.escape(a), lambda m: b, text, flags=re.I if os.name == "nt" else 0)
    return text


def ext(d, name, tool, model=None, cmd=None, effort=None):
    d = os.path.abspath(d); proj = project_of(d)
    cwd, copy = proj, ""
    read = lambda f: open(os.path.join(d, f)).read() if os.path.exists(os.path.join(d, f)) else ""
    prompt = ("You are one reviewer on a panel. Follow these instructions, but DO NOT write any files and DO NOT edit the project. "
              "When done, print ONLY the JSON object your instructions describe (no prose, no code fence).\n\n"
              + reviewer_instructions() +
              "\n\n=== brief.json ===\n" + cut(read("brief.json"), 20000) +
              "\n\n=== patch.diff ===\n" + cut(read("patch.diff"), 60000) +
              "\n\n=== status.txt ===\n" + cut(read("status.txt"), 4000) +
              "\n\n=== run.jsonl (steps, numbered from 1) ===\n" + cut(read("run.jsonl"), 40000) +
              f"\n\nThe project code is in {proj}. If you can read files, use it to check claims; if not, judge from the above.")
    if tool == "claude":
        exe = shutil.which("claude")
        if not exe: return fail(d, name, "Claude Code (the claude command) not found.")
        # The prompt goes on stdin: it can be bigger than one command-line argument may be.
        argv = [exe, "-p", "--allowedTools", "Read,Grep,Glob"] + (["--model", model] if model else []) + (["--effort", effort] if effort else [])
        stdin = prompt
    elif tool == "codex":
        from findcli import find_codex
        exe = find_codex()
        if not exe: return fail(d, name, "Codex not found. Install the Codex app or the CLI (npm i -g @openai/codex).")
        # "-" makes Codex read the prompt from stdin. As an argument it would hit Windows' 32K command-line limit.
        argv = ([exe, "exec", "--sandbox", "read-only", "--skip-git-repo-check", "-C", proj] + (["-m", model] if model else [])
                + (["-c", f'model_reasoning_effort="{effort}"'] if effort else []) + ["-"])
        stdin = prompt
    elif tool == "gemini":
        # Google reviewers. Since June 2026 personal Google accounts (free, AI Pro, Ultra) only work in the
        # Antigravity CLI (agy); the old Gemini CLI still works with a paid API key, so it is the fallback.
        exe = shutil.which("agy")
        if exe:
            # agy has no read-only mode that still lets it finish a review without a person approving each step
            # (its "plan" mode stops with no output). So it reviews a throwaway copy of the project instead:
            # whatever it writes lands in the copy, which is deleted afterwards.
            copy = scratch_copy(proj)
            if not copy:
                return fail(d, name, "Could not make a temporary copy of the project for the Google reviewer.")
            cwd = copy
            prompt = repoint(prompt, proj, copy)
            if os.path.realpath(proj) != proj:
                prompt = repoint(prompt, os.path.realpath(proj), copy)
            # agy reads its prompt only from -p, and a long argument hits Windows' 32K command-line limit,
            # so the prompt goes in a file and agy is told to read it.
            pf = os.path.join(copy, ".alibi-review-prompt.md")
            with open(pf, "w", encoding="utf-8") as f:
                f.write(prompt)
            argv = [exe, "-p", f"Read the file {pf} and do exactly what it says. Print only the JSON it asks for.",
                    "--mode", os.environ.get("ALIBI_AGY_MODE", "auto")]
            if model:
                # agy model IDs carry the strength (gemini-helium-high). Join a family name with the strength,
                # using agy's usual "high" when none is set; a full ID typed by hand is passed as is.
                full = model if model.endswith(("-low", "-medium", "-high", "-xhigh")) else f"{model}-{'xhigh' if effort == 'max' else (effort or 'high')}"
                argv += ["--model", full]
            elif effort:
                argv += ["--effort", effort]
            stdin = None
        else:
            exe = shutil.which("gemini")
            if not exe:
                return fail(d, name, "Antigravity CLI (agy) not found. Install it from https://antigravity.google/docs/cli "
                                     "and run agy once to sign in with your Google account.")
            # Gemini appends -p to what it reads on stdin, so the long prompt goes on stdin (see the Codex note above).
            argv = [exe] + (["-m", model] if model else []) + ["-p", "Do the review described above."]
            stdin = prompt
    else:
        if not cmd: return fail(d, name, "No command set for this reviewer. Set one in /alibi:config.")
        argv = shlex.split(cmd); stdin = prompt
        if not shutil.which(argv[0]): return fail(d, name, f"Command not found: {argv[0]}")
    try:
        p = subprocess.run(argv, input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd, timeout=1200)
        out = p.stdout
        err = (p.stderr or "").strip()
    except subprocess.TimeoutExpired:
        return fail(d, name, "Timed out after 20 minutes.")
    except OSError as e:
        return fail(d, name, f"Could not start {argv[0]}: {e}")
    finally:
        if copy:
            shutil.rmtree(copy, ignore_errors=True)
    j = extract_json(out)
    if not j:
        why = (err or out).strip()[-500:]
        if p.returncode != 0:
            return fail(d, name, f"The {label(tool, model, cmd)} reviewer stopped with an error (exit {p.returncode}): {why}"
                                 " Check the model and strength in $alibi-config / /alibi:config.")
        return fail(d, name, "No review JSON in the output. Last output: " + why)
    j["reviewer"] = name; j["model_label"] = label(tool, model, cmd) + (f", {effort} effort" if effort else "")
    save(d, name, j)
    print(f"{name}: {j.get('verdict')}")

NAMES = {"gpt-6.2-sol": "GPT-6.2 Sol", "gpt-6.2-astra": "GPT-6.2 Astra", "gpt-6.1-terra": "GPT-6.1 Terra",
         "gpt-6.1-sol": "GPT-6.1 Sol", "gpt-6-astra": "GPT-6 Astra", "gpt-6-luna": "GPT-6 Luna", "pro": "Pro", "flash": "Flash",
         "gemini-helium": "Gemini Helium", "gemini-4-hydrogen": "Gemini Hydrogen"}

def label(tool, model, cmd):
    if tool == "claude": return "Claude " + (model or "").capitalize()
    return {"codex": "OpenAI Codex", "gemini": "Google"}.get(tool, cmd or "custom") + (f" ({NAMES.get(model, model)})" if model else "")

def extract_json(s):
    s = re.sub(r"```(?:json)?", "", s)
    best = None
    for m in re.finditer(r"\{", s):
        depth = 0
        for i in range(m.start(), len(s)):
            c = s[i]
            if c == "{": depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        o = json.loads(s[m.start():i + 1])
                        if isinstance(o, dict) and "verdict" in o: best = o
                    except Exception: pass
                    break
        if best: return best
    return None

def save(d, name, j):
    os.makedirs(os.path.join(d, "reviews"), exist_ok=True)
    json.dump(j, open(os.path.join(d, "reviews", name + ".json"), "w"), indent=1)

def fail(d, name, why):
    save(d, name, {"verdict": "ERROR", "error": why, "reviewer": name, "flags": [], "nodes": []})
    print(f"{name}: ERROR {why}")

def norm_v(v):
    v = str(v or "").upper()
    return "AT RISK" if "RISK" in v else ("OK" if v.startswith("OK") else "ERROR")

def combine(d, rule=None):
    d = os.path.abspath(d); rd = os.path.join(d, "reviews")
    order, rule0 = plan(d)
    rule = rule or rule0
    revs = []
    for r in order:
        f = os.path.join(rd, r["name"] + ".json")
        if os.path.exists(f):
            j = json.load(open(f)); j["_name"] = r["name"]
            j["_label"] = j.get("model_label") or ("Claude " + r.get("model", "").capitalize() if r.get("tool", "claude") == "claude" else r["name"])
            revs.append(j)
    if not revs:
        print("no reviews found"); return
    ok = [r for r in revs if norm_v(r.get("verdict")) != "ERROR"]
    risk = [r for r in ok if norm_v(r.get("verdict")) == "AT RISK"]
    if not ok: verdict = "NO REVIEW"
    elif rule == "majority": verdict = "AT RISK" if len(risk) * 2 > len(ok) else "OK"
    elif rule == "all": verdict = "AT RISK" if len(risk) == len(ok) else "OK"
    else: verdict = "AT RISK" if risk else "OK"
    # primary: the richest map among working reviewers, Claude first
    base = max(ok or revs, key=lambda r: (len(r.get("nodes") or []), r in ok))
    out = {k: v for k, v in base.items() if not k.startswith("_")}
    flags = []
    for r in ok:
        for f in r.get("flags") or []:
            f = dict(f); f["by"] = [r["_label"]]
            dup = next((g for g in flags if similar(g.get("text", ""), f.get("text", ""))), None)
            if dup:
                dup["by"] = sorted(set(dup["by"] + f["by"]))
                if f.get("severity") == "red": dup["severity"] = "red"
            else:
                flags.append(f)
    flags.sort(key=lambda f: (f.get("severity") != "red", -len(f["by"])))
    out["flags"] = flags
    out["verdict"] = verdict
    if not ok:
        # No reviewer could run, so nothing vouches for this run and nothing speaks against it: say so, with why.
        errs = "; ".join(f"{r['_label']}: {r.get('error') or 'no verdict'}" for r in revs)
        out["top_flag"] = "No reviewer could run, so this change has not been reviewed. " + errs
        out.setdefault("goals", [])
    elif risk and verdict == "AT RISK" and not out.get("top_flag"):
        out["top_flag"] = (risk[0].get("top_flag") or "")
    if ok and verdict == "AT RISK" and norm_v(base.get("verdict")) != "AT RISK":
        out["top_flag"] = risk[0].get("top_flag") or (flags[0]["text"] if flags else "")
    out["panel"] = [{"name": r["_name"], "label": r["_label"], "verdict": norm_v(r.get("verdict")),
                     "top": r.get("error") or r.get("top_flag") or "",
                     "red": sum(1 for f in (r.get("flags") or []) if f.get("severity") == "red")} for r in revs]
    out["rule"] = rule
    out["map_from"] = base["_label"]
    json.dump(out, open(os.path.join(d, "review.json"), "w"), indent=1)
    print(f"combined ({rule}): {verdict}  " + ", ".join(f"{p['label']}={p['verdict']}" for p in out["panel"]))

def words(s):
    return set(w for w in re.findall(r"[a-z0-9_]+", s.lower()) if len(w) > 3)

def similar(a, b):
    A, B = words(a), words(b)
    return bool(A and B) and len(A & B) / min(len(A), len(B)) >= 0.6

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == "plan":
        force = "opus" if "--deep" in a else ("sonnet" if "--lite" in a else None)
        host = None
        if "--host" in a:
            i = a.index("--host"); host = a[i + 1]; a = a[:i] + a[i + 2:]
        a = [x for x in a if not x.startswith("--")]
        revs, rule = plan(a[1] if len(a) > 1 else ".alibi", force, host)
        for r in revs: print(json.dumps(r))
        print(json.dumps({"rule": rule}))
    elif a[0] == "ext":
        cmd = None
        if "--cmd" in a:
            i = a.index("--cmd"); cmd = a[i + 1]; a = a[:i] + a[i + 2:]
        effort = None
        if "--effort" in a:
            i = a.index("--effort"); effort = a[i + 1] or None; a = a[:i] + a[i + 2:]
        ext(a[1], a[2], a[3], a[4] if len(a) > 4 and a[4] else None, cmd, effort)
    elif a[0] == "combine":
        combine(a[1] if len(a) > 1 else ".alibi")
