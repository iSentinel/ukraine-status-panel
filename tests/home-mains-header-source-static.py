#!/usr/bin/env python3
"""Verify that the Home mains header uses cached Shelly data."""

import argparse
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel.yaml"


def script_block(text: str, name: str) -> str:
    """Return one YAML script block by its id."""
    marker = f"  - id: {name}\n"
    start = text.index(marker)
    end = text.find("\n  - id: ", start + len(marker))
    return text[start:] if end < 0 else text[start:end]


def verify() -> None:
    """Check the cached-source and no-network header contract."""
    text = YAML.read_text()
    assert "- include/usp_mains_header.h" in text
    header = script_block(text, "refresh_dashboard_mains_header")
    required = (
        "id(shelly_em_client).enabled()",
        "id(shelly_em_client).configured()",
        "id(shelly_em_client).sequence()",
        "id(shelly_em_client).auth_required()",
        "id(shelly_em_client).reachable()",
        "id(shelly_mains_channel)",
        "id(shelly_em_client).channel(index)",
        "usp_mains_header::present(",
        "id(dashboard_top_grid_label)",
    )
    assert all(value in header for value in required)
    assert "request_refresh" not in header
    assert "http://" not in header
    dashboard = script_block(text, "refresh_dashboard_power_ui")
    assert "script.execute: refresh_dashboard_mains_header" in dashboard
    assert "id(dashboard_top_grid_label)" not in dashboard
    shelly = script_block(text, "refresh_shelly_power_ui")
    assert "script.execute: refresh_dashboard_mains_header" in shelly


def main() -> None:
    """Run the source-only regression guard."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify()
    logger.info("HOME_MAINS_HEADER_SOURCE=PASS cached_shelly=1 network_calls=0")


if __name__ == "__main__":
    main()
