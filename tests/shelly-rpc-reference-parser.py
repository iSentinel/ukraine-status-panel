#!/usr/bin/env python3
"""Reference-only Shelly EM/EM1 payload parser; does not contact hardware."""

from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path

from loguru import logger


PHASES = ("a", "b", "c")


def valid_number(value):
    """Reject booleans, text, missing data, NaN and infinity."""
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def parse_voltage(payload, profile, phase=None, channel=None, component=0):
    """Read strictly selected phase or EM1 channel from one RPC response."""
    if not isinstance(payload, dict):
        raise ValueError("Response must be an object")
    expected = component if profile == "triphase" else channel
    if (type(expected) is not int or type(payload.get("id")) is not int
            or payload["id"] != expected):
        raise ValueError("Unexpected RPC component id")
    if profile == "triphase":
        if component != 0:
            raise ValueError("Unexpected EM component")
        if phase not in PHASES or channel is not None:
            raise ValueError("Explicit phase a/b/c is required")
        name, errors = f"{phase}_voltage", f"{phase}_errors"
    elif profile == "em1":
        if phase is not None or channel not in (0, 1, 2):
            raise ValueError("Explicit EM1 channel is required")
        name, errors = "voltage", "errors"
    else:
        raise ValueError("Unsupported profile")
    value = payload.get(name)
    if not valid_number(value) or value <= 0:
        raise ValueError(f"Invalid {name} measurement")
    global_errors = payload.get("errors", [])
    if not isinstance(global_errors, list) or global_errors:
        raise ValueError("Global meter errors")
    flags = payload.get(errors, [])
    if not isinstance(flags, list) or flags:
        raise ValueError("Meter reported errors or invalid flags")
    return float(value)


def arguments():
    """Require an explicit RPC profile and component selector."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", choices=("em1", "triphase"),
                        required=True)
    parser.add_argument("--phase", choices=PHASES)
    parser.add_argument("--channel", type=int)
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error("Input must be an existing JSON file")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new and parent directory must exist")
    return args


def strict_saved_rpc(path):
    """Decode one bounded, pinned, unambiguous saved reference RPC."""
    spec = spec_from_file_location(
        "usp_reference_rpc_input",
        Path(__file__).with_name("lcd-session-compare.py"))
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    payload = reader.read_source(path, maximum=65536)
    reader.check_json_depth(payload)
    data = json.loads(payload, object_pairs_hook=reader.unique_object,
                      parse_constant=reader.reject_constant,
                      parse_float=reader.strict_float)
    if type(data) is not dict:
        raise ValueError("Reference RPC must be one JSON object")
    return data, sha256(payload).hexdigest()


def main():
    """Save reference parsing evidence, never release acceptance."""
    args = arguments()
    try:
        payload, input_sha256 = strict_saved_rpc(args.input)
        voltage = parse_voltage(payload, args.profile,
                                args.phase, args.channel)
    except (ValueError, TypeError, OSError, RecursionError) as error:
        logger.error("SHELLY_RPC_REFERENCE=FAIL {}", error)
        raise SystemExit(2) from None
    result = {
        "status": "PASS_REFERENCE_ONLY_NOT_FIRMWARE_SUPPORT",
        "profile": args.profile, "phase": args.phase,
        "channel": args.channel, "voltage": voltage,
        "expected_header": f"{voltage:.0f}V",
        "device_contacted": False, "production_code_modified": False,
        "physical_model_accepted": False,
        "input_sha256": input_sha256,
        "strict_saved_json_verified": True,
    }
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
    logger.info("SHELLY_RPC_REFERENCE=PASS profile={} value={}",
                args.profile, voltage)


if __name__ == "__main__":
    main()
