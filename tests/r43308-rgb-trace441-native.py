#!/usr/bin/env python3
"""Reject corrupt or mixed-version LCD RGB traces without device contact."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/r43308-rgb-trace-441-validation.py"
NAMES = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
         "LCD Logical Page Index")


def load():
    """Import the existing host-only RGB validator."""
    spec = importlib.util.spec_from_file_location("rgb441validator", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def example() -> list:
    """Create 121 fresh five-second .441 readings with a terminal footer."""
    start = datetime(2026, 11, 19, tzinfo=timezone.utc)
    data = [{"kind": "meta", "schema": 1, "source": "native_api_readonly",
             "version": "0.115.441-dev", "native_identity_checked": True,
             "read_only": True}]
    for index in range(121):
        data.append({
            "kind": "sample",
            "timestamp_utc": (start + timedelta(seconds=5 * index)).isoformat(),
            "values": {name: (0.0 if name != NAMES[2] else float(index // 60))
                       for name in NAMES},
            "age_s": {name: 1.0 for name in NAMES},
        })
    data.append({"kind": "summary", "status":
                 "CAPTURED_NOT_VISUAL_ACCEPTANCE",
                 "samples": 121, "read_only": True})
    return data


def reject(module, rows: list) -> bool:
    """Require a broken trace to fail closed before evidence is written."""
    try:
        module.analyse(rows, "0.115.441-dev")
    except (ValueError, KeyError, TypeError):
        return True
    return False


def mutations(module, good: list) -> int:
    """Reject version, identity, cadence, stale metric and counter faults."""
    operations = (
        lambda x: x[0].update(version="0.115.450-dev"),
        lambda x: x[0].update(source="synthetic_preview"),
        lambda x: x[-1].update(samples=119),
        lambda x: x.pop(15),
        lambda x: x[4]["age_s"].update({NAMES[0]: 130.0}),
        lambda x: x[5]["values"].pop(NAMES[1]),
        lambda x: x[15]["values"].update({NAMES[0]: -1.0}),
        lambda x: x[10].update(timestamp_utc=x[9]["timestamp_utc"]),
        lambda x: x[0].update(native_identity_checked=False),
    )
    count = 0
    for change in operations:
        bad = deepcopy(good)
        change(bad)
        if reject(module, bad):
            count += 1
    return count


def main() -> None:
    """Show a complete simulator trace still cannot attest physical flicker."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    rows = example()
    report = module.analyse(rows, "0.115.441-dev")
    assert report["status"] == "RGB_TRACE_PASS_LCD_PHYSICAL_ACCEPTANCE_NO_GO"
    assert report["sample_count"] == 121
    assert report["capture_seconds"] == 600
    assert report["release_go"] is False
    assert report["unique_page_indices"] == [0.0, 1.0, 2.0]
    count = mutations(module, rows)
    assert count == 9
    with TemporaryDirectory(prefix="r43308-trace-negative-") as temporary:
        path = Path(temporary) / "sample.jsonl"
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        assert len(module.read(path)) == len(rows)
    logger.info("R43308_RGB_TRACE441=PASS 121_samples mutations={} "
                "physical_visual=NO_GO ota=0", count)


if __name__ == "__main__":
    main()
