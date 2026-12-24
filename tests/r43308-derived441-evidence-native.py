#!/usr/bin/env python3
"""Attest original .441 RGB trace and reject forged epoch441 analysis."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/r43308-derive-lcd441-evidence.py"
BASE = ROOT / "artifacts/review433-power-restored-20261119-0850"
PATHS = {
    "trace": BASE / "lcd-rgb-441-600s.jsonl",
    "checked": BASE / "lcd-rgb-441-600s-validated.json",
    "before": BASE / "panel-identity.json",
    "after": BASE / "panel-identity-after-capture.json",
}


def load():
    """Import the actual derived LCD proof without creating new receipts."""
    spec = importlib.util.spec_from_file_location("lcd441_derive", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(action) -> int:
    """Require a corrupted input to be rejected by the actual validator."""
    try:
        action()
    except (ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Corrupt LCD evidence was accepted")


def check_actual(module) -> tuple:
    """Compare all derived fields to the completed raw .441 capture."""
    values = module.verify(**PATHS)
    baseline, analysis = module.documents(PATHS["trace"], values)
    derived = BASE / "epoch441-lcd-evidence"
    if baseline != json.loads((derived / "baseline-441.json").read_text()):
        raise ValueError("Baseline is not derived from pinned .441 trace")
    if analysis != json.loads((derived / "analysis-441.json").read_text()):
        raise ValueError("Analysis is not derived from pinned .441 trace")
    if (baseline["physical_panel_version"] != analysis["version"]
            or analysis["sample_count"] != 121
            or len(analysis["page_indices"]) != 1
            or analysis["page_indices"] != [0.0]
            or analysis["hardware_visual_accepted"]
            or analysis["frame_confirmation_trace_available"]):
        raise ValueError("LCD epoch or owner visual state is falsely accepted")
    epoch = json.loads((BASE / "r43308-epoch441-after-fresh-capture-gate.json").read_text())
    readiness = json.loads((BASE / "r43308-readiness-after-fresh-capture.json").read_text())
    if (epoch["epoch_gaps"] != [
            "uart_firmware_epoch_not_verified",
            "frame_evidence_absent", "human_evidence_absent"]
            or epoch["release_go"] is not False
            or readiness["may_accept_firmware"] is not False):
        raise ValueError("Hardware LCD release gate was bypassed")
    return values, analysis


def corrupt_json(temp: Path, name: str, field: str, value) -> Path:
    """Write one changed JSON input while preserving original files."""
    destination = temp / (name + ".json")
    source = json.loads(PATHS[name].read_text())
    source[field] = value
    destination.write_text(json.dumps(source) + "\n")
    return destination


def check_mutations(module) -> int:
    """Reject eight distinct source, identity or validation substitutions."""
    with TemporaryDirectory(prefix="r43308-epoch441-mut-") as directory:
        root = Path(directory)
        cases = [
            ("checked", "trace_sha256", "f" * 64),
            ("checked", "sample_count", 1),
            ("checked", "ranges", {}),
            ("checked", "status", "UNQUALIFIED"),
            ("before", "version", "0.115.450-dev"),
            ("after", "version", "0.115.415-dev"),
        ]
        failures = 0
        for index, (name, field, value) in enumerate(cases):
            fake = corrupt_json(root, name, field, value)
            data = dict(PATHS)
            data[name] = fake
            failures += reject(lambda candidate=data:
                               module.verify(**candidate))
        for index, mutation in enumerate(("version", "short")):
            rows = PATHS["trace"].read_text().splitlines()
            if mutation == "version":
                meta = json.loads(rows[0])
                meta["version"] = "0.115.450-dev"
                rows[0] = json.dumps(meta)
            else:
                rows.pop(10)
            changed = root / f"trace{index}.jsonl"
            changed.write_text("\n".join(rows) + "\n")
            data = dict(PATHS)
            data["trace"] = changed
            failures += reject(lambda candidate=data:
                               module.verify(**candidate))
    return failures


def main() -> None:
    """Check saved exact evidence and reject synthetic release claims."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    original = {key: sha256(file.read_bytes()).hexdigest()
                for key, file in PATHS.items()}
    values, analysis = check_actual(module)
    invalid = check_mutations(module)
    assert invalid == 8
    assert values["sample_count"] == analysis["sample_count"] == 121
    assert original == {key: sha256(file.read_bytes()).hexdigest()
                        for key, file in PATHS.items()}
    logger.info("R43308_DERIVED441=PASS samples=121 "
                "mutations={} epoch_gaps=3 optical=NO_GO", invalid)


if __name__ == "__main__":
    main()
