#!/usr/bin/env python3
"""Read-only WSGI adapter for an already authenticated HTTPS server.

No standalone listener, login, token issuance, or trust in client headers.
The hosting WSGI server must authenticate and set REMOTE_USER itself.
"""

import argparse
import json
from pathlib import Path
import runpy
import time
from urllib.parse import urlsplit

from loguru import logger

AGG = runpy.run_path(str(Path(__file__).with_name("ai-quota470-aggregate.py")))
ROUTE = "/api/ai-limits/status"
HEADERS = [("Content-Type", "application/json; charset=utf-8"),
           ("Cache-Control", "no-store, private"),
           ("X-Content-Type-Options", "nosniff"),
           ("Cross-Origin-Resource-Policy", "same-origin"),
           ("Vary", "Cookie, Authorization")]
MAX_BODY = 8192


def response(start, status, body, extra=()):
    """Serialize bounded JSON without exposing exception details."""
    raw = json.dumps(body, allow_nan=False, separators=(",", ":")).encode()
    if len(raw) > MAX_BODY:
        status = "503 Service Unavailable"
        raw = b'{"error":"unavailable"}'
    start(status, HEADERS + list(extra) + [("Content-Length", str(len(raw)))])
    return [raw]


def check_request(env, authority, origin, principal):
    """Require exact HTTPS origin and server-authenticated identity."""
    if env.get("REMOTE_USER") != principal:
        return "401 Unauthorized"
    if (env.get("wsgi.url_scheme") != "https" or
            env.get("HTTP_HOST") != authority or
            env.get("HTTP_ORIGIN", origin) != origin or
            env.get("HTTP_SEC_FETCH_SITE", "none") not in ("same-origin", "none")):
        return "403 Forbidden"
    if env.get("PATH_INFO") != ROUTE or env.get("QUERY_STRING", ""):
        return "404 Not Found"
    if env.get("REQUEST_METHOD") != "GET":
        return "405 Method Not Allowed"
    if env.get("CONTENT_LENGTH", "") not in ("", "0"):
        return "400 Bad Request"
    return None


def create_app(registry, directory, principal, origin, clock=time.time):
    """Return an adapter; caller owns trusted HTTPS and authentication setup."""
    parts = urlsplit(origin)
    if (not principal or parts.scheme != "https" or not parts.hostname
            or parts.username or parts.password or parts.path
            or parts.query or parts.fragment or origin != "https://" + parts.netloc):
        raise ValueError("invalid trusted origin or principal")

    def app(env, start):
        rejected = check_request(env, parts.netloc, origin, principal)
        if rejected:
            extra = [("Allow", "GET")] if rejected.startswith("405") else []
            return response(start, rejected, {"error": "request_rejected"}, extra)
        try:
            data = AGG["aggregate"](registry, directory, int(clock()))
            return response(start, "200 OK", data)
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            logger.warning("AI_STATUS_HTTP=UNAVAILABLE")
            return response(start, "503 Service Unavailable", {"error": "unavailable"})
    return app


def main():
    """Explain the hosting contract; this module never starts a server."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("Import create_app from trusted WSGI hosting configuration; no listener started.")


if __name__ == "__main__":
    main()
