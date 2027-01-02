#!/usr/bin/env python3
"""Copy the shared scripts from the Claude Code plugin into the Codex plugin.

  python3 tools/sync_codex.py           copy plugins/alibi/{scripts,agents/reviewer.md} and README.md -> plugins/alibi-codex,
                                        regenerate the Codex skills from the Claude skills, and copy the version
  python3 tools/sync_codex.py --check   exit 1 if the copies differ (used by the tests)

The two plugins are installed separately, so each needs its own copy. Edit the files under
plugins/alibi/ and run this; never edit plugins/alibi-codex/scripts by hand.
"""
import filecmp, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from codex_skills import build

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "plugins", "alibi")
DST = os.path.join(ROOT, "plugins", "alibi-codex")
PAIRS = [(os.path.join("scripts", f), os.path.join("scripts", f))
         for f in sorted(os.listdir(os.path.join(SRC, "scripts"))) if f.endswith((".py", ".html"))]
PAIRS.append((os.path.join("agents", "reviewer.md"), os.path.join("agents", "reviewer.md")))
PAIRS.append((os.path.join("..", "..", "README.md"), "README.md"))  # the repo README, shown on the Codex plugin page


def sync_version(check):
    """The Codex plugin carries the same version as the Claude plugin."""
    import json, re
    src = json.load(open(os.path.join(SRC, ".claude-plugin", "plugin.json")))["version"]
    f = os.path.join(DST, ".codex-plugin", "plugin.json")
    text = open(f).read()
    cur = json.loads(text)["version"]
    if cur == src:
        return True
    if check:
        print(f"  version differs: Codex plugin {cur}, Claude plugin {src}")
        return False
    open(f, "w").write(re.sub(r'"version":\s*"[^"]*"', f'"version": "{src}"', text, count=1))
    print("set Codex plugin version to", src)
    return True


AGY = os.path.join(ROOT, "plugins", "alibi-antigravity")


def sync_antigravity(check):
    """plugins/alibi-antigravity: the same scripts and reviewer, Antigravity's skills, manifest and hook file."""
    import json
    from agy_skills import build as agy_build
    version = json.load(open(os.path.join(SRC, ".claude-plugin", "plugin.json")))["version"]
    want = {}
    for f in sorted(os.listdir(os.path.join(SRC, "scripts"))):
        if f.endswith((".py", ".html")):
            want[os.path.join("scripts", f)] = open(os.path.join(SRC, "scripts", f), "rb").read()
    # Antigravity wants the tools as a YAML list with its own tool names, and has no "opus" model.
    rev = open(os.path.join(SRC, "agents", "reviewer.md"), encoding="utf-8").read()
    a, b = "model: opus\ntools: Read, Grep, Glob, Bash, Write\n", "tools:\n  - read_file\n  - run_command\n  - write_file\n"
    if a not in rev:
        raise SystemExit("agents/reviewer.md: frontmatter changed, update sync_antigravity")
    want[os.path.join("agents", "reviewer.md")] = rev.replace(a, b, 1).encode("utf-8")
    want["README.md"] = open(os.path.join(ROOT, "README.md"), "rb").read()
    want["LICENSE"] = open(os.path.join(ROOT, "LICENSE"), "rb").read()
    want[os.path.join("assets", "icon.png")] = open(os.path.join(SRC, ".claude-plugin", "icon.png"), "rb").read()
    for n, text in agy_build().items():
        want[os.path.join("skills", n, "SKILL.md")] = text.encode("utf-8")
    manifest = {
        "$schema": "https://antigravity.google/schemas/v1/plugin.json",
        "name": "alibi", "displayName": "Alibi", "version": version,
        "description": "Writes a done-means checklist and asks only what is unclear before an agent run, records every step, "
                       "then builds a review page: a map of the run checked against every goal, with red flags and code locations. "
                       "Reviews can come from Claude, OpenAI Codex and Google Antigravity (Gemini models), alone or as a panel.",
        "logo": "./assets/icon.png",
        "suggestedPrompts": ["/alibi-start ", "/alibi-review", "/alibi-runs"],
        "author": {"name": "AaronFan5"}, "homepage": "https://github.com/AaronFan5/alibi",
        "repository": "https://github.com/AaronFan5/alibi", "license": "LicenseRef-Proprietary",
        "keywords": ["review", "verification", "agents"],
    }
    want["plugin.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    # Antigravity runs a plugin's hooks from the plugin folder (through cmd.exe on Windows), so the path is
    # relative, and "python3 || python" covers Windows, where python3 is usually only a Store shortcut.
    hooks = {"alibi": {"PostToolUse": [{"matcher": ".*", "hooks": [
        {"type": "command", "command": "python3 ./scripts/log_step.py || python ./scripts/log_step.py", "timeout": 10}]}]}}
    want["hooks.json"] = (json.dumps(hooks, indent=2) + "\n").encode("utf-8")
    bad = []
    for rel, data in want.items():
        f = os.path.join(AGY, rel)
        if os.path.exists(f) and open(f, "rb").read() == data:
            continue
        if check:
            bad.append(rel)
        else:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, "wb").write(data)
            print("antigravity: wrote", rel)
    if check and bad:
        print("Antigravity plugin is out of sync. Run: python3 tools/sync_codex.py")
        for f in bad: print("  differs or missing:", f)
        return False
    return True


def main():
    check = "--check" in sys.argv
    bad = []
    for s, d in PAIRS:
        a, b = os.path.join(SRC, s), os.path.join(DST, d)
        if os.path.exists(b) and filecmp.cmp(a, b, shallow=False):
            continue
        if check:
            bad.append(d)
        else:
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copy2(a, b)
            print("copied", d)
    # The Claude plugin's README is the repo README too, so the two can't drift apart.
    a, b = os.path.join(ROOT, "README.md"), os.path.join(SRC, "README.md")
    if not (os.path.exists(b) and filecmp.cmp(a, b, shallow=False)):
        if check:
            bad.append(os.path.join("..", "alibi", "README.md"))
        else:
            shutil.copy2(a, b)
            print("copied alibi/README.md")
    for n, text in build().items():
        f = os.path.join(DST, "skills", n, "SKILL.md")
        cur = open(f).read() if os.path.exists(f) else None
        if cur == text:
            continue
        if check:
            bad.append(os.path.join("skills", n, "SKILL.md"))
        else:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, "w").write(text)
            print("wrote", os.path.join("skills", n, "SKILL.md"))
    extra = [f for f in os.listdir(os.path.join(DST, "scripts"))
             if f.endswith((".py", ".html")) and not os.path.exists(os.path.join(SRC, "scripts", f))] if os.path.isdir(os.path.join(DST, "scripts")) else []
    version_ok = sync_version(check)
    if check and (bad or extra or not version_ok):
        print("Codex plugin is out of sync. Run: python3 tools/sync_codex.py")
        for f in bad: print("  differs or missing:", f)
        for f in extra: print("  only in Codex plugin:", f)
        sys.exit(1)
    agy_ok = sync_antigravity(check)
    if check and not agy_ok:
        sys.exit(1)
    if check:
        print("in sync")


if __name__ == "__main__":
    main()
