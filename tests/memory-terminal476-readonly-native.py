#!/usr/bin/env python3
"""Offline negative and positive checks for the retained report reader."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

spec = importlib.util.spec_from_file_location(
    "reader", Path(__file__).with_name("memory-terminal476-readonly.py"))
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)

COMPLETE = "v=4 end=2 polls=8 busy=0 cooldown=0 attempts=8 ok=8 fail=0 reasons=0,0,0,0,0,0,0,0"
DEADLINE = "v=4 end=1 polls=4865 busy=4865 cooldown=0 attempts=0 ok=0 fail=0 reasons=0,0,0,4865,0,0,0,0"
FAULT = "v=4 end=7 polls=1 busy=0 cooldown=0 attempts=1 ok=0 fail=1 reasons=0,0,0,0,0,0,0,0"


class ReaderTest(unittest.TestCase):
    """Verify exact decoding and evidence semantics without network access."""

    def test_complete(self):
        self.assertEqual(reader.decode(COMPLETE)["status"], "COMPLETE")

    def test_deadline_zero_attempt(self):
        self.assertEqual(reader.decode(DEADLINE)["attempts"], 0)

    def test_fault(self):
        self.assertEqual(reader.decode(FAULT)["status"], "INVALID_HEAP")

    def test_pending(self):
        self.assertEqual(reader.decode("PENDING"), {"status": "PENDING"})

    def test_owner(self):
        self.assertEqual(reader.decode("OWNER_UNAVAILABLE")["status"],
                         "OWNER_UNAVAILABLE")

    def test_negative_contract(self):
        invalid = [None, "", COMPLETE + " extra",
                   COMPLETE.replace("end=2", "end=0"),
                   COMPLETE.replace("end=2", "end=9"),
                   COMPLETE.replace("polls=8", "polls=9"),
                   COMPLETE.replace("ok=8", "ok=7"),
                   COMPLETE.replace("attempts=8 ok=8", "attempts=7 ok=7"),
                   DEADLINE.replace("busy=4865", "busy=4866"),
                   COMPLETE.replace("end=2", "end=1"),
                   FAULT.replace("fail=1", "fail=2")]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                reader.decode(value)

    def test_reason_values(self):
        report = reader.decode(DEADLINE)
        self.assertEqual(report["reasons"]["incomplete_frame"], 4865)
        self.assertEqual(sum(report["reasons"].values()), 4865)

    def test_reason_negatives(self):
        invalid = [
            DEADLINE.replace("0,0,0,4865,0,0,0,0", "0,0,0,4864,0,0,0,0"),
            DEADLINE.replace("0,0,0,4865,0,0,0,0", "0,0,0,4866,0,0,0,0"),
            DEADLINE.replace("0,0,0,4865,0,0,0,0", "0,0,4865,0,0,0,0"),
            COMPLETE.replace("v=4", "v=1"),
            COMPLETE.replace("v=4", "v=2"),
            COMPLETE.replace("v=4", "v=3"),
            COMPLETE.replace("reasons=0,", "reasons=1,"),
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                reader.decode(value)

    def test_no_records(self):
        self.assertEqual(reader.Observer(7).summary()["status"], "NO_RECORDS")

    def test_foreign_key_and_missing(self):
        obj = reader.Observer(7)
        obj.receive(SimpleNamespace(key=8, state=COMPLETE))
        obj.receive(SimpleNamespace(key=7, missing_state=True, state=COMPLETE))
        self.assertEqual(obj.summary()["status"], "NO_RECORDS")

    def test_pending_to_complete(self):
        obj = reader.Observer(7)
        for value in ("PENDING", COMPLETE, COMPLETE):
            obj.receive(SimpleNamespace(key=7, state=value))
        self.assertEqual(obj.summary()["status"], "COMPLETE")
        self.assertEqual(len(obj.events), 2)

    def test_terminal_drift(self):
        obj = reader.Observer(7)
        for value in (COMPLETE, DEADLINE):
            obj.receive(SimpleNamespace(key=7, state=value))
        self.assertEqual(obj.summary()["status"], "INVALID_OR_CHANGED_REPORT")

    def test_terminal_to_pending(self):
        obj = reader.Observer(7)
        for value in (COMPLETE, "PENDING"):
            obj.receive(SimpleNamespace(key=7, state=value))
        self.assertEqual(obj.summary()["status"], "INVALID_OR_CHANGED_REPORT")

    def test_malformed_delivery(self):
        obj = reader.Observer(7)
        obj.receive(SimpleNamespace(key=7, state="garbage"))
        self.assertEqual(obj.summary()["status"], "INVALID_OR_CHANGED_REPORT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
