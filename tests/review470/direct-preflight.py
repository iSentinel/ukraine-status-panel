#!/usr/bin/env python3
"""Fail-closed static Direct gate tests with no provider calls."""

import argparse
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT / "scripts/ai-quota-direct-preflight.py"))
VERSION = "0.115.470-dev"


def rejects(action):
    """Require explicit input rejection rather than partial evidence."""
    try:
        action()
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError("unsafe input was accepted")


def samples():
    """Create a bounded synthetic heap timeline."""
    return [{"version": VERSION, "services_invoked": 0, "values": {
        name: 15000 if "Largest" in name else 27000
        for name in API["METRICS"]}} for _ in range(4)]


def run():
    """Verify actual flags remain NO_GO even with a hypothetical secure image."""
    with TemporaryDirectory() as tmp:
        file = Path(tmp) / "samples.jsonl"
        rows = samples()
        file.write_text("\n".join(json.dumps(x) for x in rows))
        snapshot = API["observations"](file, VERSION)
        assert snapshot["samples"] == 4
        original = {k: True for k in API["TLS_FLAGS"]}
        original.update({k: False for k in API["SECURITY_FLAGS"]})
        report = API["evaluate"](original, snapshot, VERSION)
        assert report["status"] == "NO_GO"
        assert not report["credential_storage_ready"]
        assert not report["credential_storage_configured"]
        assert report["tls_build_support"]
        secured = dict(original)
        secured.update({k: True for k in API["SECURITY_FLAGS"]})
        future = API["evaluate"](secured, snapshot, VERSION)
        assert future["status"] == "NO_GO"
        assert future["credential_storage_configured"]
        assert not future["credential_storage_ready"]
        bad = samples()
        bad[0]["values"]["Internal Heap Free"] = -1
        file.write_text("\n".join(json.dumps(x) for x in bad))
        rejects(lambda: API["observations"](file, VERSION))
        bad = samples()
        bad[0]["version"] = "0.115.469-dev"
        file.write_text("\n".join(json.dumps(x) for x in bad))
        rejects(lambda: API["observations"](file, VERSION))
        bad = samples()
        bad[0]["services_invoked"] = 1
        file.write_text("\n".join(json.dumps(x) for x in bad))
        rejects(lambda: API["observations"](file, VERSION))
        file.write_text("{}\n")
        rejects(lambda: API["observations"](file, VERSION))
    logger.info("DIRECT_PREFLIGHT_NATIVE=PASS positives=3 negatives=4 no_network")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
