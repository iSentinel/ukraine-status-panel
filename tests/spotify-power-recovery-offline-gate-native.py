#!/usr/bin/env python3
"""Synthetic offline cases for the power-restoration Spotify safety gate."""

import hashlib
import importlib.util
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo


def get_module():
    """Load the staged tool without starting an API or network session."""
    source = (Path(__file__).resolve().parents[1] / "scripts" /
              "spotify-power-recovery-offline-gate.py")
    spec = importlib.util.spec_from_file_location("power_gate", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def example():
    """Generate timezone-aware test timestamps near the current time."""
    start = datetime.now(ZoneInfo("Europe/Kyiv")) - timedelta(minutes=2)

    def stamp(seconds):
        """Create a synthetic timezone-aware timestamp."""
        return (start + timedelta(seconds=seconds)).isoformat()
    return {
        "owner_reports_power_restored": True,
        "restored_at_kyiv": stamp(0),
        "shelly": {
            "checked_at_kyiv": stamp(10),
            "status": "GO_NORMAL_VOLTAGE_OBSERVED",
            "voltages": [222.0, 222.1, 221.9],
        },
        "native": {
            "checked_at_kyiv": stamp(20),
            "identity_checked": True, "version": "0.115.422-dev",
        },
        "spotify": {
            "checked_at_kyiv": stamp(30),
            "state": "connected", "session_storage": "local",
        },
        "owner_observation": {},
    }


def negative_cases(module):
    """Reject absent power, stale evidence, wrong version and lost auth."""
    checks = (
        ("owner_reports_power_restored", False,
         "NO_GO_POWER_RESTORATION_NOT_CONFIRMED"),
        ("shelly.status", "NO_GO_UNAVAILABLE",
         "NO_GO_SHELLY_READBACK_NOT_NORMAL"),
        ("native.checked_at_kyiv", "2026-11-09T14:59:00+02:00",
         "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE"),
        ("native.identity_checked", False,
         "NO_GO_NATIVE_IDENTITY_NOT_VERIFIED"),
        ("native.version", "0.115.415-dev",
         "NO_GO_INSTALLED_VERSION_NOT_422"),
        ("spotify.state", "reauth",
         "NO_GO_SPOTIFY_AUTH_NOT_RESTORED"),
        ("spotify.checked_at_kyiv", "bad_time",
         "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE"),
    )
    for key, value, expected in checks:
        data = example()
        target = data
        parts = key.split(".")
        for item in parts[:-1]:
            target = target[item]
        target[parts[-1]] = value
        assert module.classify(data) == expected, key
    return len(checks) + malformed_restoration_cases(module)


def malformed_restoration_cases(module):
    """Reject future and incomplete restoration timeline evidence."""
    future = example()
    future["restored_at_kyiv"] = "2099-01-01T12:00:00+02:00"
    for key in ("shelly", "native", "spotify"):
        future[key]["checked_at_kyiv"] = "2099-01-01T12:00:15+02:00"
    assert module.classify(future) == (
        "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE")

    future_readback = example()
    future_readback["native"]["checked_at_kyiv"] = (
        "2099-01-01T12:00:00+02:00")
    assert module.classify(future_readback) == (
        "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE")

    naive = example()
    naive["restored_at_kyiv"] = "2026-11-09T15:00:00"
    assert module.classify(naive) == (
        "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE")
    malformed = example()
    malformed["shelly"] = None
    assert module.classify(malformed) == "NO_GO_SHELLY_READBACK_NOT_NORMAL"
    malformed = example()
    malformed["native"] = []
    assert module.classify(malformed) == (
        "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE")
    return 5


def voltage_evidence_cases(module):
    """Refuse a fabricated GO label without real finite voltage samples."""
    cases = (
        ("missing", None), ("empty", []),
        ("too-few", [222.0, 222.0]),
        ("too-many", [222.0] * 13),
        ("boolean", [222.0, True, 223.0]),
        ("text", [222.0, "222.0", 223.0]),
        ("nan", [222.0, float("nan"), 223.0]),
        ("infinity", [222.0, float("inf"), 223.0]),
        ("negative-infinity", [222.0, -float("inf"), 223.0]),
        ("low", [205.0, 206.0, 206.5]),
        ("high", [254.0, 254.1, 254.2]),
        ("exact-low-limit", [207.0, 208.0, 209.0]),
        ("exact-high-limit", [252.0, 253.0, 252.9]),
        ("volatile", [210.0, 216.0, 213.0]),
        ("wrong-shape", {"samples": [222, 223, 222]}),
    )
    for name, values in cases:
        data = example()
        if name == "missing":
            del data["shelly"]["voltages"]
        else:
            data["shelly"]["voltages"] = values
        assert module.classify(data) == (
            "NO_GO_SHELLY_READBACK_NOT_NORMAL"), name
    return len(cases)


def expired_evidence_cases(module):
    """Reject replaying complete, internally consistent stale reports."""
    stale = example()
    for section in ("shelly", "native", "spotify"):
        old = datetime.fromisoformat(stale[section]["checked_at_kyiv"])
        stale[section]["checked_at_kyiv"] = (
            old - timedelta(hours=3)).isoformat()
    start = datetime.fromisoformat(stale["restored_at_kyiv"])
    stale["restored_at_kyiv"] = (
        start - timedelta(hours=3)).isoformat()
    assert module.classify(stale) == (
        "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE")
    partial = example()
    old = datetime.fromisoformat(partial["spotify"]["checked_at_kyiv"])
    partial["spotify"]["checked_at_kyiv"] = (
        old - timedelta(hours=3)).isoformat()
    assert module.classify(partial) == (
        "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE")
    return 2


def positive_cases(module):
    """A verified auth is ready for owner, not an automatic physical PASS."""
    data = example()
    assert module.classify(data) == "READY_FOR_OWNER_AUDIO_VISUAL_CHECK"
    data["owner_observation"] = dict.fromkeys(
        ("audio_audible", "controls_work",
         "artwork_updates", "artwork_no_flicker"), True
    )
    assert module.classify(data) == "READY_FOR_OWNER_AUDIO_VISUAL_CHECK"
    data["owner_observation"]["observed_at_kyiv"] = (
        data["spotify"]["checked_at_kyiv"])
    assert module.classify(data) == (
        "OWNER_REPORT_COMPLETE_REQUIRES_PROVENANCE_REVIEW")
    data["owner_observation"] = None
    assert module.classify(data) == "READY_FOR_OWNER_AUDIO_VISUAL_CHECK"
    return 4


def owner_timestamp_cases(module):
    """Reject pre-outage, stale and ambiguous owner confirmations."""
    base = example()
    baseline = datetime.fromisoformat(base["restored_at_kyiv"])
    owner = dict.fromkeys(
        ("audio_audible", "controls_work", "artwork_updates",
         "artwork_no_flicker"), True
    )
    owner["observed_at_kyiv"] = base["spotify"]["checked_at_kyiv"]
    mutations = (
        ("missing", None),
        ("expired", (baseline - timedelta(hours=3)).isoformat()),
        ("future", "2099-01-01T12:00:00+02:00"),
        ("naive", baseline.replace(tzinfo=None).isoformat()),
        ("pre_restore", (baseline - timedelta(seconds=1)).isoformat()),
        ("malformed", "bad_timestamp"),
    )
    for name, value in mutations:
        data = example()
        data["owner_observation"] = dict(owner)
        if name == "missing":
            del data["owner_observation"]["observed_at_kyiv"]
        else:
            data["owner_observation"]["observed_at_kyiv"] = value
        assert module.classify(data) == (
            "READY_FOR_OWNER_AUDIO_VISUAL_CHECK"), name
    return len(mutations)


def invoke_gate(source, output):
    """Run the official offline gate on synthetic local-only JSON files."""
    script = (Path(__file__).resolve().parents[1] / "scripts" /
              "spotify-power-recovery-offline-gate.py")
    return subprocess.run(
        [sys.executable, str(script), "--input", str(source),
         "--output", str(output)],
        capture_output=True, text=True, timeout=15)


def malformed_saved_payloads(root, original):
    """Create adversarial JSON byte content without a live restoration."""
    base = json.dumps(original)
    duplicate = base.replace(
        '"owner_reports_power_restored": true',
        '"owner_reports_power_restored": false, '
        '"owner_reports_power_restored": true', 1)
    nested = base.replace(
        '"status": "GO_NORMAL_VOLTAGE_OBSERVED"',
        '"status": "NO_GO", "status": "GO_NORMAL_VOLTAGE_OBSERVED"', 1)
    changes = (
        ("duplicate-root", duplicate.encode()),
        ("duplicate-nested", nested.encode()),
        ("unused-nan", (base[:-1] + ',"unused":NaN}').encode()),
        ("unused-infinity", (base[:-1] + ',"unused":Infinity}').encode()),
        ("overflow-float", (base[:-1] + ',"unused":1e999}').encode()),
        ("deep-nesting", (base[:-1] + ',"extra":' + "[" * 80 +
                          "0" + "]" * 80 + "}").encode()),
        ("invalid-utf8", b"\xff" + base.encode()),
        ("truncated", base[:25].encode()),
        ("oversized", b" " * 131073),
    )
    paths = []
    for name, content in changes:
        path = root / (name + ".json")
        path.write_bytes(content)
        paths.append((name, path))
    return paths


def unsafe_saved_paths(root, valid):
    """Supply links, a FIFO and directory instead of a regular snapshot."""
    link = root / "input-symlink.json"
    link.symlink_to(valid)
    parent = root / "linked-parent"
    parent.symlink_to(root, target_is_directory=True)
    fifo = root / "pipe-input.json"
    os.mkfifo(fifo)
    return (("symlink-file", link),
            ("linked-parent", parent / valid.name),
            ("fifo", fifo), ("directory", root))


def strict_json_cli_cases():
    """Confirm invalid evidence refuses a READY report before output."""
    with TemporaryDirectory(prefix="usp-restore-json-hardening-") as folder:
        root = Path(folder)
        valid = root / "normal-synthetic.json"
        valid.write_text(json.dumps(example()))
        output = root / "normal-out.json"
        success = invoke_gate(valid, output)
        assert success.returncode == 0, success.stderr
        receipt = json.loads(output.read_text())
        assert receipt["status"] == "READY_FOR_OWNER_AUDIO_VISUAL_CHECK"
        assert receipt["input_sha256"] == hashlib.sha256(
            valid.read_bytes()).hexdigest()
        assert receipt["input_bytes_bounded_and_unique_fields"] is True
        bad = malformed_saved_payloads(root, example())
        bad += list(unsafe_saved_paths(root, valid))
        for name, path in bad:
            output = root / (name + "-should-not-exist.json")
            attempt = invoke_gate(path, output)
            assert attempt.returncode != 0, (name, attempt.stderr)
            assert not output.exists(), name
    return 1 + len(bad)


def static_safety(module):
    """Confirm the gate contains no live client or control functions."""
    source = Path(module.__file__).read_text()
    assert "urllib" not in source and "aioesphomeapi" not in source
    assert "button_command" not in source and "subprocess" not in source
    assert "release_415_promoted" in source
    return 3


def main():
    """Report focused PASS without contacting the physical panel."""
    module = get_module()
    volts = voltage_evidence_cases(module)
    strict = strict_json_cli_cases()
    total = (negative_cases(module) + expired_evidence_cases(module)
             + positive_cases(module) + owner_timestamp_cases(module)
             + static_safety(module) + volts + strict)
    print("SPOTIFY_RESTORATION_STRICT_JSON_CLI_NATIVE=PASS "
          f"cases={strict} no_network=1")
    print("SPOTIFY_POWER_RESTORATION_VOLTAGE_WINDOW_NATIVE=PASS "
          f"cases={volts} no_network=1")
    print("SPOTIFY_POWER_RECOVERY_OFFLINE_GATE_NATIVE=PASS "
          f"checks={total} network=none")


if __name__ == "__main__":
    main()
