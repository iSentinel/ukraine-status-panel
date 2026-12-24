#!/usr/bin/env python3
"""Synthetic fixtures for the Copilot account and billing projections."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import runpy

from loguru import logger


ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT / "scripts/ai-quota466-copilot.py"))
NOW = int(datetime(2026, 11, 23, tzinfo=timezone.utc).timestamp())


def sdk(**changes):
    """Create a synthetic monthly account quota."""
    item = dict(entitlementRequests=100, usedRequests=25,
                remainingPercentage=75, resetDate="2026-12-01T00:00:00Z")
    item.update(changes)
    return {"result": {"quotaSnapshots": {"premium_interactions": item}}}


def bill(**changes):
    """Create an individual user billing report from documented fields."""
    item = dict(product="Copilot AI Credits", sku="AI Credit",
                unitType="ai-credits", model="fixture-model", grossQuantity=25)
    item.update(changes)
    return {"user": "fixture-user", "timePeriod": {"year": 2026, "month": 11},
            "usageItems": [item]}


def reject(action):
    """Count a failure closed, never a silently fabricated value."""
    try:
        action()
    except (ValueError, TypeError):
        return 1
    raise AssertionError("invalid quota accepted")


def positives():
    """Verify provider slot, monthly duration, percentage and real zero."""
    project = API["sdk_project"]
    billing = API["billing_project"]
    out = project(sdk(), NOW, NOW)[0]
    assert out["provider_index"] == 3 and out["window_index"] == 0
    assert out["remaining_percent"] == 75 and out["window_minutes"] == 43200
    assert out["reset_at"] == NOW + 8 * 86400
    assert project(sdk(usedRequests=100, remainingPercentage=0), NOW, NOW)[0][
        "remaining_percent"] == 0
    assert billing(bill(), "fixture-user", 100, NOW, NOW)[0]["remaining_percent"] == 75
    assert billing(bill(grossQuantity=200), "fixture-user", 100, NOW, NOW)[0][
        "remaining_percent"] == 0
    leap = int(datetime(2028, 2, 15, tzinfo=timezone.utc).timestamp())
    assert API["month_window"](leap)[2] == 29 * 1440
    return 5


def negatives():
    """Reject unlimited, inconsistent, ambiguous or unverified quota data."""
    project, billing = API["sdk_project"], API["billing_project"]
    invalid = (sdk(entitlementRequests=-1), sdk(entitlementRequests=0),
               sdk(remainingPercentage=100), sdk(remainingPercentage=True),
               sdk(usedRequests=-1), sdk(resetDate=None),
               sdk(resetDate="2026-12-01"), sdk(resetDate="2026-12-02T00:00:00Z"),
               sdk(remainingPercentage=float("nan")), {"quotaSnapshots": {}})
    n = sum(reject(lambda: project(x, NOW, NOW)) for x in invalid)
    n += reject(lambda: project(sdk(), NOW - 901, NOW))
    for raw, account, allowance in (
        (bill(), "different-user", 100), (bill(), "fixture-user", None),
        (bill(), "fixture-user", 0), (bill(unitType="requests"), "fixture-user", 100),
        (bill(grossQuantity=-1), "fixture-user", 100),
        ({**bill(), "timePeriod": {"year": 2026}}, "fixture-user", 100),
        ({**bill(), "timePeriod": {"year": 2026, "month": 10}}, "fixture-user", 100),
        ({**bill(), "usageItems": []}, "fixture-user", 100),
        ({**bill(), "organization": "org"}, "fixture-user", 100),
        ({**bill(), "usageItems": bill()["usageItems"] * 2}, "fixture-user", 100),
    ):
        n += reject(lambda: billing(raw, account, allowance, NOW, NOW))
    return n


def main():
    """Run local fixtures without GitHub login or Native API access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("AI466_COPILOT_NATIVE=PASS positive={} negative={} network=0",
                positives(), negatives())


if __name__ == "__main__":
    main()
