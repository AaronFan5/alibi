#!/usr/bin/env python3
"""Let the working agent build the run map as it goes.

  mapnote.py decide "what I chose and why" --for g1,g2
  mapnote.py check  "what I ran and what it showed" --verifies d1 --result pass|fail
  mapnote.py show                  # self-check: every goal, its decisions and checks
  mapnote.py undo-to d3            # print the snapshot to restore for a redo (used by /alibi:redo)

Writes .alibi/map.jsonl and refreshes .alibi/review.html so the user can watch it grow.
Never edits project files."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import json, os, re, subprocess, sys, time

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
D = os.path.join(ROOT, ".alibi")
MAP = os.path.join(D, "map.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))


def read_jsonl(path):
    try:
        with open(path) as f:
            return [json.loads(l) for l in f if l.strip()]
    except Exception:
        return []


def step_now():
    log = os.environ.get("ALIBI_RUNLOG")  # test harness: steps logged elsewhere
    if log:
        try:
            return sum(1 for l in open(log) if l.startswith("### STEP")) + 1
        except Exception:
            return 1
    return len(read_jsonl(os.path.join(D, "run.jsonl"))) + 1


def snapshot():
    """A commit holding the working tree right now, without touching it."""
    def git(*a):
        r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.stdout.strip() if r.returncode == 0 else ""
    sha = git("stash", "create") or git("rev-parse", "HEAD")
    untracked = [u for u in git("ls-files", "--others", "--exclude-standard").splitlines() if not u.startswith(".alibi")]
    return sha, untracked


def opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


def goals():
    """The "done means" checklist from brief.json (older briefs: one goal per answer, ids a1, a2...)."""
    try:
        b = json.load(open(os.path.join(D, "brief.json")))
    except Exception:
        return []
    if b.get("goals"):
        return [(g.get("id") or f"g{k}", g.get("text", "")) for k, g in enumerate(b["goals"], 1)]
    return [(f"a{k}", qa.get("a", "")) for k, qa in enumerate(b.get("qa", []), 1)]


def rerender():
    try:
        subprocess.run([sys.executable, os.path.join(HERE, "render.py"), D], capture_output=True, timeout=30)
    except Exception:
        pass


def ids(a, flag):
    """The box ids after a flag: "g1,g2", "g1, g2" and "g1 g2" all mean the same two ids."""
    if flag not in a:
        return []
    out = []
    for x in a[a.index(flag) + 1:]:
        if x.startswith("--"):
            break
        out += [y for y in re.split(r"[,\s]+", x) if y]
    return out


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    os.makedirs(D, exist_ok=True)
    items = read_jsonl(MAP)
    cmd = a[0]
    if cmd in ("decide", "check"):
        if len(a) < 2:
            sys.exit("need a description")
        kind = "decision" if cmd == "decide" else "check"
        pre = "d" if kind == "decision" else "c"
        n = sum(1 for i in items if i["kind"] == kind) + 1
        it = {"id": f"{pre}{n}", "kind": kind, "text": a[1], "step": step_now(),
              "t": time.strftime("%H:%M:%S")}
        if kind == "decision":
            it["links_to"] = ids(a, "--for")
            it["snap"], it["untracked"] = snapshot()
        else:
            it["links_to"] = ids(a, "--verifies")
            it["result"] = (opt(a, "--result", "pass") or "pass").lower()
        with open(MAP, "a") as f:
            f.write(json.dumps(it) + "\n")
        rerender()
        print(f"noted {it['id']}")
    elif cmd == "show":
        dec = [i for i in items if i["kind"] == "decision"]
        chk = [i for i in items if i["kind"] == "check"]
        gaps = 0
        for aid, gtext in goals():
            ds = [d for d in dec if aid in d.get("links_to", [])]
            cs = [c for c in chk if any(d["id"] in c.get("links_to", []) for d in ds)]
            ok = [c for c in cs if c.get("result") == "pass"]
            bad = [c for c in cs if c.get("result") != "pass"]
            state = "FAILING" if bad else ("CHECKED" if ok else "NOT CHECKED")
            if state != "CHECKED":
                gaps += 1
            print(f"{aid} [{state}] {gtext[:120]}")
            for d in ds:
                print(f"   {d['id']} {d['text'][:100]}")
            for c in cs:
                print(f"   {c['id']} ({c.get('result')}) {c['text'][:100]}")
        loose = [d["id"] for d in dec if not d.get("links_to")]
        if loose:
            print("decisions not tied to any goal:", ", ".join(loose))
        print("OK: every goal has a passing check." if gaps == 0 else
              f"{gaps} goal(s) not shown to work yet. Check them (and note it with mapnote.py check) before finishing, or say plainly why you can't.")
    elif cmd == "undo-to":
        tgt = next((i for i in items if i["id"] == (a[1] if len(a) > 1 else "")), None)
        if not tgt or tgt["kind"] != "decision":
            sys.exit("unknown decision id")
        print(json.dumps({"snap": tgt.get("snap"), "untracked_then": tgt.get("untracked", []), "step": tgt["step"]}))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
