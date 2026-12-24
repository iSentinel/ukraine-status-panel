#!/usr/bin/env python3
"""Check incomplete, disconnected and invalid future RGB observations."""

import argparse
import asyncio
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import time
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def load(path, module_name):
    """Load real host-only code without using an ESP32 connection."""
    spec = spec_from_file_location(module_name, ROOT / "tests" / path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def deny(func):
    """Check a bad trace is rejected instead of accepted."""
    try:
        func()
    except (ValueError, RuntimeError):
        return
    raise AssertionError("Invalid RGB evidence was not rejected")


def check_callback(collector):
    """Reject nonnumerical types and repeated bad sensor values."""
    keys = {i: name for i, name in enumerate(collector.NAMES)}
    values, updated, ready = {}, {}, asyncio.Event()
    receiver = collector.callback(keys, values, updated, ready)
    for item in (-1, 1.5, float("nan"), float("inf"), 4294967296,
                 True, False, "3", "1.0"):
        receiver(SimpleNamespace(key=0, state=item))
        assert collector.NAMES[0] not in values
    receiver(SimpleNamespace(key=2, state=128))
    assert collector.NAMES[2] not in values
    receiver(SimpleNamespace(key=0, state=10.0))
    receiver(SimpleNamespace(key=1, state=0.0))
    receiver(SimpleNamespace(key=2, state=3.0))
    assert ready.is_set()
    deny(lambda: collector.sample_row(
        SimpleNamespace(is_connected=False), values, updated, 30))
    expired = {name: time.monotonic() - 60 for name in updated}
    deny(lambda: collector.sample_row(
        SimpleNamespace(is_connected=True), values, expired, 30))
    assert collector.sample_row(
        SimpleNamespace(is_connected=True), values, updated, 30)["kind"] == "sample"
    return 9


def check_disconnect(collector, analyzer, base):
    """An interrupted collection must never contain a success footer."""
    existing = load("lcd-rgb-capture-analyze-pipeline-native.py",
                    "usp_mock_pipeline")
    class InterruptedClient(existing.FakeClient):
        """Deliver initial cached values then simulate transport loss."""

        def subscribe_states(self, on_state):
            """Mark disconnected immediately after the initial subscription."""
            super().subscribe_states(on_state)
            self.is_connected = False

    fake = InterruptedClient(collector.NAMES)
    target = base / "interrupted.jsonl"
    deny(lambda: existing.run_capture(collector, fake, target))
    assert target.is_file()
    rows = [json.loads(line) for line in target.read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["kind"] == "meta"
    assert fake.calls[-1] == "disconnect"
    deny(lambda: analyzer.read_rows(target))
    return 3


def main():
    """Run fail-closed scenarios without Native API, UART or OTA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    collector = load("lcd-rgb-native-readonly-capture.py", "usp_native_collector")
    analyzer = load("lcd-rgb-counter-timeline.py", "usp_timeline")
    with TemporaryDirectory(prefix="usp-rgb-failclosed-") as folder:
        count = check_callback(collector)
        count += check_disconnect(collector, analyzer, Path(folder))
    logger.info("RGB_NATIVE_FAILURE_GUARDS=PASS checks={} "
                "network=False uart=False ota=False", count)


if __name__ == "__main__":
    main()
