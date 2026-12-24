#!/usr/bin/env python3
"""Verify fail-closed fake HTTP-to-region pipeline, never contact network."""

import argparse
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 8, 31, 8, 47, 35, tzinfo=timezone.utc)
CITY = 31
OBLAST = 14


def load(relative, name):
    """Load an exact local test model without importing device runtime."""
    path = ROOT / "tests" / relative
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(rows, active=43):
    """Create a documented-shaped but synthetic snapshot."""
    return {
        "updated_at": "2026-08-31T08:47:35Z",
        "active": active,
        "alerts": rows,
    }


def row(slug, kind, level, parent=None):
    """Build one synthetic region alert with bounded timestamps."""
    item = {
        "slug": slug, "type": kind, "level": level,
        "started_at": "2026-08-31T08:21:06Z",
    }
    if parent:
        item["oblast_slug"] = parent
    return item


def fake_reply(transport, payload, **settings):
    """Wrap a fixture as an in-memory HTTP response."""
    return transport.FakeResponse(json.dumps(payload).encode(), **settings)


def merge_partial(previous, incoming):
    """Accumulate partial threats; no unverified downgrade or all-clear."""
    allowed = {"unknown", "red", "yellow", "mixed"}
    if previous not in allowed or incoming not in allowed:
        raise ValueError("Unknown alert status")
    if previous == "unknown":
        return incoming
    if incoming == "unknown" or previous == incoming:
        return previous
    return "mixed"


def apply_once(transport, envelope, model, previous, response):
    """Apply partial alerts conservatively, preserving last-known warnings."""
    latest = dict(previous)
    try:
        opener = (response if isinstance(response, transport.FailingOpener)
                  else transport.FakeOpener(response))
        body = transport.fetch_with(opener)
        document = envelope.decode_bounded(body)
        shape = envelope.envelope_shape(document)
        states = model.parse_snapshot(document, NOW)
    except ValueError:
        return latest, False
    assert not shape["complete_national_snapshot_verified"]
    assert not shape["may_confirm_all_clear"]
    for region, value in states.items():
        if value != "unknown":
            latest[region] = merge_partial(latest.get(region, "unknown"), value)
    return latest, True


def positive_cases(transport, envelope, model):
    """Preserve an unobserved city alert across safe partial updates."""
    old = {CITY: "red", OBLAST: "yellow"}
    district = row("brovarskii-raion", "district", "yellow", "kyivska")
    city = row("kyiv", "state", "yellow")
    next_state, applied = apply_once(
        transport, envelope, model, old,
        fake_reply(transport, record([district])))
    assert applied and next_state == old
    next_state, applied = apply_once(
        transport, envelope, model, old,
        fake_reply(transport, record([], active=0)))
    assert applied and next_state == old
    next_state, applied = apply_once(
        transport, envelope, model, old,
        fake_reply(transport, record([city])))
    assert applied and next_state == {CITY: "mixed", OBLAST: "yellow"}
    next_state, applied = apply_once(
        transport, envelope, model, old,
        fake_reply(transport, record([city, district])))
    assert applied and next_state == {CITY: "mixed", OBLAST: "yellow"}
    return 4


def partial_recovery_sequence(transport, envelope, model):
    """Keep all known warnings across mixed, missing and failed polls."""
    latest = {CITY: "red", OBLAST: "yellow"}
    events = (
        fake_reply(transport, record([row("kyiv", "state", "yellow")])),
        transport.FakeResponse(status=429),
        fake_reply(transport, record([], active=0)),
        fake_reply(transport, record([row("kyiv", "state", "red")])),
    )
    for event in events:
        latest, _ = apply_once(transport, envelope, model, latest, event)
        assert latest == {CITY: "mixed", OBLAST: "yellow"}
    return len(events)


def rejected_cases(transport, envelope, model):
    """Never replace the stored severity after a transport or schema error."""
    previous = {CITY: "red", OBLAST: "yellow"}
    city = row("kyiv", "state", "yellow")
    wrong = [
        transport.FakeResponse(status=429),
        transport.FakeResponse(status=301),
        transport.FailingOpener(TimeoutError("offline")),
        transport.FailingOpener(transport.URLError("DNS failed")),
        transport.BrokenRead(),
        transport.FakeResponse(body=b"not-json"),
        transport.FakeResponse(body=b'{"active":0,"active":1}'),
        fake_reply(transport, record([row("unknown", "state", "red")])),
        fake_reply(transport, record([city], active=0)),
        fake_reply(transport, record([city]) | {"updated_at": "invalid"}),
        fake_reply(transport, record([city]) | {"alerts": [city] * 301}),
    ]
    for response in wrong:
        result, applied = apply_once(
            transport, envelope, model, previous, response)
        assert not applied and result == previous
    return len(wrong)


def main():
    """Exercise local-only layered models with no connection to a provider."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    transport = load("tryvoha-https-transport-native.py", "tryvoha_transport")
    envelope = load("tryvoha-json-envelope-native.py", "tryvoha_envelope")
    model = load("tryvoha-reference-contract-native.py", "tryvoha_reference")
    good = positive_cases(transport, envelope, model)
    good += partial_recovery_sequence(transport, envelope, model)
    rejected = rejected_cases(transport, envelope, model)
    logger.info(
        "TRYVOHA_OFFLINE_PIPELINE=PASS positive={} negative={} "
        "source_complete=False runtime=NO_GO no_network=True",
        good, rejected)


if __name__ == "__main__":
    main()
