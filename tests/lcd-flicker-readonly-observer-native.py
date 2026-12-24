#!/usr/bin/env python3
"""Offline contracts for the read-only LCD telemetry observer."""

import asyncio
import importlib.util
import io
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest import TestCase

from loguru import logger


def load_observer() -> ModuleType:
    """Import the implementation without contacting a device."""
    path = Path(__file__).with_name("lcd-flicker-readonly-observer.py")
    spec = importlib.util.spec_from_file_location("lcd_observer", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_readonly_subscription(module: ModuleType) -> None:
    """Reject secrets, invalid numbers and missing required metrics."""
    names = dict(enumerate(module.METRICS))
    names[100] = "Wi-Fi SSID"
    values, updated = {}, {}
    ready = asyncio.Event()
    callback = module.build_callback(names, values, updated, ready)
    callback(SimpleNamespace(key=100, state="PrivateNetwork"))
    callback(SimpleNamespace(key=0, state="NaN"))
    callback(SimpleNamespace(key=0, state="inf"))
    callback(SimpleNamespace(key=0, state=None))
    assert not values and not ready.is_set()
    for index, name in enumerate(module.METRICS):
        callback(SimpleNamespace(key=index, state=str(index + 1)))
    assert ready.is_set()
    record = module.snapshot(values, updated)
    assert record["kind"] == "sample"
    assert set(record["values"]) == set(module.METRICS)
    assert all(age >= 0 for age in record["age_s"].values())
    assert not record["missing"]
    assert "PrivateNetwork" not in json.dumps(record)


def test_optional_qa_counters(module: ModuleType) -> None:
    """Production can omit QA sensors; full QA lists all six."""
    baseline = module.qa_capabilities(module.BASELINE_METRICS)
    assert baseline["no_display_frame_counters"] is True
    assert baseline["qa_refresh_telemetry_complete"] is False
    assert baseline["optional_qa_refresh_metrics"] == []
    all_qa = module.qa_capabilities(module.METRICS)
    assert all_qa["no_display_frame_counters"] is False
    assert all_qa["qa_refresh_telemetry_complete"] is True
    assert len(all_qa["optional_qa_refresh_metrics"]) == 6
    partial = module.qa_capabilities(
        ("QA LCD Handlers", "QA LCD Render Completed"))
    assert not partial["no_display_frame_counters"]
    assert not partial["qa_refresh_telemetry_complete"]
    assert len(partial["optional_qa_refresh_metrics"]) == 2
    assert not module.REQUIRED.intersection(module.QA_REFRESH_METRICS)


def test_jsonl_contract(module: ModuleType) -> None:
    """Write parseable records without creating hardware side effects."""
    stream = io.StringIO()
    module.append_record(stream, {"kind": "meta", "read_only": True})
    module.append_record(stream, {"kind": "summary", "samples": 3})
    rows = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [row["kind"] for row in rows] == ["meta", "summary"]


def test_capture_health(module: ModuleType) -> None:
    """Distinguish stale data and disconnection from completed capture."""
    updated = {name: time.monotonic() for name in module.REQUIRED}
    client = SimpleNamespace(is_connected=True)
    assert module.capture_health(client, updated, 30) is None
    client.is_connected = False
    assert module.capture_health(client, updated, 30) == (
        "NATIVE_API_DISCONNECTED")
    client.is_connected = True
    updated["Uptime"] = time.monotonic() - 45
    assert module.capture_health(client, updated, 30) == (
        "REQUIRED_METRIC_STALE")


async def test_interrupted_capture(module: ModuleType) -> None:
    """Disconnected capture writes interruption, not a success footer."""
    client = SimpleNamespace(is_connected=False)
    output = io.StringIO()
    args = SimpleNamespace(duration=5, interval=5, max_age=30)
    try:
        await module.sample_loop(args, client, output, {}, {})
    except RuntimeError as error:
        assert str(error) == "NATIVE_API_DISCONNECTED"
    else:
        raise AssertionError("Disconnected client was accepted")
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert rows[0]["kind"] == "interruption"
    assert all(row.get("kind") != "summary" for row in rows)


def test_strict_inputs(module: ModuleType) -> None:
    """Reject ambiguous inventory, forged states and unsafe output paths."""
    check = TestCase()
    entities = [SimpleNamespace(key=i, name=name)
                for i, name in enumerate(module.METRICS)]
    check.assertEqual(len(module.approved_keys(entities)), len(entities))
    for invalid in (entities + [entities[0]],
                    entities + [SimpleNamespace(key=999, name=entities[0].name)],
                    entities[1:]):
        with check.assertRaises(ValueError):
            module.approved_keys(invalid)
    for raw in (True, False, 10**1000, "1"*65, 1e101, float("nan")):
        check.assertIsNone(module.numeric_state(SimpleNamespace(state=raw)))
    updated = {name: time.monotonic() + 100 for name in module.REQUIRED}
    client = SimpleNamespace(is_connected=True)
    check.assertEqual(module.capture_health(client, updated, 30),
                      "REQUIRED_METRIC_STALE")
    with check.assertRaises(ValueError):
        module.append_record(io.StringIO(), {"value": float("nan")})
    with TemporaryDirectory() as folder:
        path = Path(folder) / "capture.jsonl"
        with module.open_capture(path) as stream:
            module.append_record(stream, {"kind": "meta"})
        check.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with check.assertRaises(FileExistsError):
            module.open_capture(path)
        link = path.with_name("link")
        link.symlink_to(path)
        with check.assertRaises(FileExistsError):
            module.open_capture(link)


def main() -> None:
    """Report deterministic offline validation."""
    observer = load_observer()
    test_readonly_subscription(observer)
    test_optional_qa_counters(observer)
    test_jsonl_contract(observer)
    test_capture_health(observer)
    test_strict_inputs(observer)
    asyncio.run(test_interrupted_capture(observer))
    logger.info("LCD_FLICKER_OBSERVER_NATIVE=PASS whitelist invalid age jsonl strict_inputs")


if __name__ == "__main__":
    main()
