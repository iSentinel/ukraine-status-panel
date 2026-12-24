#!/usr/bin/env python3
"""Verify frozen full .459 image and refuse premature physical/owner release."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/r43310-deterministic-web459-20261120"
FROZEN = BASE / "frozen-459"
MANIFEST = FROZEN / "build-evidence.json"
MANIFEST_SHA = "38e66b1a39d320cea348f8261151fdf806ccf1d85e90d670fb9145ac3522bc97"
PRIOR = ROOT / ("artifacts/review433-r43312-room-palette458-20261120/"
                "frozen-458/build-evidence-v2.json")
PRIOR_SHA = "b877cd025f71f828069b283515fcb10f54346dc0c7983cdef7953a11ce092c7a"
OLD_MAIN = ROOT / ("firmware/.esphome/.esphome/build/"
                   "usp-room-palette-pilot-preview-0-115-458/src/main.cpp")
CURRENT = ROOT / ("firmware/.esphome/.esphome/build/"
                  "usp-web-repro-preview-0-115-459/src/main.cpp")
IMAGES = {
    "firmware.ota.bin": "7f3d5999d484d773ea761118546bb1e8a4c875a2351c1b80bc734774ccd6a33c",
    "firmware.factory.bin": "69afe059d7e7547ac61d2f48a83f6789e8989dac9932681448bf7bb3c66f1a88",
    "firmware.elf": "46b136bf2dc485f7e4d2d0b3e2967427393640dfbe0d64bbd5504bd09213dbc1",
    "compile_commands.json": "d67b5a97793dfdeac463b97d768fd13504257da1db989a71c94652e1993df627",
}


def digest(path: Path) -> str:
    """Hash real source and image bytes rather than trusting manifest claims."""
    checksum = sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(part)
    return checksum.hexdigest()


def read() -> dict:
    """Require the exact SHA and parent immutable manifest."""
    if digest(MANIFEST) != MANIFEST_SHA or digest(PRIOR) != PRIOR_SHA:
        raise ValueError("Full .459 manifest or original .458 evidence changed")
    return json.loads(MANIFEST.read_text())


def contract(report: dict) -> None:
    """Never elevate software compilation to release or fabricated approval."""
    if report["candidate"] != "0.115.459-dev":
        raise ValueError("Wrong exact frozen candidate")
    if (report["previous458_manifest_sha256"] != PRIOR_SHA
            or report["inherited_source_pins"] != 629
            or len(report["new_source_pins"]) != 10
            or report["total_source_closure"] != 639):
        raise ValueError("Source provenance closure incomplete")
    if (report["generated_main_sha256"] !=
            "cf4c095d4adb892bc9a22f8c192c2fc5eb8b200a9daa482ca031fa90855cef1a"):
        raise ValueError("Compiled .459 source did not match reproducible main")
    if not report["codegen_cross_seed_equal"]:
        raise ValueError("Missing independent source generation agreement")
    for name in ("qr423_original_graph_recovered", "lcd_gt911_sht45_ct_accepted",
                 "owner_approval_exact459_ota", "release_go",
                 "binary_reproducibility_proven"):
        if report[name]:
            raise ValueError("Premature hardware, provenance or approval claim")
    if report["ota_attempts"] != 0 or report["device_writes"] != 0:
        raise ValueError("Unexpected production device writes")
    if report["physical_panel_version_last_read"] != "0.115.441-dev":
        raise ValueError("Wrong known installed physical version")
    for name, checksum in IMAGES.items():
        if report["images"][name]["sha256"] != checksum:
            raise ValueError("Wrong exact firmware SHA: " + name)


def closure(report: dict) -> None:
    """Verify inherited 629 pins and all 10 new .459 source inputs."""
    older = json.loads(PRIOR.read_text())["source_pins"]
    if len(older) != report["inherited_source_pins"]:
        raise ValueError("Original source list changed")
    for name, expected in older.items():
        source = OLD_MAIN if name == "generated/src/main.cpp" else ROOT / name
        if digest(source) != expected:
            raise ValueError("Historical source SHA drifted: " + name)
    for name, expected in report["new_source_pins"].items():
        if digest(ROOT / name) != expected:
            raise ValueError("Current .459 source SHA drifted: " + name)
    if digest(CURRENT) != report["generated_main_sha256"]:
        raise ValueError("Current compiled main changed after source agreement")


def compiled_graph(report: dict) -> int:
    """Check frozen images and independent 1629-unit compiler database."""
    for name, expected in IMAGES.items():
        path = FROZEN / name
        if digest(path) != expected:
            raise ValueError("Frozen image bytes changed: " + name)
        if path.stat().st_size != report["images"][name]["bytes"]:
            raise ValueError("Frozen image size mismatch: " + name)
    database = json.loads((FROZEN / "compile_commands.json").read_text())
    if len(database) != 1629:
        raise ValueError("Unexpected independent .459 compiler unit count")
    for path in ("main.cpp", "web_server/web_server.cpp",
                 "usp_outage/outage_client.cpp"):
        if sum(row["file"].endswith("/" + path) for row in database) != 1:
            raise ValueError("Missing target Xtensa C++ unit: " + path)
    return len(database)


def esp32_image() -> None:
    """Check OTA target header, ESP32-S3 checksum and validation hash."""
    result = subprocess.run(
        ["/opt/esphome-2026.11.0/bin/python", "-m", "esptool",
         "image-info", str(FROZEN / "firmware.ota.bin")],
        capture_output=True, text=True, timeout=35)
    output = result.stdout + result.stderr
    if (result.returncode or "Detected image type: ESP32-S3" not in output
            or "Flash size: 16MB" not in output
            or "Checksum:" not in output or "Validation hash:" not in output
            or output.count("(valid)") < 2):
        raise ValueError("ESP32-S3 OTA image header/hash invalid")


def mutations(report: dict) -> int:
    """Reject twelve forged approvals, binaries and ancestry fields."""
    fake_values = (
        ("candidate", "0.115.458-dev"),
        ("qr423_original_graph_recovered", True),
        ("owner_approval_exact459_ota", True),
        ("lcd_gt911_sht45_ct_accepted", True),
        ("release_go", True),
        ("binary_reproducibility_proven", True),
        ("ota_attempts", 1),
        ("device_writes", 1),
        ("inherited_source_pins", 628),
        ("total_source_closure", 638),
        ("generated_main_sha256", "0" * 64),
        ("codegen_cross_seed_equal", False),
    )
    rejected = 0
    for key, value in fake_values:
        modified = deepcopy(report)
        modified[key] = value
        try:
            contract(modified)
        except ValueError:
            rejected += 1
    return rejected


def main() -> None:
    """Emit optional read-only release receipt; never flash or reconfigure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and (args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Receipt must be a new file in an existing directory")
    report = read()
    contract(report)
    closure(report)
    records = compiled_graph(report)
    esp32_image()
    if mutations(report) != 12:
        raise ValueError("Full .459 image release mutations not rejected")
    result = {
        "status": "FROZEN459_BINARY_AND_CLOSURE_PASS_PHYSICAL_RELEASE_NO_GO",
        "manifest_sha256": MANIFEST_SHA,
        "closure_pins": 639,
        "frozen_images": 4,
        "compiler_units": records,
        "esp32s3_checksum_valid": True,
        "cross_seed_main_reproducible": True,
        "binary_reproducible": False,
        "negative_mutations": 12,
        "qr423_original_provenance": False,
        "physical_owner_approval": False,
        "ota_attempts": 0,
        "release_go": False,
    }
    if args.output:
        with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                              os.O_WRONLY, 0o600), "w") as file:
            json.dump(result, file, indent=2)
            file.write("\n")
    logger.info("R43310_FROZEN459=PASS pins=639 images=4 graph=1629 "
                "mutations=12 physical_release=NO_GO ota=0")


if __name__ == "__main__":
    main()
