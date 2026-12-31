#!/usr/bin/env python3
"""Check the AIDA64 client and its page on a computer.

Builds the real client with memory checks and connects it to a small server
in this script that answers like AIDA64 RemoteSensor. Then checks that the
profile uses the client. Needs g++. No panel and no AIDA64 are used.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "components/usp_aida64"
PROFILE = ROOT / ("firmware/ukraine-status-panel-features-"
                  "preview-0.115.483-dev.yaml")
WIRING = (
    "- include/usp_aida64_view.h",
    "- usp_aida64",
    "- id: page_pc",
    "- script.execute: pc_page_tick",
    "id(aida64_client).set_address(",
    "id(aida64_client).set_enabled(",
)
READINGS = (
    "data: Page0|{|}Simple1|CPU_LOAD 23%{|}Simple2|CPU_TEMP N/A C{|}"
    "Simple3|{|}Simple4|NET_RX 5000.0 KB/s{|}\r\n\r\n"
)


class FakeAida64(BaseHTTPRequestHandler):
    """Answers one request with readings and keeps the connection open."""

    def do_GET(self) -> None:
        """Send the readings for /sse only."""
        if self.path != "/sse":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(READINGS.encode())
        self.wfile.flush()
        self.rfile.read(1)  # wait until the client leaves

    def log_message(self, *_args) -> None:
        """Keep the output of the test short."""


def build(directory: str, name: str, *extra: Path) -> Path:
    """Compile one test program with memory checks."""
    program = Path(directory) / name
    # The view header names the component by its path in the firmware.
    link = Path(directory) / "esphome/components/usp_aida64"
    if not link.exists():
        link.parent.mkdir(parents=True)
        link.symlink_to(COMPONENT)
    subprocess.run(
        ["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
         "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
         "-I", str(ROOT / "tests/stubs-aida64"), "-I", directory,
         "-I", str(COMPONENT), "-I", str(ROOT / "include"),
         str(ROOT / f"tests/{name}.cpp"), *map(str, extra),
         "-o", str(program)],
        check=True)
    return program


def run_checks() -> None:
    """Run both programs, the second one against the test server."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAida64)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with TemporaryDirectory(prefix="usp-aida64-") as directory:
        subprocess.run([str(build(directory, "aida64-stream-native"))],
                       check=True)
        client = build(directory, "aida64-native",
                       COMPONENT / "aida64_client.cpp")
        subprocess.run([str(client), str(server.server_port)], check=True)
    server.shutdown()


def check_wiring() -> None:
    """The profile must use the client; otherwise it does nothing."""
    profile = PROFILE.read_text(encoding="utf-8")
    missing = [text for text in WIRING if text not in profile]
    if missing:
        raise SystemExit(f"Not connected in the profile: {missing}")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    run_checks()
    check_wiring()
    logger.info("AIDA64=PASS")
