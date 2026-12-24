#!/usr/bin/env python3
"""Offline positive and fail-closed .422 LCD evidence readiness tests."""

import argparse
from datetime import datetime, timedelta
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parent


def load(name, filename):
    """Import installed source-only models, never their CLI entry points."""
    spec = spec_from_file_location(name, ROOT / filename)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(action, label):
    """Require unsafe saved evidence to fail before readiness inventory."""
    try:
        action()
    except ValueError:
        return 1
    raise AssertionError("Unsafe evidence accepted: " + label)


def assess_fixture(checker, path):
    """Use each synthetic fixture's independent known-good byte digest."""
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    return checker.evaluate(path, expected)


def positive_cases(checker, fixture, path):
    """Keep genuinely sufficient sampled coverage separate from visual QA."""
    result_count = 0
    for scenario in ("idle", "page-changed", "late-confirmations"):
        rows = fixture.make_rows()
        if scenario == "page-changed":
            for row in rows[51:-1]:
                row["values"]["LCD Logical Page Index"] = 7
        if scenario == "late-confirmations":
            for row in rows[51:-1]:
                row["values"]["RGB Late Frame Confirmations"] = 3
        fixture.write(path, rows)
        report = assess_fixture(checker, path)
        assert report["status"] == (
            "NO_GO_PHYSICAL_VISUAL_FRAME_EVIDENCE_MISSING")
        assert report["gates"]["minimum_120_samples_600s_max_gap_8s"] == "PASS"
        assert report["historical_415_evidence_merged"] is False
        assert report["source_sha256"] == hashlib.sha256(
            path.read_bytes()).hexdigest()
        assert not report["can_accept_firmware"]
        assert not report["owner_acceptance_recorded"]
        if scenario == "page-changed":
            assert report["gates"]["sampled_page_changes"].startswith(
                "SAMPLED")
        if scenario == "late-confirmations":
            assert report["gates"]["rgb_late_confirmations"] == (
                "REVIEW_NONZERO")
        result_count += 1
    return result_count


def insufficient_cases(checker, fixture, path):
    """Reject short, gapped, restarted or discontinuous saved sampling."""
    count = 0
    for mode in ("short", "gap", "restart", "decreased"):
        rows = fixture.make_rows(count=119 if mode == "short" else 121)
        if mode == "gap":
            for row in rows[81:-1]:
                stamp = datetime.fromisoformat(row["timestamp_utc"])
                row["timestamp_utc"] = (
                    stamp + timedelta(seconds=9)).isoformat()
        if mode == "restart":
            for row in rows[51:-1]:
                row["values"]["RGB Hard Restart Attempts"] = 1
        if mode == "decreased":
            rows[1]["values"]["RGB Late Frame Confirmations"] = 3
            rows[2]["values"]["RGB Late Frame Confirmations"] = 0
        fixture.write(path, rows)
        report = assess_fixture(checker, path)
        assert report["status"] == "NO_GO_RGB_SAMPLE_OR_COUNTERS"
        assert not report["can_accept_firmware"]
        count += 1
    return count


def malformed_cases(checker, fixture, root, path):
    """Reject wrong physical version, missing footer and ambiguous JSON."""
    count = 0
    for mode in ("wrong-version", "no-identity", "no-footer",
                 "hidden-nan", "duplicate-field"):
        rows = fixture.make_rows()
        if mode == "wrong-version":
            rows[0]["version"] = "0.115.415-dev"
        if mode == "no-identity":
            rows[0]["native_identity_checked"] = False
        if mode == "no-footer":
            rows.pop()
        fixture.write(path, rows)
        if mode in ("hidden-nan", "duplicate-field"):
            lines = path.read_text().splitlines()
            text = (',"unused":NaN}' if mode == "hidden-nan"
                    else ',"version":"0.115.422-dev"}')
            lines[0] = lines[0][:-1] + text
            path.write_text("\n".join(lines) + "\n")
        count += reject(lambda: assess_fixture(checker, path), mode)
    return count


def special_path_cases(checker, fixture, root, path):
    """Refuse symbolic links and FIFO files as apparent physical input."""
    fixture.write(path, fixture.make_rows())
    link = root / "linked-input"
    link.symlink_to(path)
    parent = root / "linked-parent"
    parent.symlink_to(root, target_is_directory=True)
    fifo = root / "named-pipe"
    os.mkfifo(fifo)
    return sum(reject(
        lambda file=file: checker.evaluate(file, "0" * 64), label)
        for label, file in (("symlink", link),
                            ("linked-parent", parent / path.name),
                            ("fifo", fifo)))


def prior_digest_tamper_cases(checker, fixture, root):
    """Refuse altered copies even when all sampled RGB counters are valid."""
    original = root / "prior-original.jsonl"
    changed = root / "prior-changed.jsonl"
    fixture.write(original, fixture.make_rows())
    expected = hashlib.sha256(original.read_bytes()).hexdigest()
    rows = original.read_text().splitlines()
    rows[0] = rows[0][:-1] + ',"extra":"new-copy"}'
    changed.write_text("\n".join(rows) + "\n")
    assert reject(lambda: checker.evaluate(changed, expected),
                  "changed-saved-RGB-capture")
    assert reject(lambda: checker.evaluate(original, "invalid"),
                  "invalid-baseline-SHA256")
    assert reject(lambda: checker.evaluate(original, "A" * 64),
                  "noncanonical-uppercase-SHA256")
    report = checker.evaluate(original, expected)
    assert report["prior_saved_capture_sha256_matched"] is True
    assert report["prior_saved_capture_sha256"] == expected
    assert report["gates"]["verified_source_snapshot_sha"] == (
        "MATCHED_PRIOR_SAVED_SHA256")
    assert not report["can_accept_firmware"]
    return 4


def main():
    """Exercise all saved-data scenarios without any physical panel action."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checker = load("usp422readiness", "lcd-422-evidence-readiness.py")
    fixture = load("usprgbfixture", "lcd-rgb-sampled-coverage-native.py")
    with TemporaryDirectory(prefix="usp-422-readiness-") as directory:
        root = Path(directory)
        trace = root / "source.jsonl"
        total = positive_cases(checker, fixture, trace)
        total += insufficient_cases(checker, fixture, trace)
        total += malformed_cases(checker, fixture, root, trace)
        total += special_path_cases(checker, fixture, root, trace)
        total += prior_digest_tamper_cases(checker, fixture, root)
    logger.info("LCD_422_EVIDENCE_READINESS_NATIVE=PASS cases={} "
                "owner_visual_accepted=False device_contacted=False", total)


if __name__ == "__main__":
    main()
