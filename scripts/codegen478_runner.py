"""Single-attempt state and bounded subprocess capture for private codegen."""
from __future__ import annotations

import fcntl
import json
import os
import re
import selectors
import signal
import stat
import subprocess
import time
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Callable, Iterator

import entrypoint_recovery_io as io

MAX_LOG = 4 * 1024**2


def require(condition: bool) -> None:
    """Fail closed independently of Python optimization."""
    if not condition:
        raise ValueError("Codegen admission conflict")


def private_directory(path: Path) -> None:
    """Require a canonical, owner-only directory."""
    require(path.is_absolute() and path.resolve() == path)
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700)


@contextmanager
def locked(path: Path) -> Iterator[None]:
    """Take an existing cooperative lock without creating or replacing it."""
    require(path.parent.resolve() == path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode))
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def marker(pin: str, status: str, code: int | None = None,
           log: bytes | None = None) -> bytes:
    """Encode the closed marker schema in deterministic form."""
    return (json.dumps({"plan_sha256": pin, "status": status,
                        "exit_code": code,
                        "log_sha256": None if log is None else sha256(log).hexdigest(),
                        "log_bytes": None if log is None else len(log)},
                       sort_keys=True) + "\n").encode()


def kill_group(process: subprocess.Popen[bytes]) -> None:
    """Terminate the started process group without retrying the command."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=10)


def drain(process: subprocess.Popen[bytes], fd: int, limit: int,
          deadline: float) -> int:
    """Copy bounded merged output and enforce a monotonic deadline."""
    require(process.stdout is not None)
    total = 0
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise TimeoutError("Codegen timeout")
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                break
            if total + len(chunk) > limit:
                raise ValueError("Codegen log limit")
            view = memoryview(chunk)
            while view:
                written = os.write(fd, view)
                require(written > 0)
                view = view[written:]
            total += len(chunk)
    return process.wait(timeout=max(0.001, deadline - time.monotonic()))


def capture(command: tuple[str, ...], root: Path, env: dict[str, str],
            timeout: float, limit: int = MAX_LOG) -> int:
    """Run a single process group with private bounded output."""
    require(0 < timeout <= 300 and 0 < limit <= MAX_LOG)
    fd = os.open(root / "raw.log", os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                 0o600)
    try:
        with subprocess.Popen(command, cwd=root, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,
                              start_new_session=True) as process:
            try:
                return drain(process, fd, limit, time.monotonic() + timeout)
            except BaseException:
                kill_group(process)
                raise
    finally:
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class Attempt:
    """Persistent one-shot claim; unknown states never permit automatic retry."""

    def __init__(self, root: Path, lock: Path, pin: str) -> None:
        """Bind the private journal to an exact plan identity."""
        private_directory(root)
        require(re.fullmatch(r"[0-9a-f]{64}", pin) is not None)
        self.root = root
        self.lock = lock
        self.pin = pin

    def status(self) -> str:
        """Observe marker state; staged or malformed markers block replay."""
        private_directory(self.root)
        intent = self.root / "INTENT"
        result = self.root / "RESULT"
        if any(io.observe(io.staged_path(p)) is not None
               for p in (intent, result)):
            return "UNCERTAIN"
        claim, terminal = io.observe(intent), io.observe(result)
        if claim is None and terminal is None:
            return ("UNCERTAIN" if io.observe(self.root / "raw.log")
                    is not None else "READY")
        if claim != (marker(self.pin, "CLAIMED"), 0o600):
            return "UNCERTAIN"
        if terminal is None:
            return "UNCERTAIN"
        return self.terminal(terminal)

    def terminal(self, value: tuple[bytes, int]) -> str:
        """Check exact result schema and require the corresponding log."""
        try:
            data = json.loads(value[0])
            code = data["exit_code"]
            status = "EXIT_OK" if code == 0 else "EXIT_FAILED"
            require(type(code) is int and -255 <= code <= 255)
            log = io.observe(self.root / "raw.log")
            require(log is not None and log[1] == 0o600
                    and len(log[0]) <= MAX_LOG)
            require(value == (marker(self.pin, status, code, log[0]),
                              0o600))
        except (ValueError, KeyError, TypeError, OSError):
            return "UNCERTAIN"
        return status

    def run(self, command: tuple[str, ...], env: dict[str, str],
            preflight: Callable[[], None], timeout: float,
            limit: int = MAX_LOG) -> str:
        """Consume a durable claim before launch; never retry on error."""
        with locked(self.lock):
            require(self.status() == "READY")
            preflight()
            io.publish(self.root / "INTENT", None,
                       (marker(self.pin, "CLAIMED"), 0o600))
            code = capture(command, self.root, env, timeout, limit)
            status = "EXIT_OK" if code == 0 else "EXIT_FAILED"
            log = io.observe(self.root / "raw.log")
            require(log is not None and log[1] == 0o600)
            io.publish(self.root / "RESULT", None,
                       (marker(self.pin, status, code, log[0]), 0o600))
            require(self.status() == status)
            return status

    def inspect(self) -> str:
        """Read-only reconciliation; never delete a claim or partial output."""
        with locked(self.lock):
            return self.status()
