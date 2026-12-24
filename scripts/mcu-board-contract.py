#!/usr/bin/env python3
"""Check the audited 7B hardware contract without contacting the device."""

import argparse
import json
from pathlib import Path
from typing import Any

from loguru import logger
import yaml


class UniqueLoader(yaml.BaseLoader):
    """Retain BaseLoader scalars and reject ambiguous mapping keys."""

    def construct_mapping(self, node: yaml.MappingNode,
                          deep: bool = False) -> dict:
        """Check mapping keys without exposing configuration values."""
        seen = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode):
                raise ValueError("Non-scalar YAML key")
            if key.value in seen:
                raise ValueError("Duplicate YAML key")
            seen.add(key.value)
        return super().construct_mapping(node, deep=deep)


def load(path: Path) -> dict:
    """Read YAML without resolving secret tags or duplicate keys."""
    data = yaml.load(path.read_text(), Loader=UniqueLoader)
    if not isinstance(data, dict):
        raise ValueError("Invalid configuration root")
    return data


def items(value: Any) -> list:
    """Support single mapping and list-based ESPHome component syntax."""
    return value if isinstance(value, list) else [value]


def select(data: dict, section: str, identifier: str) -> dict:
    """Find an unambiguous component ID."""
    components = items(data[section])
    if any(not isinstance(row, dict) for row in components):
        raise ValueError("Invalid component mapping")
    rows = [row for row in components if row.get("id") == identifier]
    if len(rows) != 1:
        raise ValueError(section)
    return rows[0]


def pin(value: Any) -> Any:
    """Normalize explicit GPIOs, keeping the expander's distinct namespace."""
    if isinstance(value, dict):
        if "waveshare_io_ch32v003" in value:
            return f'{value["waveshare_io_ch32v003"]}:{value["number"]}'
        return value["number"]
    return value


def snapshot(data: dict) -> dict:
    """Extract fixed board properties, not credentials or service configuration."""
    lcd = select(data, "display", "panel")
    touch = select(data, "touchscreen", "panel_touch")
    bus = select(data, "i2c", "bus_a")
    hub = select(data, "waveshare_io_ch32v003", "wave_hub")
    sensor = select(data, "sensor", "environment_sht4x")
    buzzer = select(data, "output", "buzzer_pwm")
    keys = ("platform", "dimensions", "color_order", "pclk_frequency",
            "pclk_inverted", "data_pins", "hsync_pulse_width", "hsync_back_porch",
            "hsync_front_porch", "vsync_pulse_width", "vsync_back_porch",
            "vsync_front_porch")
    result = {k: lcd[k] for k in keys}
    result.update({k: pin(lcd[k]) for k in
                   ("de_pin", "pclk_pin", "hsync_pin", "vsync_pin", "reset_pin")})
    result.update(flash=data["esp32"]["flash_size"], psram=data["psram"],
                  framework=data["esp32"]["framework"]["type"],
                  board=data["esp32"]["board"],
                  bus=[bus[k] for k in ("sda", "scl", "frequency")],
                  hub=[hub[k] for k in ("address", "i2c_id")],
                  touch=[touch["platform"], pin(touch["interrupt_pin"]),
                         pin(touch["reset_pin"]), touch["i2c_id"],
                         touch["update_interval"]],
                  sensor=[sensor[k] for k in
                          ("platform", "address", "i2c_id", "update_interval")],
                  buzzer=[buzzer["platform"], pin(buzzer["pin"]), buzzer["frequency"]],
                  gates={name: pin(select(data, "switch", name)["pin"]) for name in
                         ("lcd_vdd_enable", "backlight_gate", "usb_can_select")},
                  lvgl_depth=items(data["lvgl"])[0]["color_depth"])
    return result


def expected() -> dict:
    """Fixed reviewed configuration, deliberately independent of candidate YAML."""
    return {
        "platform": "mipi_rgb", "dimensions": {"width": "1024", "height": "600"},
        "color_order": "RGB", "pclk_frequency": "20MHz", "pclk_inverted": "true",
        "data_pins": {k: [f"GPIO{i}" for i in v] for k, v in
                      {"red": [1, 2, 42, 41, 40], "green": [39, 0, 45, 48, 47, 21],
                       "blue": [14, 38, 18, 17, 10]}.items()},
        "hsync_pulse_width": "162", "hsync_back_porch": "152",
        "hsync_front_porch": "48", "vsync_pulse_width": "45",
        "vsync_back_porch": "13", "vsync_front_porch": "3",
        "de_pin": "GPIO5", "pclk_pin": "GPIO7", "hsync_pin": "GPIO46",
        "vsync_pin": "GPIO3", "reset_pin": "wave_hub:3", "flash": "16MB",
        "psram": {"mode": "octal", "speed": "80MHz"}, "framework": "esp-idf",
        "board": "esp32-s3-devkitc-1", "bus": ["GPIO8", "GPIO9", "400kHz"],
        "hub": ["0x24", "bus_a"],
        "touch": ["gt911", "GPIO4", "wave_hub:1", "bus_a", "50ms"],
        "sensor": ["usp_optional_sht4x", "0x44", "bus_a", "30s"],
        "buzzer": ["ledc", "GPIO6", "2kHz"],
        "gates": {"lcd_vdd_enable": "wave_hub:6", "backlight_gate": "wave_hub:2",
                  "usb_can_select": "wave_hub:5"}, "lvgl_depth": "16",
    }


def check(data: dict) -> list[str]:
    """Return only names of mismatched properties; do not print YAML secrets."""
    actual, reference = snapshot(data), expected()
    return sorted(k for k in reference if actual.get(k) != reference[k])


def main() -> int:
    """Read a candidate and return a reproducible PASS or FAIL."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        issues = check(load(args.config))
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError):
        logger.error("MCU_BOARD_CONTRACT=FAIL invalid configuration")
        return 1
    report = {"status": "FAIL" if issues else "PASS",
              "mismatches": issues, "properties": len(expected()),
              "frame_bytes": 1024 * 600 * 2,
              "physical_acceptance": False}
    if args.output:
        with args.output.open("x") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
    logger.info("MCU_BOARD_CONTRACT={} properties={} mismatch={}",
                report["status"], report["properties"], issues)
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
