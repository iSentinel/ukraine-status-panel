"""Common non-replacing publication primitives for generated map resources."""

import os
from pathlib import Path
import stat
import tempfile

FILE_LIMIT = 2 * 1024 * 1024
TREE_LIMIT = 16 * 1024 * 1024
MAX_FILES = 66


def read_resource(path: Path) -> bytes:
    """Read bounded regular content and detect changes during the read."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > FILE_LIMIT:
            raise ValueError("Invalid resource file")
        raw = stream.read(FILE_LIMIT + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > FILE_LIMIT
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Resource changed")
    return raw


def _check_layout(root: Path, child: str, top: tuple[str, ...],
                  max_files: int) -> Path:
    """Validate the fixed-depth layout with bounded directory enumeration."""
    expected = set(top) | {child}
    if (not 1 <= max_files <= MAX_FILES or len(expected) != len(top) + 1
            or len(top) > max_files
            or any(not n or Path(n).name != n or n in (".", "..")
                   for n in expected)):
        raise ValueError("Invalid resource layout")
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid resource directory")
    seen = set()
    for path in root.iterdir():
        if path.name not in expected:
            raise ValueError("Unexpected resource entries")
        seen.add(path.name)
    if seen != expected:
        raise ValueError("Missing resource entries")
    directory = root / child
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Invalid resource subdirectory")
    return directory


def tree_inventory(root: Path, child: str, top: tuple[str, ...],
                   max_files: int) -> dict[str, bytes]:
    """Read a bounded tree with an exact layout and aggregate byte limit."""
    directory = _check_layout(root, child, top, max_files)
    paths = [root / name for name in top]
    for path in directory.iterdir():
        paths.append(path)
        if len(paths) > max_files:
            raise ValueError("Too many resource files")
    result = {}
    total = 0
    for path in paths:
        raw = read_resource(path)
        total += len(raw)
        if total > TREE_LIMIT:
            raise ValueError("Resource tree exceeds limit")
        result[str(path.relative_to(root))] = raw
    return result


def sync_directory(path: Path) -> None:
    """Flush directory entries on the local Linux filesystem."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish_tree(stage: Path, output: Path, check: bool, child: str,
                 top: tuple[str, ...], max_files: int) -> None:
    """Preserve old trees; publish new files exclusively, metadata last."""
    expected = tree_inventory(stage, child, top, max_files)
    if output.exists() or output.is_symlink():
        if tree_inventory(output, child, top, max_files) != expected:
            raise ValueError("Existing resources differ; use a fresh output")
        return
    if check:
        raise ValueError("Output is absent")
    output.mkdir()
    (output / child).mkdir()
    for name in sorted(expected, key=lambda name: name == "metadata.json"):
        with (output / name).open("xb") as stream:
            stream.write(expected[name])
            stream.flush()
            os.fsync(stream.fileno())
    sync_directory(output / child)
    sync_directory(output)
    sync_directory(output.parent)
    if tree_inventory(output, child, top, max_files) != expected:
        raise ValueError("Published resources differ")


def publish_header(target: Path, content: str, check: bool) -> None:
    """Preserve existing files and publish a complete new file exclusively."""
    target = target.absolute()
    if target.parent.resolve() != target.parent or not target.parent.is_dir():
        raise ValueError("Use an existing trusted output parent")
    expected = content.encode("utf-8")
    if not expected or len(expected) > 2 * 1024 * 1024:
        raise ValueError("Invalid generated header size")
    if target.exists() or target.is_symlink():
        if read_resource(target) != expected:
            raise ValueError("Existing header differs; use a fresh output")
        return
    if check:
        raise ValueError("Header is absent")
    with tempfile.TemporaryDirectory(prefix=".map-header-",
                                     dir=target.parent) as name:
        stage = Path(name) / "header"
        with stage.open("xb") as stream:
            stream.write(expected)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(stage, target)
        if read_resource(target) != expected:
            raise ValueError("Published header mismatch")
        sync_directory(target.parent)

