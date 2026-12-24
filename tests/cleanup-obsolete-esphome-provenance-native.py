#!/usr/bin/env python3
"""Verify old build cache cleanup cannot erase historical QA provenance."""

import argparse
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/cleanup_obsolete_esphome_builds.py"


def load():
    """Import the cleanup script without executing its main routine."""
    spec = importlib.util.spec_from_file_location("safe_cleanup", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_fixture(directory: Path, module) -> Path:
    """Create a tiny synthetic ESPHome build with historical graph files."""
    build = directory / "usp-fixture-0-115-421"
    build.mkdir()
    for name in module.PROVENANCE_FILES:
        path = build / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"unique-original-content:{name}".encode())
    return build


def reject(callback) -> None:
    """Require unsafe or incomplete provenance to fail before cleanup."""
    try:
        callback()
    except ValueError:
        return
    raise AssertionError("Unsafe cleanup provenance was accepted")


def verify_reference(module, folder: Path, build: Path) -> int:
    """Preserve explicitly referenced directories even when old."""
    reference = folder / "quality-test.py"
    reference.write_text(f'BUILD = "{build.name}"\n')
    assert module.candidate(build)
    assert module.referenced_by_qa(build, [reference])
    reference.write_text('BUILD = "different-build"\n')
    assert not module.referenced_by_qa(build, [reference])
    reference.unlink()
    reference.symlink_to(build / "src/main.cpp")
    reject(lambda: module.referenced_by_qa(build, [reference]))
    return 3


def verify_provenance(module, folder: Path, build: Path) -> int:
    """Escrow Ninja graph, source, CMake, compiler inputs and ELF."""
    module.PROOF = folder / "proof"
    result = module.escrow_provenance(build)
    assert len(result) == len(module.PROVENANCE_FILES)
    source = build / "build/.ninja_deps"
    retained = module.PROOF / "escrow" / build.name / "provenance"
    assert (retained / "build/.ninja_deps").read_bytes() == source.read_bytes()
    assert (retained / "build/firmware.elf").read_bytes()
    assert module.escrow_provenance(build) == result
    source.write_bytes(b"tampered-original-graph")
    reject(lambda: module.escrow_provenance(build))
    source.write_bytes(b"unique-original-content:build/.ninja_deps")
    (build / "src/main.cpp").unlink()
    reject(lambda: module.escrow_provenance(build))
    return 5


def main() -> None:
    """Run read-only QA on the project and temp-only mock build trees."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    assert 423 in module.KEEP
    assert {441, 443, 444, 445, 446, 447}.issubset(module.KEEP)
    with TemporaryDirectory(prefix="usp-cleanup-provenance-") as folder:
        directory = Path(folder)
        build = build_fixture(directory, module)
        cases = verify_reference(module, directory, build)
        cases += verify_provenance(module, directory, build)
    logger.info("ESPHOME_CLEANUP_PROVENANCE_NATIVE=PASS cases={} "
                "historical_ninja_preserved=1 deletion=0", cases)


if __name__ == "__main__":
    main()
