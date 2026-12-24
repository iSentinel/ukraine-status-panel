#!/usr/bin/env python3
"""Fail closed on wrong image SHA, wrong version and forged firmware evidence."""

import argparse
import importlib.util
import json
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts/outage-redraw-433-20261117/frozen-433/build-evidence.json"
IDENTITY = ROOT / "artifacts/outage-redraw-433-20261117/ota-433/post-identity-2.json"


def load_validator():
    """Import actual verifier without invoking its CLI or rewriting proof files."""
    path = ROOT / "scripts/review433-image-proof.py"
    spec = importlib.util.spec_from_file_location("r433_image_proof", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def must_reject(action):
    """Fail if an invalid image or archived report passes validation."""
    try:
        action()
    except (ValueError, OSError, KeyError, TypeError):
        return
    raise AssertionError("Corrupt release evidence was accepted")


def validate_original(module):
    """Pin both real build output roles and the saved device version."""
    evidence = json.loads(EVIDENCE.read_text())
    digest = sha256(EVIDENCE.read_bytes()).hexdigest()
    for role, name in module.ROLES.items():
        claim = evidence["images"][name]["sha256"]
        result = module.inspect(EVIDENCE, role, "0.115.433-dev",
                                claim, digest, IDENTITY)
        assert result["status"] == "PASS_BUILD_IMAGE_ONLY"
        assert not result["installed_flash_sha256_measured"]
        assert not result["release_go"] and result["ota_attempts"] == 0
    return digest, evidence


def mutate_copy(module, folder, evidence, identity, changed):
    """Check the changed pair of source evidence and claimed SHA together."""
    path = folder / "build-evidence.json"
    path.write_text(json.dumps(evidence))
    digest = sha256(path.read_bytes()).hexdigest()
    expected = evidence["images"]["firmware.ota.bin"]["sha256"]
    if changed:
        expected = "f" * 64
    return module.inspect(path, "ota", "0.115.433-dev",
                          expected, digest, identity)


def negative_cases(module, original):
    """Prove all materially distinct corruptions are rejected."""
    with TemporaryDirectory(prefix="r433-image-proof-") as tmp:
        folder = Path(tmp)
        shutil.copy(EVIDENCE.parent / "firmware.ota.bin", folder)
        shutil.copy(EVIDENCE.parent / "firmware.factory.bin", folder)
        identity = folder / "identity.json"
        shutil.copy(IDENTITY, identity)
        evidence = json.loads(json.dumps(original))
        must_reject(lambda: mutate_copy(module, folder, evidence, identity, True))
        actual_sha = original["images"]["firmware.ota.bin"]["sha256"]
        evidence_sha = sha256(EVIDENCE.read_bytes()).hexdigest()
        must_reject(lambda: module.inspect(
            EVIDENCE, "ota", "0.115.432-dev", actual_sha, evidence_sha))
        evidence["images"]["firmware.ota.bin"]["sha256"] = "f" * 64
        must_reject(lambda: mutate_copy(module, folder, evidence, identity, False))
        evidence["images"]["firmware.ota.bin"]["sha256"] = \
            original["images"]["firmware.ota.bin"]["sha256"]
        evidence["images"]["firmware.ota.bin"]["bytes"] += 1
        must_reject(lambda: mutate_copy(module, folder, evidence, identity, False))
        evidence["images"]["firmware.ota.bin"]["bytes"] -= 1
        identity.write_text('{"version":"0.115.432-dev","name":"ukraine-status-panel","build":"x"}')
        must_reject(lambda: mutate_copy(module, folder, evidence, identity, False))
        identity.write_text("{broken")
        must_reject(lambda: mutate_copy(module, folder, evidence, identity, False))
        return 6


def image_mutation_cases(module, original):
    """Reject image corruption, swapped roles and invalid build evidence."""
    with TemporaryDirectory(prefix="r433-image-mutations-") as tmp:
        folder = Path(tmp)
        evidence = folder / "build-evidence.json"
        evidence.write_text(json.dumps(original))
        image = folder / "firmware.ota.bin"
        shutil.copy(EVIDENCE.parent / image.name, image)
        claim = original["images"]["firmware.ota.bin"]["sha256"]

        def inspect_local():
            digest = sha256(evidence.read_bytes()).hexdigest()
            return module.inspect(evidence, "ota", "0.115.433-dev", claim, digest)

        with image.open("ab") as output:
            output.write(b"changed")
        must_reject(inspect_local)
        shutil.copy(EVIDENCE.parent / image.name, image)
        evidence.write_text("{bad")
        must_reject(inspect_local)
        modified = json.loads(json.dumps(original))
        del modified["images"]["firmware.ota.bin"]
        evidence.write_text(json.dumps(modified))
        must_reject(inspect_local)
        evidence.write_text(json.dumps(original))
        image.unlink()
        must_reject(inspect_local)
        shutil.copy(EVIDENCE.parent / image.name, image)
        evidence_sha = sha256(EVIDENCE.read_bytes()).hexdigest()
        must_reject(lambda: module.inspect(
            EVIDENCE, "factory", "0.115.433-dev", claim, evidence_sha))
        return 5


def main():
    """No device access, firmware build, signing or OTA permitted."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_validator()
    _, evidence = validate_original(module)
    count = negative_cases(module, evidence) + image_mutation_cases(module, evidence)
    logger.info("R433_IMAGE_PROOF_NATIVE=PASS roles=2 negative={} flash_attested=0",
                count)


if __name__ == "__main__":
    main()
