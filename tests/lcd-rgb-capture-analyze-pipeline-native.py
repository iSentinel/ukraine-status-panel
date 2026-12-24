#!/usr/bin/env python3
"""Exercise a fully mocked encrypted RGB telemetry to timeline pipeline."""

import argparse
import asyncio
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

import aioesphomeapi
from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def load(name):
    """Import a repository tool without opening real Native API sessions."""
    path = ROOT / "tests" / name
    spec = spec_from_file_location(name.replace(".", "_"), path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeClient:
    """Report deterministic synthetic states without a network socket."""

    def __init__(self, names, version="0.115.422-dev", services=None):
        self.calls = []
        self.names = names
        self.version = version
        self.services = services or []
        self.is_connected = False

    async def connect(self, login=True):
        """Simulate a successful login with no network operation."""
        assert login is True
        self.calls.append("connect")
        self.is_connected = True

    async def device_info(self):
        """Return a synthetic physical-identity response."""
        self.calls.append("device_info")
        return SimpleNamespace(name="ukraine-status-panel",
                               project_version=self.version,
                               compilation_time="2026-11-08T08:00:00Z")

    async def list_entities_services(self):
        """Provide the exact configured fake sensor entities."""
        self.calls.append("list_entities_services")
        entities = []
        for key, name in enumerate(self.names):
            sensor = Mock(spec=aioesphomeapi.SensorInfo)
            sensor.key, sensor.name = key, name
            entities.append(sensor)
        return entities, self.services

    def subscribe_states(self, callback):
        """Send three valid task-side readings without any device actions."""
        self.calls.append("subscribe_states")
        for key in range(len(self.names)):
            callback(SimpleNamespace(key=key, state=0.0))

    async def disconnect(self):
        """Record proper shutdown for successful or denied sessions."""
        self.calls.append("disconnect")
        self.is_connected = False


def args_for(path):
    """Use a tiny bounded duration that never parses live CLI arguments."""
    return SimpleNamespace(address="192.0.2.1",
                           config=ROOT / "firmware/ukraine-status-panel.yaml",
                           expected_version="0.115.422-dev", output=path,
                           duration=0.01, interval=0.01, max_age=30)


def run_capture(module, fake, output):
    """Replace network client factory with a fake for exactly one session."""
    original = module.build_client
    module.build_client = lambda *_: fake
    try:
        asyncio.run(module.collect(args_for(output)))
    finally:
        module.build_client = original


def expect_denied(module, fake, target):
    """Demand no success file when identity, services, or sensors are wrong."""
    try:
        run_capture(module, fake, target)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Unsafe fake RGB Native API session accepted")
    assert not target.exists()
    assert fake.calls[-1] == "disconnect"


def verify_pipeline(capture, analyzer):
    """Verify complete strict JSONL and that flicker claims remain blocked."""
    with TemporaryDirectory(prefix="usp-rgb-mocked-pipeline-") as folder:
        directory = Path(folder)
        success = directory / "complete.jsonl"
        fake = FakeClient(capture.NAMES)
        run_capture(capture, fake, success)
        assert fake.calls == ["connect", "device_info",
                              "list_entities_services",
                              "subscribe_states", "disconnect"]
        meta, samples = analyzer.read_rows(success)
        result = analyzer.analyze(meta, samples)
        assert result["sample_count"] >= 1
        assert result["status"] == "COUNTERS_STABLE_NOT_VISUAL_ACCEPTANCE"
        assert result["flicker_absence_proven"] is False
        assert result["real_device_origin_authenticated"] is False
        assert json.loads(success.read_text().splitlines()[-1])[
            "read_only"] is True
        expect_denied(capture, FakeClient(capture.NAMES,
                      version="0.115.421-dev"), directory / "wrong.jsonl")
        expect_denied(capture, FakeClient(capture.NAMES[:2]),
                      directory / "missing.jsonl")
        expect_denied(capture, FakeClient(capture.NAMES,
                      services=["write"]), directory / "action.jsonl")
    return 4


def main():
    """Run synthetic-only end-to-end contract tests with no hardware access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    capture = load("lcd-rgb-native-readonly-capture.py")
    analyzer = load("lcd-rgb-counter-timeline.py")
    checks = verify_pipeline(capture, analyzer)
    logger.info("LCD_RGB_MOCK_CAPTURE_ANALYZE=PASS cases={} "
                "network=False uart=False ota=False", checks)


if __name__ == "__main__":
    main()
