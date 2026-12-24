#!/usr/bin/env python3
"""Pure/offline regression for the .422 legacy release-proof gap matrix."""

import argparse
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parent


def tool():
    """Import the evidence inspector without running its CLI."""
    spec = spec_from_file_location(
        "usp422gapmatrix", ROOT / "firmware-422-release-gap-matrix.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rejected(action):
    """Require one forged, redirected or incomplete proof to be refused."""
    try:
        action()
    except (ValueError, OSError, KeyError):
        return 1
    raise AssertionError("An invalid release proof was accepted")


def matrix_cases(module):
    """Count 24 analogs and prove no analog becomes accepted release proof."""
    labels = [item[0] for item in module.ENTRIES]
    paths = {path: "a" * 64 for _, path, _ in module.ENTRIES if path}
    rows = module.make_matrix(labels, paths)
    assert len(rows) == 24
    counts = {status: sum(x["422_analog_status"] == status for x in rows)
              for status in ("CHECKED_ANALOG", "PARTIAL_422", "MISSING_422")}
    assert counts == {"CHECKED_ANALOG": 7, "PARTIAL_422": 8, "MISSING_422": 9}
    assert all(x["accepted_as_formal_422_proof"] is False for x in rows)
    path = module.ENTRIES[0][1]
    amended = dict(paths)
    amended.pop(path)
    missing = module.make_matrix(labels, amended)
    assert missing[0]["422_analog_status"] == "MISSING_422"
    forged = deepcopy(labels)
    forged[0] = "frozen/firmware.ota-v415.bin"
    count = rejected(lambda: module.make_matrix(forged, paths))
    count += rejected(lambda: module.validate_legacy(
        {"release_version": "0.115.422-dev",
         "proof_sha256": dict.fromkeys(labels, "a" * 64)}))
    return count + 3


def snapshot_cases(module, folder):
    """Refuse nonfinite/duplicate/linked snapshots and wrong root type."""
    p = folder / "input.json"
    p.write_text('{"status":"PASS"}')
    assert module.json_file(p)["status"] == "PASS"
    count = 1
    for payload in ('{"status":"PASS","status":"NO_GO"}',
                    '{"voltage":NaN}', '[]'):
        p.write_text(payload)
        count += rejected(lambda: module.json_file(p))
    p.write_text('{"status":"PASS"}')
    link = folder / "link.json"
    link.symlink_to(p)
    count += rejected(lambda: module.json_file(link))
    return count


def build_cases(module, folder):
    """Verify actual binary digest/size and refuse tampering."""
    contents = {"firmware.ota.bin": b"ota",
                "firmware.factory.bin": b"factory",
                "firmware.elf": b"elf"}
    for name, data in contents.items():
        (folder / name).write_bytes(data)
    report = {
        "version_planned": "0.115.422-dev",
        "fingerprint_matches": True,
        "source_fingerprint_before": "b" * 64,
        "source_fingerprint_after": "b" * 64,
        "copied_private_artifacts": {
            name: {"sha256": sha256(data).hexdigest(), "size": len(data)}
            for name, data in contents.items()}}
    p = folder / module.BUILD
    p.write_text(json.dumps(report))
    assert module.build_gate(folder) == "b" * 64
    count = 1
    (folder / "firmware.ota.bin").write_bytes(b"tampered")
    count += rejected(lambda: module.build_gate(folder))
    (folder / "firmware.ota.bin").write_bytes(contents["firmware.ota.bin"])
    report["source_fingerprint_after"] = "c" * 64
    p.write_text(json.dumps(report))
    count += rejected(lambda: module.build_gate(folder))
    return count


def historical_cases(module):
    """Distinguish reference 415 proof labels from 422 application."""
    labels = [x[0] for x in module.ENTRIES]
    record = {"release_version": "0.115.415-dev",
              "proof_sha256": dict.fromkeys(labels, "a" * 64)}
    assert module.validate_legacy(record) == labels
    total = 1
    for replacement in (
            {"release_version": "0.115.422-dev",
             "proof_sha256": record["proof_sha256"]},
            {"release_version": "0.115.415-dev",
             "proof_sha256": dict.fromkeys(labels[:-1], "a" * 64)}):
        total += rejected(lambda: module.validate_legacy(replacement))
    return total


def real_readonly_case(module):
    """Reinspect current 422 files without opening device or modifying QA."""
    result = module.inspect()
    assert result["status"].endswith("RELEASE_NO_GO")
    assert result["legacy_24_proof_labels"] == 24
    assert result["422_version_sealed_proofs_verified"] == 0
    assert result["may_accept_release"] is False
    assert result["may_flash_ota"] is False
    assert result["signed_private_ota_sha256"] == (
        "4d73e09c1b819e6fe7b6aee6e52ae5962f6878531253b8a2976b3f949b194d73")
    return 1


def main():
    """Run synthetic refusals and current saved-artifact read-only checks."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = tool()
    total = matrix_cases(module) + historical_cases(module)
    with TemporaryDirectory(prefix="usp422-proofs-") as directory:
        folder = Path(directory)
        total += snapshot_cases(module, folder)
        total += build_cases(module, folder)
    total += real_readonly_case(module)
    logger.info("FIRMWARE_422_RELEASE_GAP_MATRIX_NATIVE=PASS cases={} "
                "release_approved=False device_contacted=False", total)


if __name__ == "__main__":
    main()
