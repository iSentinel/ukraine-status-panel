#!/usr/bin/env python3
"""Exercise first-boot gate against synthetic and negative evidence."""

import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "gate", Path(__file__).with_name("memory-terminal474-boot-gate.py"))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def fixture():
    """Synthetic 5-second samples, explicitly not hardware evidence."""
    return {"version": gate.VERSION, "read_only": True,
            "services_invoked": 0,
            "samples": [{"elapsed_s": n, "uptime_s": n + 15,
                         "rgb": dict.fromkeys(gate.RGB, 0)}
                        for n in range(0, 241, 5)],
            "terminal": {"status": "COMPLETE", "attempts": 8,
                         "ok": 8, "fail": 0, "busy": 0,
                         "reasons": dict.fromkeys(("paused", "unsupported",
                             "missing_frame", "incomplete_frame",
                             "failed_display", "invalid_owner",
                             "active_render", "submit_failed"), 0)}}


class BootGateTest(unittest.TestCase):
    """No fixture can establish physical optical or timing acceptance."""

    def test_positive(self):
        result = gate.evaluate(fixture())
        self.assertTrue(result["measurement_pass"])
        self.assertFalse(result["timing_proof"])
        self.assertFalse(result["optical_acceptance"])

    def test_terminal_states(self):
        for status in ("DEADLINE", "NO_RECORDS", "PENDING",
                       "OWNER_UNAVAILABLE", "INVALID_OR_CHANGED_REPORT"):
            with self.subTest(status=status):
                data = fixture()
                data["terminal"] = {"status": status}
                self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_fake_complete(self):
        data = fixture()
        data["terminal"]["ok"] = 7
        self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_reason_mismatch(self):
        data = fixture()
        data["terminal"]["reasons"]["incomplete_frame"] = 1
        self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_wrong_version(self):
        data = fixture()
        data["version"] = "0.115.472-dev"
        self.assertEqual(gate.evaluate(data)["status"], "WRONG_VERSION")

    def test_service_call(self):
        data = fixture()
        data["services_invoked"] = 1
        self.assertEqual(gate.evaluate(data)["status"], "NOT_READONLY")

    def test_late_join(self):
        data = fixture()
        data["samples"] = data["samples"][10:]
        self.assertEqual(gate.evaluate(data)["status"], "WINDOW_NOT_COVERED")

    def test_short_capture(self):
        data = fixture()
        data["samples"] = data["samples"][:30]
        self.assertEqual(gate.evaluate(data)["status"], "WINDOW_NOT_COVERED")

    def test_reset(self):
        data = fixture()
        data["samples"][20]["uptime_s"] = 1
        self.assertEqual(gate.evaluate(data)["status"], "UPTIME_DECREASE")

    def test_gap(self):
        data = fixture()
        del data["samples"][10:15]
        self.assertEqual(gate.evaluate(data)["status"], "SAMPLE_GAP")

    def test_rgb(self):
        data = fixture()
        data["samples"][2]["rgb"][gate.RGB[0]] = 1
        self.assertEqual(gate.evaluate(data)["status"], "RGB_NONZERO")

    def test_missing_rgb(self):
        data = fixture()
        del data["samples"][2]["rgb"][gate.RGB[0]]
        self.assertEqual(gate.evaluate(data)["status"], "MISSING_RGB")

    def test_invalid_values(self):
        for value in (None, True, -1, float("nan"), float("inf")):
            with self.subTest(value=value):
                data = fixture()
                data["samples"][1]["uptime_s"] = value
                self.assertEqual(gate.evaluate(data)["status"], "INVALID_SAMPLE")

    def test_discontinuity(self):
        data = fixture()
        data["samples"][20]["uptime_s"] += 50
        self.assertEqual(gate.evaluate(data)["status"], "UPTIME_DISCONTINUITY")


if __name__ == "__main__":
    unittest.main(verbosity=2)
