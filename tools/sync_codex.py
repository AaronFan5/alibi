#!/usr/bin/env python3
"""Copy the shared scripts from the Claude Code plugin into the Codex plugin.

  python3 tools/sync_codex.py           copy plugins/alibi/{scripts,agents/reviewer.md} -> plugins/alibi-codex,
                                        and regenerate the Codex skills from the Claude skills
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
         for f in sorted(os.listdir(os.path.join(SRC, "scripts"))) if f.endswith(".py")]
PAIRS.append((os.path.join("agents", "reviewer.md"), os.path.join("agents", "reviewer.md")))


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
             if f.endswith(".py") and not os.path.exists(os.path.join(SRC, "scripts", f))] if os.path.isdir(os.path.join(DST, "scripts")) else []
    if check and (bad or extra):
        print("Codex plugin is out of sync. Run: python3 tools/sync_codex.py")
        for f in bad: print("  differs or missing:", f)
        for f in extra: print("  only in Codex plugin:", f)
        sys.exit(1)
    if check:
        print("in sync")


if __name__ == "__main__":
    main()
