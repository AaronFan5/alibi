"""Checks that a request to one of Alibi's local pages really came from that page.

The pages listen on 127.0.0.1 only, but any website open in the same browser can still send a request
to that address. So a request that changes something must come from the page itself: the browser's
Origin header has to be this server, and the body has to be sent as JSON, which another site can't do
without asking first (and these servers never say yes).
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import wincompat  # noqa: E402,F401  (UTF-8 on Windows)


def local_host(headers):
    return headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")


def own_page(headers):
    """True for a POST sent by the page this server served (or by a script on this computer, which sends no Origin)."""
    host = headers.get("Host", "")
    if not local_host(headers):
        return False
    origin = headers.get("Origin")
    if origin is not None and origin != "http://" + host:
        return False
    if headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
        return False
    return headers.get("Content-Type", "").split(";")[0].strip().lower() == "application/json"
