"""Check bounded LCD trace reads and counter equivalence offline."""

from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location(
    "frame_correlate", ROOT / "scripts/lcd-frame-event-correlate.py")
MODEL = module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)


def reference_overlap(events: list[dict]) -> int:
    """Reproduce the former scan of all frame states on each submit."""
    states = {}
    overlaps = 0
    for row in events:
        frame = row["frame_id"]
        if row["event"] == "submit":
            overlaps += any(not ready for ready in states.values())
            states.setdefault(frame, False)
        elif row["event"] == "lvgl_ready" and frame in states:
            states[frame] = True
    return overlaps


class Tests(unittest.TestCase):
    """Use only isolated synthetic files and frame sequences."""

    def setUp(self) -> None:
        """Prepare temporary trace directory."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "trace.jsonl"

    def test_bounds(self) -> None:
        """Reject FIFO, empty input, symlink and excess bytes."""
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            MODEL.bounded_file(self.path)
        self.path.unlink()
        self.path.touch()
        with self.assertRaises(ValueError):
            MODEL.bounded_file(self.path)
        self.path.write_bytes(b"12345")
        with patch.object(MODEL, "MAX_BYTES", 4):
            with self.assertRaises(ValueError):
                MODEL.bounded_file(self.path)
        alias = self.path.with_name("alias")
        alias.symlink_to(self.path)
        with self.assertRaises(ValueError):
            MODEL.bounded_file(alias)

    def test_mutation(self) -> None:
        """Reject simulated metadata change during a single read."""
        self.path.write_bytes(b"sample")
        before = self.path.stat()
        after = SimpleNamespace(st_size=before.st_size,
                                st_mode=before.st_mode,
                                st_mtime_ns=before.st_mtime_ns+1,
                                st_ctime_ns=before.st_ctime_ns)
        with patch.object(MODEL.os, "fstat", side_effect=(before, after)):
            with self.assertRaises(ValueError):
                MODEL.bounded_file(self.path)

    def test_record_limit(self) -> None:
        """Reject excess lines before parsing their JSON."""
        self.path.write_text("invalid\n" * 5)
        with patch.object(MODEL, "MAX_EVENTS", 2), patch.object(
                MODEL, "read_record", side_effect=AssertionError("parsed")):
            with self.assertRaises(ValueError):
                MODEL.read_events(self.path)

    def test_schema_and_direct_calls(self) -> None:
        """Reject a Boolean schema, invalid event type, footer and window."""
        meta = {"kind": "meta", "schema": 1, "source": "device_readonly",
                "read_only": True}
        event = {"kind": "event", "frame_id": 1, "event": "submit"}
        footer = {"kind": "summary", "events": 1, "read_only": True,
                  "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE",
                  "dropped_events": 0, "capture_complete": True}
        for m, e in ((dict(meta, schema=True), event),
                     (meta, dict(event, event=[]))):
            self.path.write_text("\n".join(map(json.dumps, (m, e, footer))))
            with self.assertRaises(ValueError):
                MODEL.read_events(self.path)
        with self.assertRaises(ValueError):
            MODEL.analyze(meta, [], window=True)
        with self.assertRaises(ValueError):
            MODEL.analyze(meta, [], footer=footer)

    def test_direct_and_json_contract(self) -> None:
        """Reject direct type aliases, overflow and deep JSON."""
        meta = {"kind": "meta", "schema": 1, "source": "device_readonly",
                "read_only": True}
        row = {"kind": "event", "frame_id": 1, "event": "submit",
               "timestamp_utc": "2026-11-25T00:00:00Z"}
        for bad in ([], [None], [dict(row, frame_id=True)],
                    [dict(row, event="unknown")], [dict(row, kind="meta")]):
            with self.assertRaises(ValueError):
                MODEL.analyze(meta, bad)
        with self.assertRaises(ValueError):
            MODEL.analyze(dict(meta, schema=True), [row])
        for raw in ('{"extra":1e999}', '{"extra":' + "[" * 1500
                    + "0" + "]" * 1500 + "}"):
            with self.assertRaises(ValueError):
                MODEL.read_record(raw)
        with self.assertRaises(ValueError):
            MODEL.analyze(meta, [row], marker=[])
        with self.assertRaises(ValueError):
            MODEL.bounded_file(self.path.parent)

    def test_overlap_equivalence(self) -> None:
        """Compare old scan semantics for 500 deterministic sequences."""
        rng = random.Random(477)
        kinds = sorted(MODEL.EVENT_TYPES)
        for _ in range(500):
            rows = [{"frame_id": rng.randrange(1, 21),
                     "event": rng.choice(kinds)} for _ in range(100)]
            self.assertEqual(MODEL.count_events(rows)["overlapping_submits"],
                             reference_overlap(rows))

    def test_private_output(self) -> None:
        """Preserve exclusive output with mode 0600 under a normal umask."""
        old = os.umask(0o022)
        try:
            MODEL.save_report(self.path, {"safe": True})
        finally:
            os.umask(old)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            MODEL.save_report(self.path, {"safe": False})
        self.assertEqual(json.loads(self.path.read_text()), {"safe": True})


if __name__ == "__main__":
    unittest.main(verbosity=2)
