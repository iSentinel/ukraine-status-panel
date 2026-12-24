#!/usr/bin/env python3
"""Validate actual retention decisions inside disposable directories."""

import argparse
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from loguru import logger


SOURCE = Path(__file__).resolve().parents[1] / "scripts/artifact-retention-cleanup.py"


def load_policy():
    """Import the real retention tool without launching its CLI."""
    spec = importlib.util.spec_from_file_location("usp_retention", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_dir(root, name, hours_ago):
    """Create a fixture root with a predictable modification time."""
    path = root / name
    path.mkdir()
    (path / "test.bin").write_bytes(b"fixture")
    age = time.time() - hours_ago * 3600
    os.utime(path, (age, age))
    return path


def test_retention(module, root):
    """Retain protected/recent/latest and prune only truly old roots."""
    module.ARTIFACTS = root
    module.KEEP = frozenset({"rollback", "installed"})
    module.REQUIRED = ("rollback/test.bin", "installed/test.bin")
    module.PINNED_SHA256 = {}
    module.RELEASE_REQUIRED_FILES = ("release-proof/evidence.json",)
    module.RELEASE_ROOTS = frozenset({"release-proof"})
    make_dir(root, "rollback", 10000)
    make_dir(root, "installed", 10000)
    release = make_dir(root, "release-proof", 500)
    (release / "evidence.json").write_text("original proof")
    make_dir(root, "obsolete", 500)
    make_dir(root, "historical", 420)
    make_dir(root, "qa-last", 100)
    make_dir(root, "qa-current", 90)
    make_dir(root, "brand-new", 1)
    make_dir(root, "recent-third", 2)
    module.verify_root()
    before_hashes = module.protected_hashes()
    entries = module.inventory(72)
    by_name = {item["name"]: item["action"] for item in entries}
    assert by_name["obsolete"] == "DELETE"
    assert by_name["historical"] == "DELETE"
    assert by_name["qa-current"] == "DELETE"
    assert by_name["brand-new"] == "KEEP_LATEST"
    assert by_name["recent-third"] == "KEEP_LATEST"
    assert by_name["rollback"] == "KEEP"
    assert by_name["release-proof"] == "KEEP_RELEASE"
    assert module.apply(entries) == 4
    assert module.protected_hashes() == before_hashes
    assert not (root / "obsolete").exists()
    assert not (root / "historical").exists()
    assert not (root / "qa-last").exists()
    assert not (root / "qa-current").exists()
    assert not any(i["action"] == "DELETE" for i in module.inventory(72))


def test_missing_evidence_blocks_apply(module, root):
    """Missing release proof must veto even an empty prune operation."""
    proof = root / "release-proof/evidence.json"
    proof.unlink()
    assert module.release_missing() == ["release-proof/evidence.json"]
    try:
        module.apply(module.inventory(72))
    except RuntimeError as error:
        assert "Missing release evidence" in str(error)
    else:
        raise AssertionError("Apply accepted missing release evidence")


def refuse(operation, expected):
    """Check that invalid input is rejected before any deletion."""
    try:
        operation()
    except RuntimeError as error:
        assert expected in str(error)
    else:
        raise AssertionError(f"Expected a rejection containing {expected}")


def test_pins_and_safe_plan(module, root):
    """Reject damaged archives and a mixed unsafe deletion plan."""
    restore = make_dir(root, "still-present", 500)
    release = root / "release-proof/evidence.json"
    release.write_text("original proof")
    archive = root / "installed/test.bin"
    relative = "installed/test.bin"
    original = archive.read_bytes()
    digest = module.protected_hashes()[relative]
    module.PINNED_SHA256 = {relative: digest}
    archive.write_bytes(b"damaged archive")
    refuse(module.protected_hashes, "checksum changed")
    archive.write_bytes(original)
    archive.unlink()
    archive.symlink_to(root / "rollback/test.bin")
    refuse(module.verify_root, "Linked evidence")
    archive.unlink()
    archive.write_bytes(original)
    linked = root / "linked"
    linked.symlink_to(root / "installed", target_is_directory=True)
    refuse(lambda: module.evidence_file("linked/test.bin"), "Linked evidence")
    linked.unlink()
    module.KEEP = frozenset({"rollback"})
    refuse(module.verify_root, "outside KEEP")
    module.KEEP = frozenset({"rollback", "installed"})
    for unsafe in ("installed", "../outside", "still-present"):
        plan = [
            {"name": "still-present", "action": "DELETE"},
            {"name": unsafe, "action": "DELETE"},
        ]
        refuse(lambda: module.apply(plan), "deletion target")
        assert restore.is_dir()


def main():
    """Run the real removal code only against isolated temp fixtures."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-retention-native-") as folder:
        policy = load_policy()
        test_retention(policy, Path(folder))
        test_missing_evidence_blocks_apply(policy, Path(folder))
        test_pins_and_safe_plan(policy, Path(folder))
    logger.info("ARTIFACT_RETENTION_NATIVE=PASS protected grace latest prune")


if __name__ == "__main__":
    main()
