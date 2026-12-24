#!/usr/bin/env python3
"""Verify the original 48px change and preserve its two current widgets."""

import argparse
from pathlib import Path

from loguru import logger

ROOT = Path.cwd() if Path("firmware").is_dir() else Path(__file__).resolve().parents[1]
SOURCE = ROOT / ("artifacts/review433-settings-hitboxes-20261118/"
                 "prechange/firmware-source.before.yaml")


def block(source: str, kind: str, name: str) -> str:
    """Extract one widget including its action and geometry."""
    marker = f"\n          - {kind}:\n              id: {name}\n"
    assert source.count(marker) == 1, name
    start = source.index(marker)
    end = source.find("\n          - ", start + len(marker))
    return source[start:] if end == -1 else source[start:end]


def verify(reference: str, candidate: str) -> None:
    """Require larger hitboxes and otherwise byte-identical source."""
    changes = {
        "alarms_sound_toggle": (
            "              y: 484\n              width: 220\n              height: 44",
            "              y: 478\n              width: 220\n              height: 48",
        ),
        "backlight_slider": (
            "              width: 420\n              height: 32",
            "              width: 420\n              height: 48",
        ),
    }
    legacy = 'id(settings_sound_title), usp_settings_sections::name(lang, 3));'
    active = ('id(settings_sound_title), '
              'usp_settings_sound_titles::interface_title(lang));')
    token = '    - include/usp_settings_sound_titles.h\n'
    assert candidate.count(active) == 1 and candidate.count(token) == 1
    rebuilt = candidate.replace(active, legacy).replace(token, '')
    for name, (old, new) in changes.items():
        kind = "slider" if name == "backlight_slider" else "button"
        before, after = block(reference, kind, name), block(candidate, kind, name)
        assert before.count(old) == 1 and after.count(new) == 1
        assert before.replace(old, new) == after
        assert "on_release:" in after or "on_click:" in after
        rebuilt = rebuilt.replace(after, before)
    assert rebuilt == reference, "Unrelated firmware changes found"


def geometry(candidate: str) -> None:
    """Confirm rectangles remain on the 1024x600 LCD without overlap."""
    for kind, name, x, y, width, height in (
        ("button", "alarms_sound_toggle", 760, 478, 220, 48),
        ("slider", "backlight_slider", 520, 430, 420, 48),
    ):
        fragment = block(candidate, kind, name)
        for field, value in zip(("x", "y", "width", "height"),
                                (x, y, width, height)):
            assert f"              {field}: {value}\n" in fragment
        assert 0 <= x and 0 <= y and x + width <= 1024
        assert y + height <= 526
    logger.info("R43313_HITBOX_PILOT=PASS widgets=2 min48 geometry=1 "
                "actions_unchanged=1")


def main() -> None:
    """Operate on candidate files only, never the panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--candidate", type=Path,
                        help="Check a specific historical hitbox candidate")
    args = parser.parse_args()
    archived = ROOT / (
        "artifacts/review433-settings-feedback-20261118/"
        "ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml.before"
    )
    candidate = (args.candidate or archived).read_text()
    verify(args.source.read_text(), candidate)
    if args.candidate is not None:
        geometry(candidate)
        return
    active = (ROOT / "firmware/ukraine-status-panel-outage-redraw-"
              "r2-source-0.115.433-dev.yaml").read_text()
    for kind, name in (("button", "alarms_sound_toggle"),
                       ("slider", "backlight_slider")):
        assert block(candidate, kind, name) == block(active, kind, name), name
    geometry(active)


if __name__ == "__main__":
    main()
