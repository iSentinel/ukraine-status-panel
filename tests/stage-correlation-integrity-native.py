"""Check strict LCD stage inventories and complete-chain classification."""

from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location(
    "stage_integrity", ROOT / "scripts/lcd-stage-flash-correlate.py")
MODEL = module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)
BASE = MODEL.load_base()


class Tests(unittest.TestCase):
    """Exercise synthetic traces only, with no hardware actions."""

    def setUp(self) -> None:
        """Create a valid complete trace and private temporary directory."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "trace.jsonl"
        start = datetime(2026, 11, 25, tzinfo=timezone.utc)
        self.meta = {"kind": "meta", "schema": 2,
                     "source": "synthetic_host", "read_only": True}
        self.rows = [
            {"kind": "event", "chain_id": 1, "frame_id": 1, "event": phase,
             "timestamp_utc": (start+timedelta(milliseconds=i)).isoformat()}
            for i, phase in enumerate(MODEL.PHASES)]
        self.footer = {"kind": "summary", "events": len(self.rows),
                       "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE",
                       "read_only": True, "dropped_events": 0,
                       "capture_complete": True}

    def analyze(self, rows: list[dict]) -> dict:
        """Analyze a synthetic trace with its corresponding footer."""
        return MODEL.analyze(self.meta, rows,
                             dict(self.footer, events=len(rows)),
                             BASE.aligned_timeline(rows), BASE)

    def test_complete(self) -> None:
        """Retain valid measurements and exclude duplicate stages."""
        valid = self.analyze(self.rows)
        self.assertEqual(valid["distribution"]["chains_complete_ordered"], 1)
        rows = self.rows[:2] + [self.rows[1]] + self.rows[2:]
        duplicate = self.analyze(rows)
        self.assertEqual(duplicate["distribution"]["chains_complete_ordered"], 0)
        self.assertEqual(duplicate["distribution"]["chains_incomplete_or_unordered"], 1)
        self.assertIn("duplicate_stage", duplicate["anomalies"])
        self.assertEqual(duplicate["chains"]["1"]["durations_ms"],
                         valid["chains"]["1"]["durations_ms"])

    def test_separate_complete_metrics(self) -> None:
        """Keep invalid-chain timings visible but outside ordered metrics."""
        valid = self.analyze(self.rows)["distribution"]
        metric = "submit_to_hw_complete"
        self.assertEqual(valid["complete_ordered_stage_metrics_ms"][metric],
                         valid["metrics_ms"][metric])
        rows = self.rows[:2] + [self.rows[1]] + self.rows[2:]
        duplicate = self.analyze(rows)["distribution"]
        self.assertEqual(duplicate["metrics_ms"][metric]["count"], 1)
        self.assertEqual(duplicate["complete_ordered_stage_metrics_ms"], {})
        mixed = [dict(row) for row in self.rows]
        mixed[0]["frame_id"] = 2
        self.assertEqual(self.analyze(mixed)["distribution"][
            "complete_ordered_stage_metrics_ms"], {})
        incomplete = self.analyze(self.rows[:-1])["distribution"]
        self.assertEqual(incomplete["metrics_ms"][metric]["count"], 1)
        self.assertEqual(incomplete["complete_ordered_stage_metrics_ms"], {})

    def test_stamp_inventory(self) -> None:
        """Reject truncated, extra and unrelated timestamp inventories."""
        stamps = BASE.aligned_timeline(self.rows)
        for invalid in (stamps[:-1], stamps+[stamps[-1]],
                        [t+timedelta(seconds=1) for t in stamps]):
            with self.assertRaises(ValueError):
                MODEL.analyze(self.meta, self.rows, self.footer, invalid, BASE)

    def test_direct_metadata(self) -> None:
        """Reject contradictory direct-call capture claims."""
        stamps = BASE.aligned_timeline(self.rows)
        for meta, footer in ((dict(self.meta, schema=2.0), self.footer),
                             (self.meta, dict(self.footer, capture_complete=False)),
                             ({"source": "device_readonly"}, {"dropped_events": 0})):
            with self.assertRaises(ValueError):
                MODEL.analyze(meta, self.rows, footer, stamps, BASE)

    def test_file_types(self) -> None:
        """Reject floating schema and non-string event names on disk."""
        for meta, rows in ((dict(self.meta, schema=2.0), self.rows),
                           (self.meta, [dict(self.rows[0], event=[]), *self.rows[1:]])):
            self.path.write_text("\n".join(map(json.dumps, (meta, *rows, self.footer))))
            with self.assertRaises(ValueError):
                MODEL.read_capture(self.path, BASE)

    def test_private_report(self) -> None:
        """Preserve the first report and private permissions."""
        old = os.umask(0o022)
        try:
            BASE.save_report(self.path, self.analyze(self.rows))
        finally:
            os.umask(old)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            BASE.save_report(self.path, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
