"""Open a URL in the user's browser, including from WSL (where Python can't see the Windows browser)."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)
import os, shutil, subprocess, webbrowser

def is_wsl():
    try:
        return "microsoft" in open("/proc/version").read().lower()
    except Exception:
        return False

def open_url(url):
    if is_wsl():
        for cmd in (["wslview", url], ["explorer.exe", url], ["cmd.exe", "/c", "start", "", url.replace("&", "^&")]):
            if shutil.which(cmd[0]):
                try:
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return True
                except Exception:
                    pass
        return False
    try:
        return webbrowser.open(url)
    except Exception:
        return False

def file_url(path):
    path = os.path.abspath(path)
    if is_wsl() and shutil.which("wslpath"):
        try:
            win = subprocess.run(["wslpath", "-w", path], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
            if win:
                return "file:///" + win.replace("\\", "/")
        except Exception:
            pass
    import pathlib
    return pathlib.Path(path).as_uri()  # file:///C:/... on Windows, file:///home/... elsewhere

if __name__ == "__main__":
    import sys
    target = sys.argv[1]
    url = target if "://" in target else file_url(target)
    if not open_url(url):
        print("Could not open a browser. Open this yourself: " + url)
    else:
        # A browser can fail to appear without an error (an agent's sandbox, a remote session), so always give the path.
        print("Opened " + url + "\nIf no page appeared, open it yourself: " + (target if "://" in target else os.path.abspath(target)))
