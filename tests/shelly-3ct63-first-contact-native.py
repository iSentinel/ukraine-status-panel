#!/usr/bin/env python3
"""Exercise exact-IP read-only first contact with no real network requests."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/shelly-3ct63-readonly-first-contact.py"
REGISTRY = ROOT / ".work-state/shelly-pro3em-3ct63-candidate.json"


def load():
    """Import CLI logic without running it or opening sockets."""
    spec = importlib.util.spec_from_file_location("shelly_first_contact", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def registry(path, power="OFF", approved=False):
    """Write an isolated mock candidate without changing the owner record."""
    data = {
        "schema": "usp-shelly-candidate-v1",
        "owner_reported_ip": "192.0.2.176",
        "expected_model": "SPEM-003CEBEU63",
        "power_state_owner_report": power,
        "production_selected": False,
        "live_probe_authorized": approved,
        "source": "owner_provided_2026-11-18",
        "em50_hardware_status": "REMOVED_BY_OWNER",
        "legacy_live_fallback_allowed": False,
        "legacy_em50_history_retained": True,
    }
    path.write_text(json.dumps(data))
    return data


def response():
    """Make a synthetic full Pro3EM response with all three measurements."""
    return {
        "id": 0, "a_voltage": 217.5, "a_freq": 50.0,
        "b_voltage": 221.4, "b_freq": 49.9,
        "c_voltage": 224.7, "c_freq": 50.1,
        "a_errors": [], "b_errors": [], "c_errors": [],
        "a_flags": [], "b_flags": ["undervoltage"],
        "c_flags": [], "errors": [],
    }


def responder(info=None, sample=None):
    """Record a fixed RPC allowlist without any network transport."""
    calls = []
    details = info if info is not None else {
        "model": "SPEM-003CEBEU63", "gen": 2, "ver": "synthetic-fw"
    }
    payload = sample if sample is not None else response()

    def fake(method):
        calls.append(method)
        if method == "Shelly.GetDeviceInfo":
            return details
        if method == "EM.GetConfig?id=0":
            return {"id": 0}
        if method == "EM.GetStatus?id=0":
            return payload
        raise AssertionError("Unapproved RPC method invoked")

    return fake, calls


def must_reject(operation):
    """Require fail-closed outcome for wrong identity or measurement."""
    try:
        operation()
    except ValueError:
        return
    raise AssertionError("Unsafe synthetic RPC was accepted")


def check_offline(tool, folder):
    """Forbid network without both owner power and approval controls."""
    path = folder / "candidate.json"
    registry(path)
    fake, calls = responder()
    result = tool.evaluate(path, False, False, fake)
    assert result["status"] == "PREPARED_READONLY_NO_DEVICE_CONTACT"
    must_reject(lambda: tool.evaluate(path, True, True, fake))
    assert not calls
    registry(path, "ON", False)
    must_reject(lambda: tool.evaluate(path, True, True, fake))
    assert not calls
    registry(path, "ON", True)
    must_reject(lambda: tool.evaluate(path, True, False, fake))
    assert not calls
    return path


def check_live_mock(tool, path):
    """Validate fixed RPC order with mock transport and no acceptance."""
    fake, calls = responder()
    report = tool.evaluate(path, True, True, fake)
    assert report["status"] == "RPC_SCHEMA_READBACK_PASS_HARDWARE_UNQUALIFIED"
    assert report["hardware_acceptance"] is False
    assert report["contact_attempted"] is True
    assert len(report["phase_samples"]) == 3
    assert report["phase_samples"][0]["b"]["warnings"] == ["undervoltage"]
    assert calls == list(tool.METHODS[:2]) + [tool.METHODS[2]] * 3


def check_identity(tool, path):
    """Fail on wrong model, wrong generation, or wrong EM config."""
    wrong = ({"model": "SPEM-002CEBEU50", "gen": 2},
             {"model": "SPEM-003CEBEU63", "gen": True})
    for info in wrong:
        fake, calls = responder(info=info)
        must_reject(lambda fake=fake:
                    tool.evaluate(path, True, True, fake))
        assert calls == ["Shelly.GetDeviceInfo"]
    wrong_config = lambda method: (
        {"model": "SPEM-003CEBEU63", "gen": 2}
        if method == tool.METHODS[0] else {"id": 2})
    must_reject(lambda: tool.evaluate(path, True, True, wrong_config))


def check_phases(tool, path):
    """Reject missing, zero, erroneous and nonnumeric phase measurements."""
    for key, value in (
        ("b_voltage", None), ("c_voltage", 0),
        ("a_freq", None), ("b_freq", 0), ("c_freq", "50"),
        ("errors", ["communication"]), ("b_errors", ["fault"]),
        ("a_flags", [42]),
    ):
        payload = deepcopy(response())
        payload[key] = value
        fake, calls = responder(sample=payload)
        must_reject(lambda fake=fake:
                    tool.evaluate(path, True, True, fake))
        assert calls.count("EM.GetStatus?id=0") == 1


def check_registry(tool, path):
    """Reject changed address, wrong model and invalid JSON."""
    content = json.loads(path.read_text())
    for key, value in (
        ("owner_reported_ip", "192.0.2.177"),
        ("owner_reported_ip", "8.8.8.8"),
        ("expected_model", "SPEM-002CEBEU50"),
        ("production_selected", True),
        ("legacy_live_fallback_allowed", True),
        ("em50_hardware_status", "ACTIVE"),
    ):
        altered = dict(content, **{key: value})
        path.write_text(json.dumps(altered))
        must_reject(lambda: tool.read_registry(path))
    path.write_text('{"schema":"x","schema":"y"}')
    must_reject(lambda: tool.read_registry(path))


def main():
    """Perform all checks in a temporary directory, without HTTP."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = load()
    with TemporaryDirectory(prefix="usp-3ct63-first-contact-") as name:
        path = check_offline(tool, Path(name))
        check_live_mock(tool, path)
        check_identity(tool, path)
        check_phases(tool, path)
        check_registry(tool, path)
    logger.info("SHELLY_3CT63_FIRST_CONTACT_NATIVE=PASS "
                "groups=5 source_only=1 sockets_opened=0 ota=0")


if __name__ == "__main__":
    main()
