"""Private bounded export of an inactive code generation tree."""
from __future__ import annotations

import argparse
import json
import os
import stat
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO

from loguru import logger

import entrypoint_recovery_io as io
from codegen478_runner import private_directory, require

LIMIT = 256 * 1024**2
INODES = 16384
FORBIDDEN = frozenset({".bin", ".elf", ".o", ".a", ".obj", ".so"})


@dataclass(frozen=True)
class Row:
    """Observed file or directory identity, excluding access time."""

    relative: str
    device: int
    inode: int
    mode: int
    links: int
    size: int
    mtime: int
    ctime: int

    @classmethod
    def from_stat(cls, relative: str, st: os.stat_result) -> Row:
        """Capture stable metadata without access-time dependence."""
        return cls(relative, st.st_dev, st.st_ino, st.st_mode, st.st_nlink,
                   st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def fail_walk(error: OSError) -> None:
    """Do not silently skip unreadable directories."""
    raise error


def inventory(root: Path) -> tuple[Row, ...]:
    """Enumerate bounded same-device objects, including empty directories."""
    private_directory(root)
    device = root.stat().st_dev
    rows: list[Row] = []
    total = 0
    for folder, dirs, files in os.walk(root, followlinks=False,
                                       onerror=fail_walk):
        dirs.sort()
        for name in sorted(dirs + files):
            p = Path(folder) / name
            require(p.resolve() == p)
            st = p.lstat()
            require(st.st_dev == device and st.st_uid == os.geteuid())
            require(len(rows) < INODES - 1)
            if not stat.S_ISDIR(st.st_mode):
                require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1)
                require(p.suffix.lower() not in FORBIDDEN)
                total += st.st_size
                require(total <= LIMIT)
            rows.append(Row.from_stat(str(p.relative_to(root)), st))
    require(any(stat.S_ISREG(row.mode) for row in rows))
    return tuple(sorted(rows, key=lambda row: row.relative))


def transfer(stream: BinaryIO, output: BinaryIO, size: int) -> str:
    """Copy at most the observed byte count and return its SHA256."""
    h = sha256()
    remaining = size
    while remaining:
        data = stream.read(min(remaining, 65536))
        require(bool(data))
        output.write(data)
        h.update(data)
        remaining -= len(data)
    require(not stream.read(1))
    return h.hexdigest()


def copy_row(source: Path, dest: Path, row: Row) -> dict[str, int | str]:
    """Create a private file exclusively and synchronize its content."""
    p = source / row.relative
    target = dest / row.relative
    require(p.resolve() == p and target.parent.resolve() == target.parent)
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(Row.from_stat(row.relative, os.fstat(stream.fileno())) == row)
        out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                      os.O_NOFOLLOW, 0o600)
        with os.fdopen(out, "wb") as output:
            h = transfer(stream, output, row.size)
            require(Row.from_stat(row.relative, os.fstat(stream.fileno()))
                    == row)
            output.flush()
            os.fsync(output.fileno())
    return {"bytes": row.size, "sha256": h}


def verify(dest: Path, expected: dict[str, dict[str, int | str]],
           directories: set[str]) -> None:
    """Independently re-read the published files and directory inventory."""
    rows = inventory(dest)
    require({r.relative for r in rows if stat.S_ISDIR(r.mode)} == directories)
    files = [r for r in rows if stat.S_ISREG(r.mode)]
    require({r.relative for r in files} == expected.keys())
    for row in files:
        p = dest / row.relative
        require(stat.S_IMODE(row.mode) == 0o600)
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            require(Row.from_stat(row.relative, os.fstat(stream.fileno()))
                    == row)
            h = sha256()
            remaining = row.size
            while remaining:
                chunk = stream.read(min(65536, remaining))
                require(bool(chunk))
                h.update(chunk)
                remaining -= len(chunk)
            require(not stream.read(1))
            require(Row.from_stat(row.relative, os.fstat(stream.fileno()))
                    == row)
        require(expected[row.relative] == {"bytes": row.size,
                                           "sha256": h.hexdigest()})


def export(source: Path, dest: Path, journal: Path) -> dict[str, object]:
    """One-shot export; claim before copying and retain partial failures."""
    for p in (source, dest, journal):
        private_directory(p)
    roots = (source, dest, journal)
    require(not any(a.is_relative_to(b) for a in roots for b in roots
                    if a != b) and len(set(roots)) == 3)
    require(not list(dest.iterdir()) and not list(journal.iterdir()))
    rows = inventory(source)
    io.publish(journal / "INTENT", None, (b"EXPORT_V1\n", 0o600))
    directories = {r.relative for r in rows if stat.S_ISDIR(r.mode)}
    for rel in sorted(directories, key=lambda s: (s.count("/"), s)):
        (dest / rel).mkdir(mode=0o700)
    files = {r.relative: copy_row(source, dest, r) for r in rows
             if stat.S_ISREG(r.mode)}
    require(inventory(source) == rows)
    verify(dest, files, directories)
    for rel in sorted(directories, key=lambda s: (-s.count("/"), s)):
        io.sync_directory(dest / rel)
    io.sync_directory(dest)
    io.sync_directory(dest.parent)
    manifest = {"schema": "usp-478-export-v1", "status": "EXPORTED",
                "files": files, "directories": sorted(directories),
                "bytes": sum(int(x["bytes"]) for x in files.values())}
    raw = (json.dumps(manifest, sort_keys=True) + "\n").encode()
    io.publish(journal / "RESULT", None, (raw, 0o600))
    require(io.observe(journal / "RESULT") == (raw, 0o600))
    return manifest


def main() -> int:
    """Expose an explicitly scoped export, not a generation command."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    parser.add_argument("--journal", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = export(args.source, args.destination, args.journal)
    except (OSError, ValueError):
        logger.error("CODEGEN_EXPORT=BLOCKED_OR_UNCERTAIN")
        return 2
    print(json.dumps({"status": result["status"], "bytes": result["bytes"],
                      "files": len(result["files"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
