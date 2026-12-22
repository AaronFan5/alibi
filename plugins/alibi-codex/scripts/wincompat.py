"""Make Alibi's scripts behave the same on Windows as on macOS and Linux.

On Windows, Python reads and writes text in the local code page (often cp1252) unless told otherwise,
so a brief or diff with any non-English character would crash or come out garbled. Importing this
module makes open() and the standard streams default to UTF-8. It does nothing on other systems
or when Python already runs in UTF-8 mode."""
import builtins, os, sys

if os.name == "nt" and not sys.flags.utf8_mode and not getattr(builtins, "_alibi_utf8", False):
    _open = builtins.open

    def _utf8_open(file, mode="r", buffering=-1, encoding=None, *args, **kwargs):
        if "b" not in mode and encoding is None:
            encoding = "utf-8"
        return _open(file, mode, buffering, encoding, *args, **kwargs)

    builtins.open = _utf8_open
    builtins._alibi_utf8 = True
    for _s in (sys.stdin, sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
