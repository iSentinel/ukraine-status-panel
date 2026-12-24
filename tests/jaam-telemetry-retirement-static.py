#!/usr/bin/env python3
"""Require retired JAAM telemetry UI/state and ESPHome 2026.10.2."""

from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel.yaml"

DEAD_SYMBOLS = (
    "selected_weather_valid",
    "selected_temperature_c",
    "selected_energy_valid",
    "selected_energy_known",
    "selected_energy_status",
    "selected_radiation_valid",
    "selected_radiation_nsv_h",
    "selected_telemetry_sequence",
    "selected_telemetry_updates",
    "selected_temperature_value",
    "selected_radiation_value",
    "selected_grid_value",
    "home_grid_status_label",
    "refresh_selected_telemetry_ui",
)


def check_retirement() -> None:
    """Reject any active JAAM-era selected-region telemetry consumer."""
    text = YAML.read_text()
    for symbol in DEAD_SYMBOLS:
        assert symbol not in text, symbol


def check_toolchain() -> None:
    """Require all executable project guards to pin ESPHome 2026.10.2."""
    for name in ("compile-production.sh", "run-regression.sh", "ci-config-check.sh"):
        text = (ROOT / "scripts" / name).read_text()
        assert "/opt/esphome-2026.10.2/bin/esphome" in text, name
        assert 'EXPECTED_ESPHOME_VERSION="2026.10.2"' in text, name


def main() -> None:
    """Run source-only retirement checks without network or device access."""
    check_retirement()
    check_toolchain()
    logger.info("JAAM_TELEMETRY_RETIREMENT=PASS dead_symbols=0 esphome=2026.10.2")


if __name__ == "__main__":
    main()
