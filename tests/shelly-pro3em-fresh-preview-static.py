#!/usr/bin/env python3
"""Ensure .446 retains .445 identity/JSON safety and adds freshness."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel-pro3em-fresh-preview-0.115.446-dev.yaml"
CPP = ROOT / "components/usp_shelly_pro3em_fresh/shelly_pro3em_client.cpp"
HEADER = ROOT / "components/usp_shelly_pro3em_fresh/shelly_pro3em_client.h"


def verify(text: str, source: str, header: str) -> None:
    """Require disabled boot, exact RPC model and age-sensitive display."""
    for marker in (
        f'firmware_version: "{YAML.stem.partition("-preview-")[2]}"',
        "- usp_shelly_pro3em_fresh",
        "usp_shelly_pro3em_fresh:",
        'initial_value: "192.0.2.176"',
        "restore_mode: ALWAYS_OFF",
    ):
        if marker not in text:
            raise ValueError("Unqualified .446 YAML: " + marker)
    for marker in (
        '"Shelly.GetDeviceInfo"', '"EM.GetStatus?id=0"',
        '"SPEM-003CEBEU63"', "!unique_json_keys(body)",
        "sample_is_fresh(millis(), result.last_success_ms, 20000,",
        "result.reachable = false;",
        "result.channels = {};",
        "last_success_ms = next.complete ? millis() : 0;",
    ):
        if marker not in source:
            raise ValueError("Unqualified .446 C++: " + marker)
    if "uint32_t last_success_ms{0};" not in header:
        raise ValueError("Missing sample timestamp")
    if source.count("!unique_json_keys(body)") != 2:
        raise ValueError("Strict RPC key checks are incomplete")


def preserved_445() -> None:
    """Match the previous release proof without mutating prior files."""
    proof = json.loads(
        (ROOT / "artifacts/review433-pro3em-strict445-20261118/"
         "software-evidence.json").read_text())
    paths = (
        ("firmware/ukraine-status-panel-pro3em-strict-preview-0.115.445-dev.yaml",
         "source_sha256"),
        ("components/usp_shelly_pro3em_strict/shelly_pro3em_client.cpp",
         "strict_cpp_sha256"),
    )
    for name, key in paths:
        if sha256((ROOT / name).read_bytes()).hexdigest() != proof[key]:
            raise ValueError("Previous .445 source changed unexpectedly")


def negative(text: str, source: str, header: str) -> int:
    """Detect removal of mandatory identity, age and network gates."""
    mutations = (
        source.replace('"EM.GetStatus?id=0"', '"EM1.GetStatus?id=0"'),
        source.replace('"SPEM-003CEBEU63"', '"SPEM-002CEBEU50"'),
        source.replace("!unique_json_keys(body)", "false"),
        source.replace("sample_is_fresh(millis()", "always_fresh(millis()"),
    )
    for mutated in mutations:
        try:
            verify(text, mutated, header)
        except ValueError:
            continue
        raise AssertionError("Unsafe change was not detected")
    return len(mutations)


def main() -> None:
    """Run a local-only pre-release consistency check."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    text, source, header = (
        YAML.read_text(), CPP.read_text(), HEADER.read_text())
    verify(text, source, header)
    preserved_445()
    count = negative(text, source, header)
    logger.info("PRO3EM_FRESH_446_PREVIEW_STATIC=PASS "
                "negative_mutations={} prior445_preserved=1", count)


if __name__ == "__main__":
    main()
