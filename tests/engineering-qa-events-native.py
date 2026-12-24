#!/usr/bin/env python3
"""Regression for closed engineering events and evidence inventory."""

import argparse
import json
import os
import time
from pathlib import Path
import sys
import runpy
from unittest.mock import patch
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from engineering_qa_capture import capture
from engineering_qa_events import (LIMIT, event_json, evidence_inventory,
                                   read_evidence_json, verify_inventory)


class EvidenceTests(unittest.TestCase):
    """Check safe event serialization and fail-closed evidence identity."""

    def test_event(self) -> None:
        """Require the fixed event schema and normalized fields."""
        event = json.loads(event_json("ENG-AST", "BLOCKED",
                                      "baseline_review_pending", 1.25))
        self.assertEqual(event["schema"], "usp-engineering-event-v1")
        self.assertEqual(event["duration_s"], 1.25)
        self.assertTrue(event["utc"].endswith("+00:00"))
        self.assertEqual(len(event), 6)

    def test_reject_event(self) -> None:
        """Reject canaries in free-text positions and invalid durations."""
        cases = (("CANARY_SECRET", "PASS", "exit", 0),
                 ("ENG-AST", "CANARY_SECRET", "exit", 0),
                 ("ENG-AST", "PASS", "CANARY_SECRET", 0),
                 ("ENG-AST", "PASS", "exit", float("nan")),
                 ("ENG-AST", "PASS", "exit", True),
                 ("ENG-AST", "PASS", "exit", -1),
                 ("ENG-AST", "PASS", "exit", 10**400),
                 ("ENG-AST", "PASS", "exit", float("inf")),
                 ("ENG-AST", "PASS", "exit", float("-inf")))
        for args in cases:
            with self.assertRaisesRegex(ValueError, "^Invalid engineering event$"):
                event_json(*args)

    def test_inventory(self) -> None:
        """Require every expected file, exact byte identity and no aliases."""
        with TemporaryDirectory() as name:
            root = Path(name)
            item = root / "report.json"
            item.write_bytes(b"{}")
            expected = ("report.json",)
            recorded = evidence_inventory(root, expected)
            verify_inventory(root, expected, recorded)
            item.write_bytes(b"[]")
            with self.assertRaises(ValueError):
                verify_inventory(root, expected, recorded)
            with self.assertRaises(OSError):
                evidence_inventory(root, ("missing.json",))
            with self.assertRaises(ValueError):
                evidence_inventory(root, ("../report.json",))
            item.unlink()
            item.symlink_to(root / "other")
            with self.assertRaises(OSError):
                evidence_inventory(root, expected)


    def test_runner_audit_report(self) -> None:
        """A child exit zero cannot replace its required report."""
        runner = runpy.run_path(str(Path(__file__).resolve().parents[1]
                                     / "scripts/run-engineering-qa.py"))
        audit = runner["_audit"]
        with TemporaryDirectory() as name:
            root = Path(name)
            result = {"id": "ENG-AST", "exit_code": 0, "reason": "exit",
                      "status": "PASS", "duration_s": 0.1}
            def fake_run(*args: object) -> dict:
                """Return the synthetic child result without execution."""
                return dict(result)
            with patch.dict(audit.__globals__, {"_run": fake_run}):
                self.assertEqual(audit(root, {})["status"], "FAIL")
                result.update(exit_code=126, status="FAIL", reason="output_limit")
                self.assertEqual(audit(root, {})["reason"], "output_limit")
                result.update(exit_code=0, status="PASS", reason="exit")
                path = root / "code-audit.json"
                path.write_text("{}")
                self.assertEqual(audit(root, {})["status"], "FAIL")
                delta = {k: [] for k in ("new", "resolved", "new_missing",
                                         "restored_paths")}
                delta["baseline_reviewed"] = False
                report = {"schema": "usp-python-audit-v1", "exit_code": 1,
                          "errors": [], "delta": delta}
                path.write_text(json.dumps(report))
                self.assertEqual(audit(root, {})["status"], "FAIL")
                result.update(exit_code=1, status="FAIL")
                self.assertEqual(audit(root, {})["status"], "BLOCKED")
                delta["new"] = [{"path": "new.py"}]
                path.write_text(json.dumps(report))
                self.assertEqual(audit(root, {})["status"], "FAIL")


    def test_runner_rejects_malformed_pass(self) -> None:
        """A successful child exit still requires typed report fields."""
        runner = runpy.run_path(str(Path(__file__).resolve().parents[1]
                                     / "scripts/run-engineering-qa.py"))
        audit = runner["_audit"]
        delta = {"baseline_reviewed": True, "new": [], "resolved": [],
                 "new_missing": [], "restored_paths": []}
        valid = {"schema": "usp-python-audit-v1", "exit_code": 0,
                 "errors": [], "delta": delta}
        false_review = {**delta, "baseline_reviewed": "false"}
        invalid = (
            {**valid, "errors": "", "delta": false_review},
            {**valid, "errors": ""},
            {**valid, "delta": {**delta, "new": {}}},
            {**valid, "delta": false_review},
            {**valid, "exit_code": False},
            {**valid, "schema": "different-schema"},
            {**valid, "extra": float("nan")},
            {**valid, "extra": float("inf")},
        )
        result = {"id": "ENG-AST", "exit_code": 0, "reason": "exit",
                  "status": "PASS", "duration_s": 0.1}
        override = {"_run": lambda *_args: dict(result)}
        with (TemporaryDirectory() as name,
              patch.dict(audit.__globals__, override)):
            root = Path(name)
            path = root / "code-audit.json"
            path.write_text(json.dumps(valid))
            self.assertEqual(audit(root, {})["status"], "PASS")
            for report in invalid:
                path.write_text(json.dumps(report))
                self.assertEqual(audit(root, {})["reason"], "invalid_report")
                self.assertEqual(audit(root, {})["status"], "FAIL")


    def test_bounded_json_report(self) -> None:
        """Reject invalid documents, oversized files and linked reports."""
        with TemporaryDirectory() as name:
            item = Path(name) / "report.json"
            item.write_text('{"status": "PASS"}')
            self.assertEqual(read_evidence_json(item), {"status": "PASS"})
            for bad in ("[]", '{"valid": 1, "valid": 2}', "{"):
                item.write_text(bad)
                with self.assertRaises(ValueError):
                    read_evidence_json(item)
            for bad in ('{"value":NaN}', '{"value":Infinity}',
                        '{"value":-Infinity}', '{"nested":[1e999]}',
                        '{"nested":[-1e999]}'):
                item.write_text(bad)
                with self.assertRaisesRegex(ValueError, "Nonfinite evidence number"):
                    read_evidence_json(item)
            item.write_text('{"value":1.25e2,"small":1e-300,"zero":0}')
            self.assertEqual(read_evidence_json(item),
                             {"value": 125.0, "small": 1e-300, "zero": 0})
            with item.open("wb") as stream:
                stream.truncate(LIMIT + 1)
            with self.assertRaises(ValueError):
                read_evidence_json(item)
            alias = item.with_name("link.json")
            alias.symlink_to(item)
            with self.assertRaises(OSError):
                read_evidence_json(alias)


    def test_completion(self) -> None:
        """An incomplete inventory cannot produce a completion receipt."""
        runner = runpy.run_path(str(Path(__file__).resolve().parents[1]
                                     / "scripts/run-engineering-qa.py"))
        with TemporaryDirectory() as name:
            root = Path(name)
            expected = runner["_required_files"]() + ("summary.json", "junit.xml")
            for item in expected[:-1]:
                (root / item).write_text("{}")
            with self.assertRaises(OSError):
                runner["_receipt"](root, "BLOCKED")
            self.assertFalse((root / "completion.json").exists())
            (root / expected[-1]).write_text("<testsuite/>")
            runner["_receipt"](root, "BLOCKED")
            receipt = json.loads((root / "completion.json").read_text())
            self.assertEqual(receipt["exit_code"], 3)
            self.assertEqual(receipt["status"], "BLOCKED")
            self.assertFalse(receipt["release_go"])
            with self.assertRaises(FileExistsError):
                runner["_receipt"](root, "PASS")


    def test_capture_boundaries(self) -> None:
        """Accept exact limit and reject excess without growing the log."""
        with TemporaryDirectory() as name:
            root = Path(name)
            for count, expected in ((31, "exit"), (32, "exit"),
                                    (33, "output_limit"), (1000000, "output_limit")):
                path = root / str(count)
                code, reason = capture(
                    [sys.executable, "-c", f"import os; os.write(1, b'x'*{count})"],
                    root, dict(os.environ), path, limit=32, timeout=5)
                self.assertEqual(reason, expected)
                self.assertEqual(path.stat().st_size, min(count, 32))
                if reason == "exit":
                    self.assertEqual(code, 0)
            self.assertEqual(capture([sys.executable, "-c", "raise SystemExit(7)"],
                             root, dict(os.environ), root / "exit7"), (7, "exit"))

    def test_capture_timeout(self) -> None:
        """Timeout with no output must not leave the child running."""
        with TemporaryDirectory() as name:
            root = Path(name)
            started = time.monotonic()
            code, reason = capture(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                root, dict(os.environ), root / "timeout", timeout=0.2)
            self.assertEqual(reason, "timeout")
            self.assertIsNotNone(code)
            self.assertLess(time.monotonic() - started, 5)
            self.assertEqual((root / "timeout").stat().st_size, 0)
            self.assertEqual(capture(["/nonexistent-usp-qa-fixture"],
                             root, dict(os.environ), root / "missing"),
                             (None, "execution_error"))


def main() -> int:
    """Execute the scoped independent test suite."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    complete = result.testsRun == 9 and not result.skipped
    return 0 if result.wasSuccessful() and complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
