#!/usr/bin/env python3
"""Run exact embedded .447 Pro3EM JSON parser under host UBSan."""

import argparse
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PARSER = ROOT / "tests/shelly-pro3em-firmware-parser-native.py"
COMPONENT = ROOT / "components/usp_shelly_pro3em_edge"


def main() -> None:
    """Compile extracted firmware parser from the new edge component."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    spec = importlib.util.spec_from_file_location("pro3em_parser_qa", PARSER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CPP = COMPONENT / "shelly_pro3em_client.cpp"
    module.HEADER = COMPONENT / "shelly_pro3em_client.h"
    output = module.compile_and_run()
    if "PRO3EM_ACTUAL_FIRMWARE_PARSER_NATIVE=PASS" not in output:
        raise ValueError("Embedded parser host verification failed")
    logger.info("PRO3EM_447_EDGE_EXACT_PARSER=PASS no_device=1")


if __name__ == "__main__":
    main()
