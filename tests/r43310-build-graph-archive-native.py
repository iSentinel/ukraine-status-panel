#!/usr/bin/env python3
"""Test archive and dependency checks in an isolated host directory."""

import argparse
import runpy
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/r43310-archive459-build-graph.py"
RECORD = "main.o: #deps 1, deps mtime 123 (VALID)\n    panel.h\n"


def rejected(operation):
    """Assert that corrupted input fails validation."""
    try:
        operation()
    except ValueError:
        return 1
    raise AssertionError("Invalid graph or archive passed verification")


def test_graph(api):
    """Reject stale records, a truncated stream and mismatched outputs."""
    parse = api["parse_dependencies"]
    graph = parse(RECORD)
    assert graph == {"main.o": ["panel.h"]}
    verify = api["verify_targets"]
    verify([{"output": "main.o"}], graph, 1)
    invalid = [
        RECORD + RECORD,
        RECORD.replace("VALID", "STALE"),
        RECORD.replace("#deps 1", "#deps 2"),
        RECORD.replace("#deps 1", "#deps 0"),
    ]
    count = sum(rejected(lambda: parse(data)) for data in invalid)
    count += rejected(lambda: verify([{"output": "wrong.o"}], graph, 1))
    duplicate = [{"output": "main.o"}, {"output": "main.o"}]
    return count + rejected(lambda: verify(duplicate, graph, 2))


def test_archive(api, directory):
    """Detect an extra member and a changed member of equal size."""
    member = directory / "metadata"
    member.write_bytes(b"known")
    records = {"meta": api["fingerprint"](member)}
    verify = api["check_archive"]
    archive = directory / "graph.tar.gz"
    api["archive_files"](archive, {"meta": member})
    verify(archive, records)

    extra = directory / "extra.tar.gz"
    api["archive_files"](extra, {"meta": member, "unexpected": member})
    count = rejected(lambda: verify(extra, records))

    member.write_bytes(b"other")
    damaged = directory / "damaged.tar.gz"
    api["archive_files"](damaged, {"meta": member})
    count += rejected(lambda: verify(damaged, records))
    linked = directory / "linked.tar.gz"
    with tarfile.open(linked, "x:gz") as stream:
        link = tarfile.TarInfo("meta")
        link.type = tarfile.SYMTYPE
        link.linkname = "other"
        stream.addfile(link)
    return count + rejected(lambda: verify(linked, records))


def test_metadata(api, directory):
    """Reject changed live metadata and invalid frozen archive members."""
    tree = directory / "tree"
    frozen = directory / "frozen"
    frozen.mkdir()
    build = tree / "build"
    (build / "CMakeFiles").mkdir(parents=True)
    names = (".ninja_deps", ".ninja_log", "build.ninja", "CMakeCache.txt",
             "CMakeFiles/rules.ninja")
    sources = {name: build / name for name in names}
    for name, path in sources.items():
        path.write_text(name)
    archive = frozen / "graph-metadata.tar.gz"
    api["archive_files"](archive, sources)
    verify = api["verify_live_metadata"]
    verify(frozen, tree)
    sources[".ninja_deps"].write_text("changed")
    count = rejected(lambda: verify(frozen, tree))
    sources[".ninja_deps"].write_text(".ninja_deps")
    archive.unlink()
    api["archive_files"](archive, {k: v for k, v in sources.items()
                                   if k != ".ninja_log"})
    count += rejected(lambda: verify(frozen, tree))
    archive.unlink()
    api["archive_files"](archive, dict(sources, extra=build / "build.ninja"))
    return count + rejected(lambda: verify(frozen, tree))


def main():
    """Run the verifier without building the firmware or touching hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    api = runpy.run_path(str(SCRIPT))
    with TemporaryDirectory(prefix="usp-graph-native-") as folder:
        failed = test_graph(api) + test_archive(api, Path(folder))
        failed += test_metadata(api, Path(folder))
    assert failed == 12
    logger.info("Build graph host checks passed, {} mutations rejected", failed)


if __name__ == "__main__":
    main()
