"""Find the codex command, which isn't always on PATH.

On Windows the Codex app doesn't put codex on PATH. It ships its own codex.exe inside the app's
install folder (which changes with every update). Its sandbox keeps a copy in ~/.codex/.sandbox-bin,
but that copy often lacks the helper it needs to run commands, so it is only a last resort.
"""
import glob, os, shutil, subprocess, sys


def appx_candidates(text):
    """codex.exe inside each install folder PowerShell printed, one folder per line.
    The folder is under "C:\\Program Files", so a line must never be split at its spaces."""
    return [os.path.join(line.strip(), "app", "resources", "codex.exe") for line in text.splitlines() if line.strip()]


def find_codex():
    exe = shutil.which("codex")
    if exe:
        return exe
    if sys.platform == "win32":
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-AppxPackage OpenAI.Codex).InstallLocation"],
                               capture_output=True, text=True, timeout=20)
            for p in appx_candidates(r.stdout):
                if os.path.isfile(p):
                    return p
        except Exception:
            pass
        hits = sorted(glob.glob(r"C:\Program Files\WindowsApps\OpenAI.Codex_*\app\resources\codex.exe"))
        if hits:
            return hits[-1]
    # Last resort: the copy Codex's sandbox keeps. On Windows that copy can't run commands unless its
    # helper program sits beside it, so without the helper it is skipped.
    home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
    for name in ("codex.exe", "codex"):
        p = os.path.join(home, ".sandbox-bin", name)
        if os.path.isfile(p) and (name == "codex" or os.path.isfile(os.path.join(home, ".sandbox-bin", "codex-code-mode-host.exe"))):
            return p
    return None
