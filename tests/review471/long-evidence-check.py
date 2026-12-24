#!/usr/bin/env python3
"""Synthetic positive and tampered long-capture negatives, without ESP32."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
MODULE = runpy.run_path(str(ROOT / "scripts/lcd-471-long-evidence-check.py"))


def sample(index):
    """Create one clearly synthetic and valid five-second observation."""
    return {
        "kind": "sample",
        "timestamp_utc": (datetime(2026, 11, 23, 13, tzinfo=timezone.utc)
                          + timedelta(seconds=index * 5)).isoformat(),
        "values": {
            "Uptime": 500 + index * 5, "Free Heap": 29000,
            "Free PSRAM": 3100000, "Wi-Fi RSSI": -45,
            "RGB Late Frame Confirmations": 0,
            "RGB Hard Restart Attempts": 0, "LCD Logical Page Index": 0},
        "age_s": {"Uptime": 0.1, "Free Heap": 0.1,
                  "Free PSRAM": 0.1, "Wi-Fi RSSI": 0.1}}


def synthetic():
    """Make synthetic telemetry that cannot be mistaken for real evidence."""
    sensors = ["Uptime", "Free Heap", "Free PSRAM", "Wi-Fi RSSI",
               "RGB Late Frame Confirmations", "RGB Hard Restart Attempts"]
    return ([{"kind": "meta", "version": "0.115.471-dev", "services_invoked": 0,
              "read_only": True, "available_sensors": sensors}]
            + [sample(i) for i in range(121)]
            + [{"kind": "summary", "samples": 121,
                "status": "PASS_NOT_OPTICAL_ACCEPTANCE"}])


def saves(path, rows):
    """Store synthetic input in a throwaway directory."""
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")


def rejects(path, rows):
    """A malformed capture must be rejected, not silently truncated."""
    saves(path, rows)
    try:
        MODULE["analyse"](path)
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError("Unsafe capture was accepted")


def check():
    """Validate 600s baseline, repeated uptime and ten negative cases."""
    with TemporaryDirectory(prefix="usp-long-evidence-") as temp:
        path = Path(temp) / "fictional.jsonl"
        good = synthetic()
        saves(path, good)
        result = MODULE["analyse"](path)
        assert result["samples"] == 121
        assert result["capture_seconds"] == 600
        assert MODULE["readiness"](result)["status"] == "NO_GO"
        stable = deepcopy(good)
        stable[50]["values"]["Uptime"] = stable[49]["values"]["Uptime"]
        saves(path, stable)
        assert MODULE["analyse"](path)["samples"] == 121
        variants = []
        frozen_uptime = deepcopy(good)
        for row in frozen_uptime[1:-1]:
            row["values"]["Uptime"] = 500
        variants.append(frozen_uptime)
        shorter = deepcopy(good[:-1])
        shorter.pop(-1)
        shorter.append({"kind": "summary", "samples": 120,
                        "status": "PASS_NOT_OPTICAL_ACCEPTANCE"})
        variants.append(shorter)
        bad = deepcopy(good); bad[0]["services_invoked"] = 1
        variants.append(bad)
        bad = deepcopy(good); bad[0]["version"] = "0.115.470-dev"
        variants.append(bad)
        bad = deepcopy(good); bad[50]["timestamp_utc"] = bad[49]["timestamp_utc"]
        variants.append(bad)
        bad = deepcopy(good); bad[50]["values"]["Uptime"] = 1
        variants.append(bad)
        bad = deepcopy(good); bad[70]["values"]["Free Heap"] = None
        variants.append(bad)
        bad = deepcopy(good); bad[70]["age_s"]["Free Heap"] = 41
        variants.append(bad)
        bad = deepcopy(good); bad[-1]["samples"] = 120
        variants.append(bad)
        bad = deepcopy(good); bad[80]["values"]["RGB Hard Restart Attempts"] = -1
        variants.append(bad)
        for rows in variants:
            rejects(path, rows)
        altered = deepcopy(good)
        for row in altered[70:-1]:
            row["values"]["RGB Late Frame Confirmations"] = 1
        saves(path, altered)
        assert MODULE["analyse"](path)["status"] == "RGB_COUNTER_ACTIVITY_REQUIRES_REVIEW"
        altered[90]["values"]["RGB Late Frame Confirmations"] = 0
        rejects(path, altered)
    logger.info("LONG_EVIDENCE_NATIVE=PASS positives=2 negatives={} no_device",
                len(variants) + 1)


def main():
    """Run -h/--help-compatible model-only tests."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check()


if __name__ == "__main__":
    main()
