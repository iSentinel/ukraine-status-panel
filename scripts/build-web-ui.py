#!/usr/bin/env python3
"""Build or verify the embedded Web UI using the locked Terser dependency.

Prepare tools with npm ci --prefix tools/web-ui. Node.js 20 or newer is
required; NODE_BIN may select its executable. No network is used here.
"""
from __future__ import annotations

import argparse
import gzip
import os
from pathlib import Path
import shutil
import subprocess
import stat
import selectors
import signal
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "firmware/webui/usp-web-ui.src.js"
DEFAULT_OUTPUT = ROOT / "firmware/webui/usp-web-ui.js"
GZIP_BUDGET_BYTES = 16 * 1024
MAX_ASSET_BYTES = 1024 * 1024


def node_executable() -> str:
    """Find an explicitly selected, installed or project-local Node runtime."""
    selected = os.environ.get("NODE_BIN") or shutil.which("node")
    if selected:
        return selected
    local = ROOT.parent / ".qa-tools/node/bin/node"
    if local.is_file():
        return str(local)
    raise SystemExit("Node.js missing; see tools/web-ui/README.md.")


def gzip_size(source: str) -> int:
    """Return the deterministic gzip size used as the flash budget metric."""
    return len(gzip.compress(source.encode("utf-8"), mtime=0))


def enforce_budget(source: str) -> int:
    """Reject assets whose compressed ESPHome representation is too large."""
    size = gzip_size(source)
    if size > GZIP_BUDGET_BYTES:
        raise SystemExit(
            f"Embedded Web UI gzip size {size} exceeds "
            f"{GZIP_BUDGET_BYTES} byte budget"
        )
    return size


def read_asset(path: Path) -> tuple[str, int]:
    """Read one bounded regular UTF-8 snapshot without final symlinks."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode)
                or not 0 < before.st_size <= MAX_ASSET_BYTES):
            raise ValueError("Invalid asset size or type")
        with os.fdopen(os.dup(fd), "rb") as stream:
            raw = stream.read(MAX_ASSET_BYTES + 1)
        after = os.fstat(fd)
        if (len(raw) != before.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Asset changed during read")
    finally:
        os.close(fd)
    return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n"), len(raw)


def stop_child(process: subprocess.Popen[bytes]) -> None:
    """Kill only the process group created for the minifier."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=5)


def read_child(process: subprocess.Popen[bytes], deadline: float) -> bytes:
    """Read bounded stdout until EOF or terminate on limit/deadline."""
    if process.stdout is None:
        raise ValueError("Missing minifier stdout")
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise subprocess.TimeoutExpired("minifier", 45)
            chunk = os.read(process.stdout.fileno(),
                            min(65536, MAX_ASSET_BYTES - len(data) + 1))
            if not chunk:
                return bytes(data)
            data.extend(chunk)
            if len(data) > MAX_ASSET_BYTES:
                raise ValueError("Minifier output exceeds limit")


def capture_minifier(command: list[str], source: bytes,
                     timeout: float = 45) -> bytes:
    """Avoid pipe input deadlocks and never expose minifier stderr."""
    if not 0 < len(source) <= MAX_ASSET_BYTES or not 0 < timeout <= 45:
        raise ValueError("Invalid minifier capture bounds")
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryFile() as input_file:
        input_file.write(source)
        input_file.seek(0)
        process = subprocess.Popen(
            command, stdin=input_file, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, start_new_session=True)
        completed = False
        try:
            data = read_child(process, deadline)
            process.wait(timeout=max(0, deadline - time.monotonic()))
            completed = True
            if process.returncode:
                raise ValueError("Minifier failed")
            return data
        finally:
            if not completed:
                stop_child(process)
            if process.stdout is not None:
                process.stdout.close()


def compact(source: str) -> str:
    """Parse and minify JavaScript without changing external property names."""
    command = [node_executable(), str(ROOT / "tools/web-ui/build.cjs")]
    raw = capture_minifier(command, source.encode("utf-8"))
    result = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    if not result.strip():
        raise SystemExit("Web UI minification produced an empty file")
    return result


class PublicationUncertain(OSError):
    """The output was published, but durable completion was not confirmed."""


def sync_directory(path: Path) -> None:
    """Synchronize the parent directory after publication."""
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def output_state(path: Path) -> os.stat_result | None:
    """Reject special files and hard links before generating a resource."""
    try:
        state = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(state.st_mode) or state.st_nlink != 1:
        raise ValueError("Invalid output file type or link count")
    return state


def state_key(state: os.stat_result | None) -> tuple[int, ...] | None:
    """Compare output identity and mutation metadata, not access time."""
    if state is None:
        return None
    return (state.st_dev, state.st_ino, state.st_mode, state.st_nlink,
            state.st_size, state.st_mtime_ns, state.st_ctime_ns)


def publish_asset(path: Path, source: Path, content: str,
                  previous: os.stat_result | None) -> None:
    """Stage and synchronize a complete resource before publishing it."""
    if previous is not None and os.path.samestat(previous, source.stat()):
        raise ValueError("Source and output are the same file")
    raw = content.encode("utf-8")
    if not 0 < len(raw) <= MAX_ASSET_BYTES:
        raise ValueError("Invalid generated asset size")
    fd, name = tempfile.mkstemp(prefix=".usp-web-ui-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            if previous is not None:
                os.fchmod(stream.fileno(), stat.S_IMODE(previous.st_mode) & 0o777)
            stream.flush()
            os.fsync(stream.fileno())
        if state_key(output_state(path)) != state_key(previous):
            raise ValueError("Output changed during generation")
        if previous is None:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
        try:
            temporary.unlink(missing_ok=True)
            sync_directory(path.parent)
        except OSError:
            raise PublicationUncertain("Published output durability unknown") from None
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    """Keep the existing build/check command-line contract."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    previous = None if args.check else output_state(args.output)
    source, source_size = read_asset(args.source)
    expected = compact(source)
    gzip_bytes = enforce_budget(expected)
    if args.check:
        actual, output_size = read_asset(args.output)
        if actual != expected:
            raise SystemExit("embedded Web UI is stale; run scripts/build-web-ui.py")
        print(
            f"WEB_UI_BUILD=PASS source={source_size} "
            f"runtime={output_size} gzip={gzip_bytes} "
            f"budget={GZIP_BUDGET_BYTES}"
        )
        return 0
    publish_asset(args.output, args.source, expected, previous)
    print(args.output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PublicationUncertain:
        raise SystemExit(
            "WEB_UI_BUILD=UNCERTAIN output may be published; "
            "verify with --check before retrying"
        ) from None
    except (OSError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Web UI asset read, write or execution failed") from None
