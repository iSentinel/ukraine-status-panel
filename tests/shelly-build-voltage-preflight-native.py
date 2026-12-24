#!/usr/bin/env python3
"""Check voltage pre-build policy without network or device calls."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


SOURCE = Path(__file__).with_name("shelly-build-voltage-preflight.py")


class MockResponse:
    """Return fake RPC bytes without any network request."""

    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, maximum):
        return self.payload[:maximum]


class MockOpener:
    """Provide one synthetic response for read_voltage."""

    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def open(self, *_args, **_kwargs):
        return MockResponse(self.payload, self.status)


def strict_rpc_payload_cases(module):
    """Require ambiguous, nonfinite and malformed Shelly JSON to fail."""
    valid = (
        b'{"id":0,"voltage":222.3}',
        b'{"id":0,"voltage":222}',
    )
    for payload in valid:
        assert 220 <= module.read_voltage(MockOpener(payload)) <= 225
    bad = (
        b'{"id":0,"voltage":185.0,"voltage":222.0}',
        b'{"id":1,"id":0,"voltage":222.0}',
        b'{"id":0,"voltage":222,"x":{"a":1,"a":2}}',
        b'{"id":0,"voltage":222,"x":NaN}',
        b'{"id":0,"voltage":222,"x":Infinity}',
        b'{"id":0,"voltage":222,"x":-Infinity}',
        b'{"id":0,"voltage":222,"x":1e999}',
        b'{"id":0,"voltage":NaN}',
        b'{"id":0,"voltage":true}',
        b'{"id":1,"voltage":222}',
        b'{"id":0,"voltage":222',
        b'[0,222]',
        b" " * 4097,
    )
    for payload in bad:
        try:
            module.read_voltage(MockOpener(payload))
        except ValueError:
            continue
        raise AssertionError("Unsafe Shelly RPC payload accepted")
    try:
        module.read_voltage(MockOpener(valid[0], status=503))
    except ValueError:
        pass
    else:
        raise AssertionError("Non-200 HTTP response accepted")
    return len(valid) + len(bad) + 1


def main():
    """Test each threshold, invalid data and insufficient readings."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    spec = spec_from_file_location("shelly_build_guard", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.DEFAULT_SAMPLES == 12
    assert module.DEFAULT_INTERVAL_SECONDS == 5
    assert ((module.DEFAULT_SAMPLES - 1) *
            module.DEFAULT_INTERVAL_SECONDS) >= 55
    normal = [221.0, 222.0, 224.0]
    assert module.classify(normal) == "GO_NORMAL_VOLTAGE_OBSERVED"
    cases = (
        ([207.0, 222.0, 230.0], "NO_GO_LOW_VOLTAGE"),
        ([253.0, 222.0, 230.0], "NO_GO_HIGH_VOLTAGE"),
        ([186.5, 200.0, 205.0], "NO_GO_CRITICAL_LOW_VOLTAGE"),
        ([270.2, 271.5, 272.5], "NO_GO_CRITICAL_HIGH_VOLTAGE"),
        ([190.0, 220.0, 230.0], "NO_GO_CRITICAL_LOW_VOLTAGE"),
        ([255.0, 220.0, 230.0], "NO_GO_CRITICAL_HIGH_VOLTAGE"),
        ([189.0, 256.0, 220.0], "NO_GO_MIXED_CRITICAL_VOLTAGE"),
        ([206.0, 254.0, 220.0], "NO_GO_MIXED_WARNING_VOLTAGE"),
        ([float("nan"), 220.0, 225.0], "NO_GO_INVALID_VOLTAGE"),
        ([float("inf"), 220.0, 225.0], "NO_GO_INVALID_VOLTAGE"),
        ([220.0, 221.0], "NO_GO_NOT_ENOUGH_SAMPLES"),
        ([208.0, 222.0, 252.9], "NO_GO_VOLATILE_NORMAL_VOLTAGE"),
        ([221.0, 222.0, 226.0], "GO_NORMAL_VOLTAGE_OBSERVED"),
        ([221.0, 222.0, 226.1], "NO_GO_VOLATILE_NORMAL_VOLTAGE"),
        ([220.0, 220.1, 220.2], "GO_NORMAL_VOLTAGE_OBSERVED"),
    )
    for samples, expected in cases:
        assert module.classify(samples) == expected, samples
    strict = strict_rpc_payload_cases(module)
    logger.info("SHELLY_EM1_RPC_STRICT_JSON_NATIVE=PASS cases={} "
                "no_network=True", strict)
    logger.info("SHELLY_BUILD_VOLTAGE_GUARD_NATIVE=PASS cases={}",
                len(cases))


if __name__ == "__main__":
    main()
