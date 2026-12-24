#!/usr/bin/env python3
"""Negative cases for source-only QR423 preserved build-tree provenance."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/firmware-423-buildtree-provenance.py"


def load_audit():
    """Load checks without invoking a build, OTA or hardware connection."""
    spec = importlib.util.spec_from_file_location("usp423buildprov", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(call):
    """Assert that altered evidence never passes."""
    try:
        call()
    except (ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Forged build evidence was accepted")


def project_cases(module):
    """Reject inaccurate target, ESP-IDF, compiler count and dependencies."""
    project = module.parse_json(module.BUILD / "project_description.json")
    sdk = module.parse_json(module.BUILD / "config/sdkconfig.json")
    db = json.loads((module.BUILD / "compile_commands.json").read_text())
    lock = (module.BUILD_ROOT / "dependencies.lock").read_text()
    module.check_project(project, db, sdk, lock)
    count = 1
    for key, value in (("project_name", "other-panel"),
                       ("target", "esp32"),
                       ("git_revision", "v5.5.5"),
                       ("project_version", "2026.10.1")):
        changed = deepcopy(project)
        changed[key] = value
        count += reject(lambda: module.check_project(changed, db, sdk, lock))
    for key in ("IDF_TARGET", "SPIRAM"):
        changed = deepcopy(sdk)
        changed[key] = "invalid"
        count += reject(lambda: module.check_project(project, db, changed, lock))
    count += reject(lambda: module.check_project(project, db[:-1], sdk, lock))
    count += reject(lambda: module.check_project(
        project, db, sdk, lock.replace("version: 9.5.0", "version: 9.4.0")))
    return count


def saved_images(module):
    """Reject forged OTA hash and source fingerprint manifest values."""
    base = module.QA
    manifest = module.parse_json(base / "QA-UNSIGNED-MANIFEST.json")
    files = {name: module.digest(path) for name, path in module.FILES}
    module.check_images(files, manifest)
    module.check_sources(manifest, files)
    count = 2
    bad = deepcopy(manifest)
    bad["artifacts"]["firmware.ota.bin"]["sha256"] = "0" * 64
    count += reject(lambda: module.check_images(files, bad))
    bad = deepcopy(manifest)
    bad["artifacts"]["firmware.elf"]["bytes"] += 1
    count += reject(lambda: module.check_images(files, bad))
    bad = deepcopy(manifest)
    bad["source_yaml_sha256"] = "f" * 64
    count += reject(lambda: module.check_sources(bad, files))
    bad = deepcopy(files)
    bad["build/config/sdkconfig.json"]["sha256"] = "1" * 64
    return count + reject(lambda: module.check_sources(manifest, bad))


def input_cases(module, folder):
    """Reject missing, symlinked and invalid metadata files."""
    real = folder / "real.json"
    real.write_text('{"ready":true}')
    assert module.parse_json(real)["ready"] is True
    count = 1
    real.write_text("[]")
    count += reject(lambda: module.parse_json(real))
    real.write_text('{"ready":true}')
    link = folder / "alias.json"
    link.symlink_to(real)
    count += reject(lambda: module.digest(link))
    count += reject(lambda: module.parse_json(link))
    return count


def main():
    """Run bounded native negative checks with ordinary --help."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_audit()
    result = module.inspect()
    assert result["independent_rebuild_executed"] is False
    assert result["formally_release_approved"] is False
    count = 1 + project_cases(module) + saved_images(module)
    with TemporaryDirectory(prefix="usp423-build-provenance-") as name:
        count += input_cases(module, Path(name))
    logger.info("QR423_BUILD_PROVENANCE_NATIVE=PASS cases={} "
                "ota=0 build=0 device_contact=False", count)


if __name__ == "__main__":
    main()
