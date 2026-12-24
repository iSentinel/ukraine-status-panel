#!/usr/bin/env python3
"""Validate read-only online Mains evidence without accepting firmware."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
import os
from pathlib import Path

from loguru import logger


def arguments():
    """Parse evidence paths and the expected installed firmware version."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel-json", type=Path, required=True)
    parser.add_argument("--shelly-json", type=Path, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def strict_reader():
    """Reuse the pinned nofollow, bounded saved-evidence reader."""
    spec = spec_from_file_location(
        "usp_mains_secure_reader",
        Path(__file__).with_name("lcd-session-compare.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path, reader):
    """Decode one bounded unambiguous JSON object from pinned bytes."""
    payload = reader.read_source(path, maximum=131072)
    reader.check_json_depth(payload)
    try:
        value = json.loads(
            payload, object_pairs_hook=reader.unique_object,
            parse_constant=reader.reject_constant,
            parse_float=reader.strict_float)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ValueError("Invalid saved Mains evidence JSON") from exc
    if type(value) is not dict:
        raise ValueError("Expected one Mains JSON object")
    return value, sha256(payload).hexdigest()


def finite(value):
    """Return True only for a finite numeric value."""
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def validate_panel(panel, expected_version):
    """Validate panel-side selected-channel evidence and return its facts."""
    if panel.get("version") != expected_version:
        raise ValueError("Panel version differs from the expected candidate")
    if panel.get("custom_actions_called") is not False:
        raise ValueError("Panel evidence is not read-only")
    if panel.get("qualified") is not True:
        raise ValueError("Panel Shelly snapshot is not qualified")
    if panel.get("header_live_sample") is not True:
        raise ValueError("Panel has no live selected-channel header sample")
    channel = panel.get("mains_channel_index")
    if type(channel) is not int or channel not in (0, 1):
        raise ValueError("Panel Mains channel is not 0 or 1")
    voltage = panel.get("mains_voltage")
    if not finite(voltage):
        raise ValueError("Panel selected-channel voltage is not finite")
    expected_text = f"{float(voltage):.0f}V"
    if panel.get("expected_header_text") != expected_text:
        raise ValueError("Panel expected header text does not match voltage")
    return channel, float(voltage), expected_text


def validate_shelly(shelly, channel):
    """Validate the direct read-only EM1 sample for the selected channel."""
    if (type(shelly.get("id")) is not int
            or shelly.get("id") != channel):
        raise ValueError("Direct Shelly sample channel differs from panel")
    required = ("voltage", "current", "act_power")
    missing = [name for name in required if not finite(shelly.get(name))]
    if missing:
        raise ValueError(
            f"Direct Shelly sample has invalid fields: {missing}"
        )
    return float(shelly["voltage"])


def build_result(panel, shelly, expected_version):
    """Build a receipt while keeping visual review pending."""
    channel, panel_voltage, header_text = validate_panel(
        panel,
        expected_version,
    )
    shelly_voltage = validate_shelly(shelly, channel)
    return {
        "status": "PASS",
        "version": expected_version,
        "mains_channel_index": channel,
        "panel_cached_voltage": panel_voltage,
        "direct_shelly_voltage": shelly_voltage,
        "sample_delta_v": abs(panel_voltage - shelly_voltage),
        "expected_header_text": header_text,
        "panel_custom_actions_called": False,
        "writes_or_control_actions": False,
        "physical_visual_gate": "PENDING_HUMAN_VISUAL",
        "auto_accept_performed": False,
        "device_contacted": False,
        "independent_hardware_provenance_verified": False,
    }


def save_result(path, result):
    """Exclusively create an immutable local receipt; never overwrite."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                 os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def main():
    """Validate saved read-only panel and Shelly evidence."""
    args = arguments()
    reader = strict_reader()
    panel, panel_sha = read_json(args.panel_json, reader)
    shelly, shelly_sha = read_json(args.shelly_json, reader)
    result = build_result(panel, shelly, args.expected_version)
    result["panel_input_sha256"] = panel_sha
    result["shelly_input_sha256"] = shelly_sha
    result["strict_saved_json_verified"] = True
    save_result(args.output, result)
    logger.info(
        "MAINS_ONLINE_EVIDENCE=PASS channel={} expected_header={}",
        result["mains_channel_index"],
        result["expected_header_text"],
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
