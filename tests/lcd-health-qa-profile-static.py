#!/usr/bin/env python3
"""Guard the isolated LCD health QA firmware profile without flashing."""

import argparse
import hashlib
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / "firmware/ukraine-status-panel-lcd-health-stage-qa.yaml"
SOURCE = ROOT / "prototypes/lcd-next/esp_component/lvgl"
BUILD = ROOT / "firmware/.esphome/build/usp-panel-lcd-health-qa"
OLD_BIN = (ROOT / "firmware/.esphome/build/usp-panel-shelly-qa/"
           "build/firmware.ota.bin")
OLD_SHA = "f3ab352f57bde6a8205a49c601e09867ce9089b2025b509cab07b1527340f495"


def digest(path):
    """Return SHA256 for an existing, regular, non-symlink file."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or unsafe QA file: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_source():
    """Require a separate, disabled QA configuration and LVGL hook."""
    text = QA.read_text()
    source_h = (SOURCE / "lvgl_esphome.h").read_text()
    source_cpp = (SOURCE / "lvgl_esphome.cpp").read_text()
    checks = (
        'device_name: "usp-panel-lcd-health-qa"' in text,
        "enabled: false" in text,
        "host_confirmed: false" in text,
        "components:\n      - lvgl" in text,
        source_h.count("RefreshHealthCounters refresh_health_") == 1,
        source_cpp.count("refresh_health_.observe(sample)") == 1,
        (SOURCE / "refresh_health_stage.h").is_file(),
    )
    if not all(checks):
        raise ValueError("Disabled LCD health QA source contract changed")


def validate_mains_headers(build_root):
    """Reject cached firmware with outdated source-level color ranges."""
    staged = (ROOT / "prototypes/shelly-multimodel/esp_component/"
              "usp_shelly_next/usp_mains_header.h")
    current = ROOT / "firmware/include/usp_mains_header.h"
    if digest(staged) != digest(current):
        raise ValueError("Future Shelly source color bands drifted")
    targets = (
        build_root / "src/usp_mains_header.h",
        build_root / "src/esphome/components/usp_shelly_next/"
        "usp_mains_header.h",
    )
    for path in targets:
        if digest(path) != digest(current):
            raise ValueError(f"STALE_QA_MAINS_HEADER: {path}")


def validate_image_recency(image, dependencies):
    """Reject linked binaries older than generated code or QA inputs."""
    if not image.is_file() or image.is_symlink():
        raise ValueError("Missing or unsafe QA binary")
    compiled_at = image.stat().st_mtime_ns
    for path in dependencies:
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Missing or unsafe build input: {path}")
        if compiled_at <= path.stat().st_mtime_ns:
            raise ValueError(f"STALE_QA_IMAGE_PREDATES_SOURCE: {path}")


def validate_generated():
    """Verify a completed QA build truly contains the custom LVGL."""
    generated = BUILD / "src/esphome/components/lvgl"
    for name in ("lvgl_esphome.cpp", "lvgl_esphome.h",
                 "refresh_health_stage.h"):
        if digest(generated / name) != digest(SOURCE / name):
            raise ValueError(f"Generated QA LVGL drift: {name}")
    validate_mains_headers(BUILD)
    main = (BUILD / "src/main.cpp").read_text()
    if ("shelly_next_stage->set_enabled(false)" not in main or
            "shelly_next_stage->set_host_confirmed(false)" not in main):
        raise ValueError("Future Shelly worker unexpectedly enabled")
    image = BUILD / "build/firmware.ota.bin"
    if image.read_bytes()[:1] != b"\xe9":
        raise ValueError("No ESP32 firmware image header")
    if not (BUILD / "build/firmware.elf").is_file():
        raise ValueError("Full QA firmware was not linked")
    dependencies = (
        QA, ROOT / "firmware/ukraine-status-panel.yaml",
        ROOT / "firmware/include/usp_mains_header.h",
        SOURCE / "lvgl_esphome.cpp",
        SOURCE / "lvgl_esphome.h",
        SOURCE / "refresh_health_stage.h",
        BUILD / "src/main.cpp",
        BUILD / "src/usp_mains_header.h",
        BUILD / "src/esphome/components/usp_shelly_next/"
        "usp_mains_header.h",
        generated / "lvgl_esphome.cpp",
        generated / "lvgl_esphome.h",
        generated / "refresh_health_stage.h",
    )
    validate_image_recency(image, dependencies)
    if digest(OLD_BIN) != OLD_SHA or digest(image) == OLD_SHA:
        raise ValueError("Old QA artifact replaced or wrong image selected")
    logger.info("LCD_HEALTH_FULL_QA_IMAGE=PASS sha256={} bytes={}",
                digest(image), image.stat().st_size)


def main():
    """Use --require-image only when the full local QA build exists."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-image", action="store_true",
                        help="Require linked QA image and generated-source parity")
    args = parser.parse_args()
    validate_source()
    if args.require_image:
        validate_generated()
    logger.info("LCD_HEALTH_QA_PROFILE=PASS image_required={} no_device",
                args.require_image)


if __name__ == "__main__":
    main()
