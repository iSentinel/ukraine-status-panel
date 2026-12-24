#!/usr/bin/env python3
"""Qualify saved Shelly OFFLINE-to-ONLINE evidence without device actions."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

from loguru import logger


def arguments():
    """Require two independent online snapshots and a separate offline one."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", type=Path, required=True)
    parser.add_argument("--online", type=Path, action="append", required=True)
    parser.add_argument("--expected-host", required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inputs = [args.offline, *args.online]
    if len(args.online) < 2 or len(set(inputs)) != len(inputs):
        parser.error("Provide an offline file and two distinct online files")
    if not all(path.is_file() for path in inputs):
        parser.error("Every snapshot file must exist")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be a new file in an existing directory")
    return args


def require(condition, description):
    """Stop qualification with a useful field-level error."""
    if not condition:
        raise ValueError(description)


def check_offline(data, version):
    """Reject stale live voltage in the disconnected baseline."""
    require(data.get("version") == version, "Offline firmware mismatch")
    require(data.get("qualified") is False, "Baseline is not OFFLINE")
    require(data.get("reason") == "SHELLY_NOT_CONNECTED", "Wrong offline reason")
    require(data.get("mains_voltage") is None, "Stale offline voltage")
    require(data.get("expected_header_text") == "--", "Stale offline header")
    require(data.get("header_live_sample") is False, "Stale live header flag")
    require(data.get("custom_actions_called") is False, "Device actions used")


def check_online(data, version, host):
    """Verify channel, endpoint and one strict live measurement."""
    values = data.get("values", {})
    require(data.get("version") == version, "Online firmware mismatch")
    require(data.get("qualified") is True, "Live qualification failed")
    require(data.get("reason") == "VALID_LIVE_SAMPLE", "Wrong live reason")
    require(data.get("header_live_sample") is True, "Live header absent")
    require(data.get("custom_actions_called") is False, "Device actions used")
    require(values.get("Shelly Host") == host, "Shelly host mismatch")
    require(values.get("Shelly Endpoint") == f"{host}:80", "Endpoint mismatch")
    require(values.get("Shelly Status") == "CONNECTED", "Device disconnected")
    require(str(values.get("Shelly HTTP Status")) == "200", "HTTP not 200")
    channel = data.get("mains_channel_index")
    require(channel in (0, 1), "Invalid selected channel")
    voltage = data.get("mains_voltage")
    require(isinstance(voltage, (float, int))
            and math.isfinite(voltage), "Invalid mains voltage")
    channel_volts = values.get(f"Shelly CH{channel} Voltage")
    require(isinstance(channel_volts, (float, int))
            and abs(channel_volts - voltage) < 0.02, "Channel mismatch")
    require(data.get("expected_header_text") == f"{voltage:.0f}V",
            "Unexpected header text")
    return {"voltage": voltage, "header": data["expected_header_text"]}


def analyze(args):
    """Validate saved snapshots, with no live network contact."""
    offline = json.loads(args.offline.read_text())
    check_offline(offline, args.expected_version)
    online = []
    for path in args.online:
        measurement = json.loads(path.read_text())
        online.append(check_online(measurement, args.expected_version,
                                   args.expected_host))
    paths = [args.offline, *args.online]
    return {
        "status": "PASS_SAVED_EM50_OFFLINE_TO_ONLINE_EVIDENCE",
        "version": args.expected_version, "host": args.expected_host,
        "offline_header": offline["expected_header_text"],
        "online": online,
        "source_sha256": {str(path): sha256(path.read_bytes()).hexdigest()
                          for path in paths},
        "read_only": True, "device_contacted_by_analyzer": False,
        "visual_lcd_confirmed": False,
        "other_shelly_models_accepted": False,
    }


def main():
    """Write independent non-overwriting offline-to-online evidence."""
    args = arguments()
    try:
        report = analyze(args)
    except (ValueError, KeyError) as error:
        logger.error("SHELLY_RECOVERY_ACCEPTANCE=FAIL {}", error)
        raise SystemExit(2) from None
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    logger.info("SHELLY_RECOVERY_ACCEPTANCE=PASS online_samples={}",
                len(report["online"]))


if __name__ == "__main__":
    main()
