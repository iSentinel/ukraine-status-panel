#!/usr/bin/env python3
"""Reject false physical RGB acceptance caused by slow source-side polling."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/lcd-rgb-transition-observability.py"
VERSION = "0.115.422-dev"
NAMES = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
         "LCD Logical Page Index")


def model():
    """Load only the offline audit module."""
    spec = spec_from_file_location("rgb_sampling_audit", SCRIPT)
    imported = module_from_spec(spec)
    spec.loader.exec_module(imported)
    return imported


def write_trace(path, pages, broken=None):
    """Create a complete synthetic read-only JSONL with 5s samples."""
    meta = {"kind": "meta", "schema": 1,
            "source": "native_api_readonly", "version": VERSION,
            "read_only": True}
    records = [meta]
    for number, page in enumerate(pages):
        values = dict(zip(NAMES, (0, 0, page)))
        record = {
            "kind": "sample",
            "timestamp_utc": f"2026-11-08T12:00:{number * 5:02d}Z",
            "values": values, "age_s": dict.fromkeys(NAMES, 1),
        }
        records.append(record)
    records.append({"kind": "summary", "samples": len(pages),
                    "read_only": True,
                    "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE"})
    if broken == "stale":
        records[1]["age_s"][NAMES[2]] = 33
    if broken == "version":
        records[0]["version"] = "0.115.421-dev"
    if broken == "truncated":
        records.pop()
    if broken == "restart":
        records[1]["values"][NAMES[0]] = 1
    path.write_text("\n".join(json.dumps(row) for row in records) + "\n")


def reject(action):
    """Require malformed local source or trace to fail closed."""
    try:
        action()
    except (ValueError, TypeError):
        return
    raise AssertionError("Invalid sampling proof was accepted")


def model_checks(audit, folder):
    """Show fast A-B-A can be missed and sustained states can be observed."""
    trace = folder / "trace.jsonl"
    yaml = folder / "firmware.yaml"
    yaml.write_text('sensor:\n  - platform: template\n'
                    '    name: "LCD Logical Page Index"\n'
                    '    update_interval: 10s\n')
    write_trace(trace, [0, 0, 0])
    quiet = audit.inspect_trace(trace, yaml, VERSION)
    assert quiet["status"] == "NO_GO_PAGE_TRANSITIONS_NOT_OBSERVED"
    assert quiet["minimum_manual_page_dwell_seconds"] == 20
    assert quiet["fast_aba_can_be_aliased"] is True
    assert quiet["human_visual_acceptance"] is False
    write_trace(trace, [0, 1, 0])
    observed = audit.inspect_trace(trace, yaml, VERSION)
    assert observed["observed_page_changes"] == 2
    assert observed["status"] == "OBSERVED_SAMPLED_PAGES_HUMAN_REVIEW_REQUIRED"
    assert observed["logical_state_is_not_physical_scanout"]
    return trace, yaml


def negative_checks(audit, trace, yaml):
    """Reject stale, truncated, version-mismatched, reset and bad YAML."""
    count = 0
    for kind in ("stale", "version", "truncated", "restart"):
        write_trace(trace, [0, 1, 0], kind)
        reject(lambda: audit.inspect_trace(trace, yaml, VERSION))
        count += 1
    write_trace(trace, [0, 1, 0])
    original = yaml.read_text()
    for update in ("update_interval: 0s", "update_interval: fast"):
        yaml.write_text(original.replace("update_interval: 10s", update))
        reject(lambda: audit.inspect_trace(trace, yaml, VERSION))
        count += 1
    yaml.write_text(original + original)
    reject(lambda: audit.source_period(yaml))
    yaml.write_text(original)
    return count + 1


def cli_checks(trace, yaml, folder):
    """Validate the output and prevent overwrite of prior QA evidence."""
    output = folder / "audit.json"
    command = [sys.executable, str(SCRIPT), "--input", str(trace),
               "--source-yaml", str(yaml), "--expected-version", VERSION,
               "--output", str(output)]
    result = subprocess.run(command, capture_output=True,
                            text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    proof = json.loads(output.read_text())
    assert proof["observed_page_changes"] == 2
    assert proof["human_visual_acceptance"] is False
    retry = subprocess.run(command, capture_output=True, timeout=20)
    assert retry.returncode != 0
    return 2


def main():
    """Check source sampling cadence and every critical negative path."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    audit = model()
    with TemporaryDirectory(prefix="usp-rgb-observability-") as name:
        folder = Path(name)
        trace, yaml = model_checks(audit, folder)
        rejected = negative_checks(audit, trace, yaml)
        cli = cli_checks(trace, yaml, folder)
    assert audit.source_period(audit.DEFAULT_YAML) == 10
    logger.info("RGB_OBSERVABILITY_NATIVE=PASS "
                "positive=2 negative={} cli={} live_source_period=10s",
                rejected, cli)


if __name__ == "__main__":
    main()
