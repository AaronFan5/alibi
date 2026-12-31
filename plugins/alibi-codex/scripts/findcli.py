"""Find the codex command, which isn't always on PATH.

On Windows the Codex app doesn't put codex on PATH. It ships its own codex.exe inside the app's
install folder (which changes with every update), and its sandbox keeps a copy in ~/.codex/.sandbox-bin.
"""
import glob, os, shutil, subprocess, sys


def find_codex():
    exe = shutil.which("codex")
    if exe:
        return exe
    home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
    for name in ("codex.exe", "codex"):
        p = os.path.join(home, ".sandbox-bin", name)
        if os.path.isfile(p):
            return p
    if sys.platform == "win32":
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-AppxPackage OpenAI.Codex).InstallLocation"],
                               capture_output=True, text=True, timeout=20)
            for loc in r.stdout.split():
                p = os.path.join(loc.strip(), "app", "resources", "codex.exe")
                if os.path.isfile(p):
                    return p
        except Exception:
            pass
        hits = sorted(glob.glob(r"C:\Program Files\WindowsApps\OpenAI.Codex_*\app\resources\codex.exe"))
        if hits:
            return hits[-1]
    return None
