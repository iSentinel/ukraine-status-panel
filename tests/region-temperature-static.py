#!/usr/bin/env python3
"""Guard the Open-Meteo selected-region temperature integration."""

from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel.yaml"
COMP = ROOT / "components/usp_region_temperature"


def need(condition: bool, message: str) -> None:
    """Raise a readable assertion for one source contract."""
    assert condition, message


def check_ui(text: str) -> None:
    """Require only the new temperature row in the selected-region card."""
    need("usp_region_temperature" in text, "component not configured")
    need("region_temperature_value" in text, "temperature UI missing")
    need('text: "Temperature"' in text, "temperature label missing")
    need("selected_temperature_value" not in text, "JAAM label returned")
    need("selected_radiation_value" not in text, "radiation returned")
    need("selected_grid_value" not in text, "grid returned")


def check_transport(client: str, init: str) -> None:
    """Require verified Open-Meteo UTC transport without retired coupling."""
    need("api.open-meteo.com/v1/forecast" in client, "wrong provider")
    need("temperature_2m" in client, "temperature field missing")
    need("timeformat=unixtime" in client, "Unix time contract missing")
    need("timezone=GMT" in client, "UTC contract missing")
    need(
        "usp_network::HttpsTransaction" in client,
        "shared HTTPS gate missing",
    )
    need("esp_crt_bundle_attach" in client, "verified TLS bundle missing")
    need(
        "skip_cert_common_name_check" not in client,
        "hostname bypass present",
    )
    need(
        "require_certificate_bundle" in init,
        "certificate bundle not requested",
    )
    need(
        "selected_radiation" not in client,
        "radiation coupled to temperature",
    )
    need("JAAM" not in client.upper(), "JAAM transport returned")


def main() -> None:
    """Require independent temperature and reject retired provider state."""
    text = YAML.read_text()
    client = (COMP / "region_temperature_client.cpp").read_text()
    init = (COMP / "__init__.py").read_text()
    check_ui(text)
    check_transport(client, init)
    logger.info(
        "REGION_TEMPERATURE_STATIC=PASS provider=open-meteo ui=temp-only"
    )


if __name__ == "__main__":
    main()
