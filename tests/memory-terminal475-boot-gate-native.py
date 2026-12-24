#!/usr/bin/env python3
"""Exercise first-boot gate against synthetic and negative evidence."""

import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "gate", Path(__file__).with_name("memory-terminal475-boot-gate.py"))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def records():
    """Build eight distinct synthetic successful reduced-scope records."""
    output = []
    for n in range(8):
        start = 60_000_000 + 15_000_000 * n
        values = dict.fromkeys(gate.LOG_FIELDS, 0)
        values.update(admission=1, captured=1, start_us=start,
                      internal_done=start+238, dma_done=start+429,
                      psram_free_done=start+449, end_us=start+453,
                      internal_free=40000, internal_largest=20000,
                      dma_free=30000, dma_largest=20000, psram_free=3900116)
        output.append({"elapsed_s": 45+n*15, "record": "MEMORY_WINDOW475 " +
                       " ".join(f"{k}={values[k]}" for k in gate.LOG_FIELDS)})
    return output


def fixture():
    """Synthetic 5-second samples, explicitly not hardware evidence."""
    return {"version": gate.VERSION, "read_only": True,
            "services_invoked": 0, "session_status": "COMPLETED",
            "log_overflow": False, "log_rejected": 0, "memory_logs": records(),
            "samples": [{"elapsed_s": n, "uptime_s": n + 15,
                         "rgb": dict.fromkeys(gate.RGB, 0)}
                        for n in range(0, 241, 5)],
            "terminal": {"status": "COMPLETE", "end": 2, "polls": 106,
                         "cooldown": 98, "attempts": 8,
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

    def test_missing_logs(self):
        data = fixture()
        data["memory_logs"].pop()
        self.assertFalse(gate.evaluate(data)["measurement_pass"])
        self.assertTrue(gate.evaluate(data)["retained_complete"])

    def test_rejected_logs(self):
        for k, v in (("log_overflow", True), ("log_rejected", 1)):
            data = fixture()
            data[k] = v
            self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_duplicate_log(self):
        data = fixture()
        data["memory_logs"][1] = data["memory_logs"][0]
        self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_over_budget_log(self):
        data = fixture()
        item = data["memory_logs"][0]
        item["record"] = item["record"].replace("end_us=60000453", "end_us=60002001")
        self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_legacy_psram_largest_log(self):
        data = fixture()
        data["memory_logs"][0]["record"] += " psram_largest=3801088"
        self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_disconnected(self):
        data = fixture()
        data["session_status"] = "DISCONNECTED"
        self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_inconsistent_terminal(self):
        data = fixture()
        data["terminal"]["polls"] += 1
        self.assertFalse(gate.evaluate(data)["measurement_pass"])

    def test_log_context_or_heap(self):
        for old, new in (("page_after=0", "page_after=1"),
                         ("late_after=0", "late_after=1"),
                         ("dma_largest=20000", "dma_largest=30001"),
                         ("captured=1", "captured=0")):
            data = fixture()
            data["memory_logs"][0]["record"] = data["memory_logs"][0]["record"].replace(old, new)
            self.assertFalse(gate.evaluate(data)["measurement_pass"])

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
