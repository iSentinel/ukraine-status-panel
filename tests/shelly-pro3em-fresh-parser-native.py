#!/usr/bin/env python3
"""Verify the exact embedded .446 parser under host UBSan."""

import argparse
import importlib.util
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PARSER = ROOT / "tests/shelly-pro3em-firmware-parser-native.py"
FRESH = ROOT / "components/usp_shelly_pro3em_fresh"


def main() -> None:
    """Use the existing exact-source harness with the new component."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    spec = importlib.util.spec_from_file_location("strict_parser_qa", PARSER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CPP = FRESH / "shelly_pro3em_client.cpp"
    module.HEADER = FRESH / "shelly_pro3em_client.h"
    text = module.compile_and_run()
    if "PRO3EM_ACTUAL_FIRMWARE_PARSER_NATIVE=PASS" not in text:
        raise ValueError("The actual .446 source parser did not pass")
    logger.info("PRO3EM_FRESH_446_EXACT_PARSER=PASS "
                "source_extracted=True ota=0")


if __name__ == "__main__":
    main()
