#!/usr/bin/env python3
"""Check passive collector with synthetic states and source-bound log format."""

import importlib.util
from pathlib import Path
import re
from types import SimpleNamespace
import unittest

spec = importlib.util.spec_from_file_location(
    "capture", Path(__file__).with_name("memory-terminal476-boot-capture.py"))
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


class CaptureTest(unittest.TestCase):
    """Offline checks never open a network session."""

    def setUp(self):
        self.c = capture.Collector({1: "Uptime", 2: capture.gate.RGB[0],
                                    3: capture.gate.RGB[1]}, 4)
        self.log = "MEMORY_WINDOW476 " + " ".join(
            f"{key}=0" for key in capture.LOG_FIELDS)

    def test_source_contract(self):
        root = Path(__file__).resolve().parents[1]
        p = root / "migrations/review476-memory/components/lvgl/lvgl_esphome.cpp"
        text = p.read_text().split('ESP_LOGI(TAG, "MEMORY_WINDOW476 ', 1)[1]
        text = text.split("static_cast<unsigned>(observation.admission)", 1)[0]
        self.assertEqual(tuple(re.findall(r"([a-z_]+)=%(?:llu|u)", text)),
                         capture.LOG_FIELDS)

    def test_log(self):
        self.c.log(SimpleNamespace(message=self.log.encode()))
        self.assertEqual(len(self.c.logs), 1)

    def test_wrong_field(self):
        self.c.log(SimpleNamespace(message=self.log.replace("admission=", "secret=")))
        self.assertEqual(self.c.log_rejected, 1)
        self.assertFalse(self.c.logs)

    def test_other_log(self):
        self.c.log(SimpleNamespace(message="Unrelated confidential text"))
        self.assertFalse(self.c.logs)

    def test_log_bound(self):
        for _ in range(34):
            self.c.log(SimpleNamespace(message=self.log))
        self.assertEqual(len(self.c.logs), 32)
        self.assertTrue(self.c.log_overflow)

    def test_numeric(self):
        self.c.state(SimpleNamespace(key=1, state=12))
        self.c.state(SimpleNamespace(key=999, state=50))
        self.assertEqual(self.c.sample()["values"], {"Uptime": 12})

    def test_stale(self):
        self.c.state(SimpleNamespace(key=1, state=12))
        self.c.received["Uptime"] -= 41
        self.assertIsNone(self.c.sample()["uptime_s"])

    def test_invalid_state(self):
        self.c.state(SimpleNamespace(key=1, state=12))
        self.c.state(SimpleNamespace(key=1, state=float("nan")))
        self.assertIsNone(self.c.sample()["uptime_s"])

    def test_missing_state(self):
        self.c.state(SimpleNamespace(key=1, state=12))
        self.c.state(SimpleNamespace(key=1, state=0, missing_state=True))
        self.assertIsNone(self.c.sample()["uptime_s"])

    def test_terminal(self):
        self.c.state(SimpleNamespace(key=4, state="PENDING"))
        self.assertEqual(self.c.reader.summary()["status"], "PENDING")
        self.assertFalse(self.c.sample()["values"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
