#!/usr/bin/env python3
"""Exercise the local .472 diagnostic reader without device access."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def check(ok: bool, name: str) -> None:
    """Fail explicitly even under optimized Python."""
    if not ok:
        raise RuntimeError(name)
    print("PASS", name)


def invoke(script: Path, source: Path, output: Path) -> subprocess.CompletedProcess:
    """Run only the offline CLI with a bounded test deadline."""
    flags = ["-O"] if sys.flags.optimize else []
    return subprocess.run([sys.executable, "-I", "-B", *flags, str(script),
                           "--input", str(source), "--output", str(output)],
                          capture_output=True, text=True, timeout=5)


def valid(root: Path, script: Path) -> None:
    """Verify existing report semantics and exclusive output."""
    source, output = root / "plain.log", root / "result.json"
    source.write_text("unrelated line\n")
    result = invoke(script, source, output)
    report = json.loads(output.read_text())
    check(result.returncode == 0 and report["status"] == "NO_RECORDS", "plain log")
    check(report["release_go"] is False and report["optical_proven"] is False,
          "no inferred acceptance")
    before = output.read_bytes()
    check(invoke(script, source, output).returncode != 0
          and output.read_bytes() == before, "exclusive output")
    source.write_bytes(b"x" * (8 * 1024 * 1024))
    check(invoke(script, source, root / "limit.json").returncode == 0,
          "exact size limit")


def invalid(root: Path, script: Path) -> None:
    """Refuse unsuitable inputs without creating a result."""
    large, fifo, link, bad = [root / name for name in ("large", "fifo", "link", "bad")]
    with large.open("wb") as stream:
        stream.truncate(8 * 1024 * 1024 + 1)
    os.mkfifo(fifo)
    link.symlink_to(root / "plain.log")
    bad.write_bytes(b"\xff")
    cases = [(large, "oversized"), (fifo, "FIFO"), (link, "symlink"),
             (bad, "invalid UTF-8"), (root, "directory"),
             (root / "missing", "missing")]
    for index, (source, label) in enumerate(cases):
        output = root / f"invalid-{index}.json"
        result = invoke(script, source, output)
        check(result.returncode == 2 and not output.exists(), label)


def main() -> int:
    """Run ten deterministic CLI checks in disposable local storage."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", type=Path, default=Path(__file__).resolve().parents[1]
                        / "scripts/memory-window472-analyze.py")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="usp-eng03-memory472-") as tmp:
        root = Path(tmp)
        valid(root, args.script)
        invalid(root, args.script)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
