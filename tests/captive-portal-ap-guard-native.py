#!/usr/bin/env python3
"""Check that the open setup access point offers only the Wi-Fi setup page.

While the panel runs its setup access point, anyone nearby can join it
without a password. This test makes sure that, in that state, the Wi-Fi
setup portal answers every request itself:

* the portal handler is asked before all other Web UI handlers
  (checked by compiling the real web_server_base.cpp with test doubles);
* the portal claims every request while it is active and refuses
  everything that is not a plain page load (checked in the source).

Nothing is sent to a device.

Usage:
    python3 tests/captive-portal-ap-guard-native.py
"""

import argparse
import re
import subprocess
import tempfile
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PORTAL = ROOT / "components/captive_portal"


def run_order_check() -> None:
    """Compile and run the handler order check with address/UB sanitizers."""
    base = ROOT / "components/web_server_base"
    with tempfile.TemporaryDirectory(prefix="usp-ap-guard-") as temporary:
        binary = Path(temporary) / "test"
        command = [
            "g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-pthread",
            "-I", str(ROOT / "tests/web_credentials_host"),
            "-I", str(base),
            str(ROOT / "tests/captive_portal_guard_host/main.cpp"),
            str(base / "web_server_base.cpp"),
            "-o", str(binary),
        ]
        subprocess.run(command, check=True, timeout=120)
        subprocess.run([str(binary)], check=True, timeout=30)


def function_body(source: str, signature: str) -> str:
    """Return the text of one C++ function, from its signature to its end.

    The end is found by counting curly braces, so it also works for
    functions written inside a class.
    """
    start = source.index(signature)
    depth = 0
    for index in range(source.index("{", start), len(source)):
        depth += {"{": 1, "}": -1}.get(source[index], 0)
        if depth == 0:
            return source[start:index + 1]
    raise AssertionError(f"unbalanced braces after {signature}")


def require(condition: bool, message: str) -> None:
    """Stop with a clear message when a check fails (works under python -O)."""
    if not condition:
        raise AssertionError(message)


def check_portal_source() -> None:
    """Check the portal claims all requests and refuses non-GET ones."""
    header = (PORTAL / "captive_portal.h").read_text()
    source = (PORTAL / "captive_portal.cpp").read_text()
    can_handle = function_body(header, "bool canHandle(")
    require(re.search(r"return this->active_;", can_handle) is not None,
            "portal must claim every request while the access point is on")
    setup = function_body(source, "void CaptivePortal::setup()")
    require("add_first_handler_without_auth(this)" in setup,
            "portal must register in front of the Web UI handlers")
    start = function_body(source, "void CaptivePortal::start()")
    require("add_handler" not in start,
            "portal must not register again when the access point starts")
    handle = function_body(source, "void CaptivePortal::handleRequest(")
    refuse = handle.find("!= HTTP_GET")
    serve = handle.find("handle_config")
    require(0 <= refuse < serve, "non-GET requests must be refused first")
    require("send(403" in handle, "refused requests must get HTTP 403")


def main() -> None:
    """Run both checks and print one PASS line."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args()
    run_order_check()
    check_portal_source()
    logger.info("CAPTIVE_PORTAL_AP_GUARD=PASS order+source; no device writes")


if __name__ == "__main__":
    main()
