#!/usr/bin/env python3
"""Test malformed Shelly RPC JSON and durable offline NO_GO evidence."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys

from loguru import logger


SOURCE = Path(__file__).with_name("shelly-build-voltage-preflight.py")


class FakeOpener:
    """Supply only local JSON bytes to the real voltage parser."""

    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def open(self, url, timeout):
        """Reject unexpected RPC endpoints and timeouts."""
        assert url.endswith("EM1.GetStatus?id=0") and timeout == 5
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.payload[:limit]


def check_rpc(module):
    """Reject non-object, false-ID and invalid voltage responses."""
    invalid = [
        b"[]", b"null", b"false", b"42", b'"text"',
        b'{"id":false,"voltage":220}',
        b'{"id":"0","voltage":220}',
        b'{"id":0,"voltage":"220"}',
        b'{"id":0,"voltage":null}',
        b'{"id":0,"voltage":NaN}',
        b'{"id":1,"voltage":220}',
        b'{"id":0,"voltage":220}' + b" " * 4097,
    ]
    for payload in invalid:
        try:
            module.read_voltage(FakeOpener(payload))
        except ValueError:
            continue
        raise AssertionError(f"Unsafe response accepted: {payload[:30]!r}")
    assert module.read_voltage(
        FakeOpener(b'{"id":0,"voltage":220.5}')) == 220.5
    try:
        module.read_voltage(
            FakeOpener(b'{"id":0,"voltage":220}', status=500))
    except ValueError:
        pass
    else:
        raise AssertionError("HTTP 500 accepted")
    return len(invalid) + 2


def check_no_go_report(module):
    """Malformed live RPC result must produce JSON and exit code 2."""
    with TemporaryDirectory(prefix="usp-rpc-shape-") as folder:
        output = Path(folder) / "no-go.json"
        argv = ["preflight", "--output", str(output)]
        with patch.object(sys, "argv", argv), patch.object(
            module, "collect", side_effect=ValueError("invalid JSON type")
        ):
            try:
                module.main()
            except SystemExit as error:
                assert error.code == 2
            else:
                raise AssertionError("Expected NO_GO")
        record = json.loads(output.read_text())
        assert record["status"] == "NO_GO_RPC_UNAVAILABLE"
        assert record["build_triggered"] is False
        assert record["voltages"] == []


def main():
    """Run only synthetic network and evidence tests."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    spec = spec_from_file_location("usp_voltage_rpc", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    count = check_rpc(module)
    check_no_go_report(module)
    logger.info("SHELLY_RPC_SHAPE_NATIVE=PASS cases={} plus_report", count)


if __name__ == "__main__":
    main()
