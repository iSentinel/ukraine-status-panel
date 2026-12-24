"""Bound private child output for the selected offline QA runner."""

import os
from pathlib import Path
import selectors
import signal
import subprocess
import time
from typing import BinaryIO

LOG_LIMIT = 8 * 1024 * 1024
TIMEOUT = 180


def _copy_output(process: subprocess.Popen, log: BinaryIO,
                 deadline: float, limit: int) -> str:
    """Capture at most limit bytes and distinguish EOF from overflow."""
    if process.stdout is None:
        raise ValueError("Missing child output pipe")
    count = 0
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                return "timeout"
            chunk = os.read(process.stdout.fileno(), min(65536, limit - count + 1))
            if not chunk:
                return "exit"
            size = min(len(chunk), limit - count)
            log.write(chunk[:size])
            count += size
            if len(chunk) != size:
                return "output_limit"


def _terminate(process: subprocess.Popen) -> None:
    """Stop only the isolated process group created for this child."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=5)


def capture(command: list[str], cwd: Path, env: dict[str, str],
            path: Path, limit: int = LOG_LIMIT,
            timeout: float = TIMEOUT) -> tuple[int | None, str]:
    """Run a child with capped output and return actual exit and reason."""
    if not 1 <= limit <= LOG_LIMIT or not 0 < timeout <= TIMEOUT:
        raise ValueError("Invalid capture bounds")
    deadline = time.monotonic() + timeout
    with path.open("xb") as log:
        try:
            process = subprocess.Popen(
                command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                start_new_session=True)
        except OSError:
            return None, "execution_error"
        try:
            reason = _copy_output(process, log, deadline, limit)
            if reason == "exit":
                try:
                    process.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    reason = "timeout"
            if reason != "exit":
                _terminate(process)
            return process.returncode, reason
        finally:
            if process.poll() is None:
                _terminate(process)
            if process.stdout is not None:
                process.stdout.close()
            log.flush()
            os.fsync(log.fileno())
