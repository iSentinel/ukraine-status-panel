#!/usr/bin/env python3
"""Offline synthetic quota tests; no live account or firmware access."""

import argparse
from copy import deepcopy
from pathlib import Path
import runpy

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(ROOT / "scripts/ai-quota-contract.py"))
VALIDATE = API["validate_packet"]
NOW = 1_800_000_000


def row(**changes):
    """Create a synthetic example, not a user's actual usage."""
    base = {
        "provider": "google", "service": "antigravity",
        "scope": "subscription", "account_alias": "fixture",
        "pool_id": "daily", "model_group": None,
        "metric": "percentage", "unit": "percent",
        "used": 25, "remaining": 75, "capacity": 100,
        "observed_at": NOW - 60, "reset_at": NOW + 3600,
        "source": "official_cli", "confidence": "reported",
        "state": "available",
    }
    return dict(base, **changes)


def packet(*rows):
    """Wrap independent windows in the bounded v1 envelope."""
    return {"schema": 1, "windows": list(rows)}


def valid_cases():
    """Preserve units, missing denominators and source freshness."""
    good = VALIDATE(packet(row()), NOW)["windows"][0]
    assert good["remaining"] == 75 and good["state"] == "available"
    reset = VALIDATE(packet(row(reset_at=NOW)), NOW)["windows"][0]
    assert reset["state"] == "reset_pending" and reset["remaining"] == 75
    stale = VALIDATE(packet(row(observed_at=NOW - 901)), NOW)["windows"][0]
    assert stale["state"] == "stale"
    balance = row(provider="deepseek", service="api", scope="key",
                  metric="currency", unit="USD", used=None,
                  remaining=12.5, capacity=None, reset_at=None)
    result = VALIDATE(packet(balance), NOW)["windows"][0]
    assert result["remaining"] == 12.5 and result["capacity"] is None
    unknown = row(state="unsupported", used=None, remaining=None,
                  capacity=None, reset_at=None)
    assert VALIDATE(packet(unknown), NOW)["windows"][0]["remaining"] is None
    local = row(source="manual", confidence="estimated")
    assert VALIDATE(packet(local), NOW)["windows"][0]["state"] == "estimated"
    other = row(service="gemini-apps", pool_id="weekly")
    assert len(VALIDATE(packet(row(), other), NOW)["windows"]) == 2
    exhausted = row(state="exhausted", used=100, remaining=0)
    assert VALIDATE(packet(exhausted), NOW)["windows"][0]["remaining"] == 0
    unlimited = row(state="unlimited", used=None, remaining=None,
                    capacity=None, reset_at=None)
    assert VALIDATE(packet(unlimited), NOW)["windows"][0]["state"] == "unlimited"
    return 9


def reject(candidate):
    """Require malformed or unsafe inputs to fail closed."""
    try:
        VALIDATE(candidate, NOW)
    except (ValueError, TypeError):
        return 1
    raise AssertionError("Malformed input was accepted")


def invalid_cases():
    """Exercise wrong types, ranges, credential fields and duplicates."""
    mutations = (
        {"remaining": -1}, {"remaining": float("nan")},
        {"used": True}, {"remaining": 101}, {"capacity": 0},
        {"remaining": 90}, {"metric": "currency", "unit": "percent"},
        {"source": "manual"}, {"observed_at": NOW + 31},
        {"observed_at": True}, {"reset_at": NOW + 367 * 86400},
        {"account_alias": "email@example.org"},
        {"state": "unsupported"}, {"state": "exhausted"},
        {"scope": "unknown"}, {"provider": "not valid"},
        {"access_token": "synthetic-secret"}, {"used": None, "remaining": None},
    )
    count = sum(reject(packet(row(**change))) for change in mutations)
    count += reject(packet(row(), deepcopy(row())))
    count += reject({"schema": True, "windows": []})
    count += reject(packet(*[row(pool_id=str(i)) for i in range(65)]))
    count += reject({"schema": 1, "windows": [], "cookies": "fixture"})
    return count


def main():
    """Print a reproducible offline test count."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    positives, negatives = valid_cases(), invalid_cases()
    assert (positives, negatives) == (9, 22)
    logger.info("AI_QUOTA_NATIVE=PASS positive={} negative={} network=0",
                positives, negatives)


if __name__ == "__main__":
    main()
