#!/usr/bin/env python3
"""Verify future-only RGB Native API collector without contacting a device."""

import argparse
import asyncio
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock

import aioesphomeapi
from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/lcd-rgb-native-readonly-capture.py"


def load():
    """Load the collector implementation without opening a connection."""
    spec = spec_from_file_location("rgb_capture_stage", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def entity(name, key):
    """Create a typed mock of an ESPHome read-only sensor."""
    item = Mock(spec=aioesphomeapi.SensorInfo)
    item.name = name
    item.key = key
    return item


def expect_failure(action):
    """Require unsafe or malformed values to fail closed."""
    try:
        action()
    except (RuntimeError, ValueError):
        return
    raise AssertionError("Unsafe future capture input accepted")


def check_discovery(module):
    """Reject custom actions, duplicate sensors and wrong types."""
    group = [entity(name, number) for number, name
             in enumerate(module.NAMES)]
    keys = module.discover(group, [])
    assert len(keys) == 3
    expect_failure(lambda: module.discover(group, ["dangerous service"]))
    expect_failure(lambda: module.discover(group[:2], []))
    expect_failure(lambda: module.discover(group + [group[0]], []))
    expect_failure(lambda: module.discover(
        group[:2] + [SimpleNamespace(name=module.NAMES[2], key=3)], []))
    return 5


def check_sensor_cache(module):
    """Verify no zero substitution or acceptance of disconnected data."""
    keys = {number: name for number, name in enumerate(module.NAMES)}
    values, updated, ready = {}, {}, asyncio.Event()
    fn = module.callback(keys, values, updated, ready)
    for number in range(3):
        fn(SimpleNamespace(key=number, state=number))
    assert ready.is_set()
    client = SimpleNamespace(is_connected=True)
    row = module.sample_row(client, values, updated, 30)
    assert row["kind"] == "sample" and len(row["age_s"]) == 3
    expect_failure(lambda: module.sample_row(
        SimpleNamespace(is_connected=False), values, updated, 30))
    expect_failure(lambda: module.sample_row(client, values, {}, 30))
    for invalid in (float("nan"), -1, 1.5, 4294967296,
                    True, False, "3", "1.0"):
        fn(SimpleNamespace(key=0, state=invalid))
        assert values[module.NAMES[0]] == 0.0
    fn(SimpleNamespace(key=2, state=128))
    assert values[module.NAMES[2]] == 2.0
    old = {key: time.monotonic() - 100 for key in updated}
    expect_failure(lambda: module.sample_row(client, values, old, 30))
    return 6


def check_cli():
    """Require explicit operator permission and disallow old .421."""
    config = "firmware/ukraine-status-panel.yaml"
    prefix = [sys.executable, str(SOURCE), "--address", "192.0.2.1",
              "--config", config, "--expected-version", "0.115.422-dev",
              "--output", "/tmp/rgb-native-disabled-do-not-create.jsonl"]
    first = subprocess.run(prefix, capture_output=True,
                           text=True, timeout=10)
    assert first.returncode == 2
    assert "disabled unless explicitly enabled" in first.stderr
    old = list(prefix)
    old[old.index("0.115.422-dev")] = "0.115.421-dev"
    old.append("--enable-future-capture")
    second = subprocess.run(old, capture_output=True,
                            text=True, timeout=10)
    assert second.returncode == 2
    assert "Installed .421 lacks" in second.stderr
    assert not Path(prefix[-1]).exists()
    return 2


def main():
    """Run strictly synthetic cases; no Native API or UART connection."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    total = check_discovery(module) + check_sensor_cache(module) + check_cli()
    logger.info("RGB_NATIVE_READONLY_CAPTURE_NATIVE=PASS cases={} "
                "network_contact=False writes=False", total)


if __name__ == "__main__":
    main()
