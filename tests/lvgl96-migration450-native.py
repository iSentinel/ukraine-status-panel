#!/usr/bin/env python3
"""Validate pinned LVGL 9.6 sources, images and fail-closed release status."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/esphome-2026.11.0-lvgl96-preview450-20261119"
OLD = ROOT / "components/lvgl"
NEW = ROOT / "migrations/esphome-2026.11.0/components/lvgl"


def require(condition: bool, message: str) -> None:
    """Fail closed if a release safety or source invariant is broken."""
    if not condition:
        raise ValueError(message)


def check_lvgl_source() -> int:
    """Prove that only the version and draw-unit configuration changed."""
    source = (OLD / "__init__.py").read_text()
    expected = source.replace('LVGL_VERSION = "9.5.0"',
                              'LVGL_VERSION = "9.6.0"')
    marker = '    df.add_define("LV_USE_DRAW_SW", "1")'
    expected = expected.replace(
        marker, marker + '\n'
        '    df.add_define("LV_DRAW_SW_DRAW_UNIT_CNT", "1")')
    require((NEW / "__init__.py").read_text() == expected,
            "Custom LVGL Python code was unexpectedly modified")
    count = 0
    for path in NEW.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(NEW)
        if relative.name != "__init__.py" or relative.parent != Path("."):
            require(path.read_bytes() == (OLD / relative).read_bytes(),
                    f"Custom DMA/widget source changed: {relative}")
        count += 1
    require(count == 67, "LVGL source inventory drift")
    return count


def check_safety(data: dict) -> None:
    """Require compiler success without granting physical deployment."""
    require(data["status"] == "FULL_BUILD_PASS_PHYSICAL_RELEASE_NO_GO",
            "The build was not frozen with a physical release blocker")
    require(data["lvgl_version"] == "9.6.0", "LVGL not upgraded")
    require(data["esphome_version"] == "2026.11.0", "ESPHome version drift")
    require(data["hardware_release_go"] is False, "Invalid release permission")
    require(data["owner_approved"] is False, "Owner Approval was forged")
    require(data["ota_attempts"] == 0, "Unapproved OTA attempt recorded")
    require(data["device_builder_switched"] is False,
            "Device Builder changed without authorization")


def check_pins(data: dict) -> int:
    """Verify exact candidate, migration files and read-only image copies."""
    yaml = ROOT / ("firmware/ukraine-status-panel-pro3em-warning-"
                   "lvgl96-preview-0.115.450-dev.yaml")
    require(sha256(yaml.read_bytes()).hexdigest() == data["config_sha256"],
            "Candidate YAML changed after compile")
    for name, digest in data["file_pins"].items():
        require(sha256((ROOT / name).read_bytes()).hexdigest() == digest,
                f"Compile source hash drift: {name}")
    for image in data["images"].values():
        path = ROOT / image["path"]
        require(path.stat().st_size == image["size_bytes"],
                "Frozen image size changed")
        require(sha256(path.read_bytes()).hexdigest() == image["sha256"],
                "Frozen image digest changed")
    return len(data["file_pins"]) + len(data["images"])


def check_mutations(data: dict) -> int:
    """Reject forged owner approval and tampered firmware digests."""
    bad_status = dict(data, owner_approved=True)
    try:
        check_safety(bad_status)
    except ValueError:
        pass
    else:
        raise AssertionError("Mutation passed: fake owner approval")
    bad_images = {key: dict(image) for key, image in data["images"].items()}
    bad_images["ota.bin"]["sha256"] = "0" * 64
    try:
        check_pins(dict(data, images=bad_images))
    except ValueError:
        pass
    else:
        raise AssertionError("Mutation passed: altered OTA digest")
    return 2


def main() -> None:
    """Run host-only software checks; never contact the physical panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    data = json.loads((BASE / "frozen-450/build-evidence.json").read_text())
    check_safety(data)
    source_count = check_lvgl_source()
    pinned = check_pins(data)
    negatives = check_mutations(data)
    logger.info(
        "LVGL96_MIGRATION450_NATIVE=PASS lvgl_files={} source_and_image_pins={} "
        "mutations_rejected={} ota=0 release=NO_GO",
        source_count, pinned, negatives)


if __name__ == "__main__":
    main()
