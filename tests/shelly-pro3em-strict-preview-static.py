#!/usr/bin/env python3
"""Audit isolated .445 strict Pro3EM source and preserved .444 history."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel-pro3em-strict-preview-0.115.445-dev.yaml"
CPP = ROOT / "components/usp_shelly_pro3em_strict/shelly_pro3em_client.cpp"
HISTORY = ROOT / "artifacts/review433-pro3em-preview444-20261118/preview444-software-evidence.json"


def strict_source(text: str, source: str) -> None:
    """Verify new component, duplicated-key checks and disabled startup."""
    for item in (
        f'firmware_version: "{YAML.stem.partition("-preview-")[2]}"',
        '- usp_shelly_pro3em_strict', 'usp_shelly_pro3em_strict:',
        'initial_value: "192.0.2.176"',
        'restore_mode: ALWAYS_OFF', '      - "L3"',
    ):
        if item not in text:
            raise ValueError("Strict preview YAML missing " + item)
    for item in (
        '"Shelly.GetDeviceInfo"', '"EM.GetStatus?id=0"',
        'SPEM-003CEBEU63', 'unique_json_keys(body)',
        'config.method = HTTP_METHOD_GET;',
        'std::array<EmPhase, 3>',
    ):
        if item not in source:
            raise ValueError("Strict Pro3EM C++ missing " + item)
    if source.count('!unique_json_keys(body)') != 2:
        raise ValueError("Not all RPC responses are duplicate-key checked")
    if 'EM1.GetStatus' in source or 'HTTP_METHOD_POST' in source:
        raise ValueError("Legacy or unsafe RPC operation returned")


def previous_444_untouched() -> None:
    """Require cryptographic match to prior successful .444 build record."""
    report = json.loads(HISTORY.read_text())
    paths = (
        ("firmware/ukraine-status-panel-pro3em-preview-0.115.444-dev.yaml",
         "source_sha256"),
        ("components/usp_shelly_pro3em/shelly_pro3em_client.cpp",
         "pro3em_cpp_sha256"),
    )
    for name, key in paths:
        actual = sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != report[key]:
            raise ValueError("Historic .444 source was changed: " + name)


def mutation_tests(text: str, source: str) -> int:
    """Prove release checks detect wrong model, RPC or guard."""
    bad = (
        source.replace('"EM.GetStatus?id=0"', '"EM1.GetStatus?id=0"'),
        source.replace('SPEM-003CEBEU63', 'SPEM-002CEBEU50'),
        source.replace('config.method = HTTP_METHOD_GET;',
                       'config.method = HTTP_METHOD_POST;'),
        source.replace('!unique_json_keys(body)', 'false'),
    )
    for changed in bad:
        try:
            strict_source(text, changed)
        except ValueError:
            continue
        raise AssertionError("Unsafe preview mutation not detected")
    return len(bad)


def main() -> None:
    """Run read-only checks without interacting with panel or Shelly."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source, text = CPP.read_text(), YAML.read_text()
    strict_source(text, source)
    previous_444_untouched()
    count = mutation_tests(text, source)
    logger.info("PRO3EM_STRICT_445_PREVIEW_STATIC=PASS negatives={} "
                "previous444_unchanged=1 ota=0", count)


if __name__ == "__main__":
    main()
