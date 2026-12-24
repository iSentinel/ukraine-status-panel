#!/usr/bin/env python3
"""Audit the isolated .444 three-phase preview, without flashing the ESP32."""

import argparse
from hashlib import sha256
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "firmware/ukraine-status-panel-pro3em-preview-0.115.444-dev.yaml"
HEADER = ROOT / "components/usp_shelly_pro3em/shelly_pro3em_client.h"
IMPL = ROOT / "components/usp_shelly_pro3em/shelly_pro3em_client.cpp"
OLD = ROOT / "firmware/.r43315-weather-room-source-0.115.443-dev.yaml"


def verify_component(source: str, header: str) -> None:
    """Keep exact owner model and a single atomic three-phase status."""
    required = (
        "SPEM-003CEBEU63", '"Shelly.GetDeviceInfo"',
        '"EM.GetStatus?id=0"', "parse_three_phase(",
        "model_verified = info && verified_identity(body)",
        "parse_three_phase(body, &next.channels)",
        "std::array<EmPhase, 3>", "config.method = HTTP_METHOD_GET;",
        "config.disable_auto_redirect = true;",
    )
    for marker in required:
        if marker not in (source + header):
            raise ValueError("Missing Pro3EM source contract: " + marker)
    if "EM1.GetStatus" in source or "HTTP_METHOD_POST" in source:
        raise ValueError("Unsupported/unsafe retired EM1 transport")
    if "next.complete = first && second" in source:
        raise ValueError("Retired two-channel completion detected")


def verify_yaml(text: str) -> None:
    """Keep the candidate isolated from production and legacy device IP."""
    expected = (
        f'firmware_version: "{PREVIEW.stem.partition("-preview-")[2]}"',
        "- usp_shelly_pro3em", "usp_shelly_pro3em:",
        'initial_value: "192.0.2.176"',
        'initial_option: "L1"', '      - "L3"',
        'id: web_shelly_ch2_voltage',
        'id: web_shelly_ch2_frequency',
    )
    for marker in expected:
        if marker not in text:
            raise ValueError("Missing 3phase preview marker: " + marker)
    if 'initial_value: "192.0.2.179"' in text:
        raise ValueError("Retired EM-50 host present in new source")
    if "usp_shelly_em:" in text or "Shelly Pro EM-50" in text:
        raise ValueError("Old EM1 component retained in preview")


def negative_cases(source: str, header: str, yaml: str) -> int:
    """Reject test mutations before they can enter the release pipeline."""
    mutations = (
        (source.replace('"EM.GetStatus?id=0"',
                        '"EM1.GetStatus?id=0"'), header),
        (source.replace('"SPEM-003CEBEU63"',
                        '"SPEM-002CEBEU50"'), header),
        (source.replace("config.method = HTTP_METHOD_GET;",
                        "config.method = HTTP_METHOD_POST;"), header),
    )
    for changed_source, unchanged_header in mutations:
        try:
            verify_component(changed_source, unchanged_header)
        except ValueError:
            pass
        else:
            raise AssertionError("Unsafe Pro3EM C++ mutation accepted")
    bad_yaml = yaml.replace(
        'initial_value: "192.0.2.176"',
        'initial_value: "192.0.2.179"')
    try:
        verify_yaml(bad_yaml)
    except ValueError:
        return 4
    raise AssertionError("Retired IP mutation accepted")


def main() -> None:
    """Check current disk source hashes and fail closed on unsafe rollout."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    text, source, header = (
        PREVIEW.read_text(), IMPL.read_text(), HEADER.read_text())
    verify_yaml(text)
    verify_component(source, header)
    old_digest = sha256(OLD.read_bytes()).hexdigest()
    if old_digest != (
            "c59cc93370750724019b8ccec83f9edba91da07cc2b6a2c25b3748899b34c741"):
        raise ValueError("Existing .443 baseline unexpectedly changed")
    mutations = negative_cases(source, header, text)
    logger.info("SHELLY_PRO3EM_FIRMWARE_PREVIEW_STATIC=PASS "
                "negative_mutations={} old443_unchanged=True ota=0",
                mutations)


if __name__ == "__main__":
    main()
