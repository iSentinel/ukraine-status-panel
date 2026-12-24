#!/usr/bin/env python3
"""Require Wi-Fi foreground repair without periodic parent invalidation."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware" / "ukraine-status-panel.yaml"
HELPER = ROOT / "firmware" / "include" / "usp_wifi_icon.h"


def section(text: str, start: str, end: str) -> str:
    """Return one YAML script section between stable markers."""
    begin = text.index(start)
    finish = text.index(end, begin + len(start))
    return text[begin:finish]


def main() -> None:
    """Reject unconditional z-order churn in the one-second Wi-Fi refresh."""
    yaml = YAML.read_text()
    helper = HELPER.read_text()
    script = section(yaml, "  - id: refresh_wifi_icon\n", "\n  - id:")

    assert "usp_wifi_icon::ensure_foreground(" in script
    assert "lv_obj_move_foreground(id(dashboard_wifi_badge))" not in script
    assert "lv_obj_move_foreground(bar)" not in script
    assert "inline bool ensure_foreground(" in helper
    assert "lv_obj_get_index(" in helper
    assert "lv_obj_get_child_count(" in helper
    assert "lv_obj_move_foreground(" in helper
    print("WIFI_FOREGROUND_STABILITY_STATIC=PASS guarded_z_order_repair=1")


if __name__ == "__main__":
    main()
