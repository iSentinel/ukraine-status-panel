#!/usr/bin/env python3
"""Audit current Shelly firmware RPC coverage without changing the source."""

import argparse
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def arguments():
    """Select a source file and a new report path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=(
        ROOT / "components/usp_shelly_em/shelly_em_client.cpp"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.source.is_file():
        parser.error("Source file not found")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be a new file in an existing directory")
    return args


def audit_source(code):
    """Identify implemented request paths, not hardware compatibility."""
    em1 = "/rpc/EM1.GetStatus?id=" in code
    triphase = "/rpc/EM.GetStatus?id=" in code
    phase_fields = all(key in code for key in (
        "a_voltage", "b_voltage", "c_voltage"))
    return {
        "status": ("CURRENT_SOURCE_EM1_ONLY" if em1 and not triphase
                   else "REVIEW_REQUIRED"),
        "em1_get_status_found": em1,
        "em_get_status_found": triphase,
        "triphase_voltage_field_support_found": phase_fields,
        "em50_physical_acceptance": "PASS_SEPARATE_LIVE_EVIDENCE",
        "pro3em_triphase_acceptance": "NOT_PERFORMED",
        "pro3em_3ct63_acceptance": "NOT_PERFORMED",
        "source_string_presence_does_not_prove_full_support": True,
        "device_contacted": False,
        "ota_performed": False,
    }


def main():
    """Save a source-only compatibility-gap report."""
    args = arguments()
    report = audit_source(args.source.read_text())
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    logger.info("SHELLY_SOURCE_MODEL_AUDIT={} em1={} triphase={}",
                report["status"], report["em1_get_status_found"],
                report["em_get_status_found"])


if __name__ == "__main__":
    main()
