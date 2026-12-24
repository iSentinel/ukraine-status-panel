#!/usr/bin/env python3
"""Check exact .456 Home+Power atomic YAML and host-source functional guards."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/derive-r43305-power-view456.py"
TARGET = ROOT / ("firmware/ukraine-status-panel-power-view-"
                 "full-preview-0.115.456-dev.yaml")
PINS = {
    "firmware/ukraine-status-panel-power-view-full-preview-0.115.456-dev.yaml":
        "feedcbe7ec1765d96dd0ce291b1a39b697fcdd7ff968aaf8c2009a9412398998",
    "migrations/r43305-power-view456/components/usp_outage/outage_client.cpp":
        "497a234b00bd4e701ee5ea4a717e81ced6c1df30fd99805b66153492cf0339df",
    "migrations/r43305-power-view456/components/usp_outage/outage_client.h":
        "7dc58bc42e4e909cae0faf66bb160417195edfd7f6e11b18762db9b5c95432ee",
    "include/usp_power_atomic_text456.h":
        "1d1534a8e2223a020a13eed70a4000f86ccfed5d83c0c5c542ebb6c51c304fa1",
}


def derived() -> str:
    """Load deterministic source-only generator without file modifications."""
    spec = importlib.util.spec_from_file_location("power456_source", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.derived()


def pins() -> None:
    """Guard all new source files and the isolated parent revisions."""
    for name, expected in PINS.items():
        if sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Unreviewed Power 456 source changed: " + name)
    parent = ROOT / ("firmware/ukraine-status-panel-power-view-"
                     "home-preview-0.115.455-dev.yaml")
    if sha256(parent.read_bytes()).hexdigest() != (
            "64407f48ab00391ffa0909f1122cdd6f45e95c3a1c90259ce96c67cf49fd580a"):
        raise ValueError("Home 455 parent source changed")


def section(text: str, first: str, last: str) -> str:
    """Select exactly one script body for generation-consistency checks."""
    start = text.index("  - id: " + first + "\n")
    end = text.index("  - id: " + last + "\n", start)
    return text[start:end]


def require(text: str, expected: str) -> None:
    """Assert source edits are exact and both screen scripts are single-frame."""
    if text != expected:
        raise ValueError("Unreviewed source-only .456 diff")
    home = section(text, "refresh_dashboard_outage_ui",
                   "refresh_dashboard_history_ui")
    power = section(text, "refresh_outage_ui", "refresh_history_ui")
    for name, body in (("Home", home), ("Power", power)):
        if (body.count("id(outage_client).") != 1
                or body.count("power_view_frame()") != 1
                or body.count("      - lambda: |-") != 1
                or body.count("      - delay: 1ms") != 1
                or "view.timeline" not in body):
            raise ValueError(name + " uses independent outage reads")
    for marker in ("id(i18n_043)", "id(i18n_044)",
                   "id(power_outage_next_label)",
                   "id(power_outage_updated_label)",
                   "id(power_outage_refresh_button)",
                   "usp_power_atomic_text456::provider_color(view)",
                   "usp_outage_segments::render_frame("):
        if marker not in power:
            raise ValueError("Power UI widget/quality omitted: " + marker)


def mutations(text: str, expected: str) -> int:
    """Reject seven specific profile and Power-state regressions."""
    changes = (
        ('  firmware_version: "0.115.456-dev"',
         '  firmware_version: "0.115.454-dev"'),
        ("../migrations/r43305-power-view456/components",
         "../migrations/r43305-power-view/components"),
        ("    - include/usp_power_atomic_text456.h\n", ""),
        ("usp_power_atomic_text456::provider_color(view)", "0x4ADE80"),
        ("id(power_outage_next_label)", "id(power_outage_group_label)"),
        ("id(power_outage_updated_label)", "id(i18n_043)"),
        ("const auto next = usp_power_atomic_text456::next(view, minute, lang);",
         "const auto next = id(outage_client).group_label();"),
    )
    count = 0
    for before, after in changes:
        if text.count(before) != 1:
            raise ValueError("Power .456 mutation anchor changed")
        try:
            require(text.replace(before, after), expected)
        except ValueError:
            count += 1
    return count


def host() -> None:
    """Run independent C++ source and language tests without ESP32 compilation."""
    native = ROOT / "tests/r43305-power-view456-native.py"
    tested = subprocess.run(
        [str(ROOT / "../.qa-venv/bin/python3"), str(native)],
        cwd=ROOT, capture_output=True, text=True, timeout=85,
    )
    if tested.returncode:
        raise ValueError("Atomic C++ host test failed")
    with TemporaryDirectory(prefix="r43305-power456-ui-") as name:
        binary = Path(name) / "text"
        command = [shutil.which("g++") or "g++", "-std=c++17",
                   "-O1", "-Wall", "-Wextra", "-Werror",
                   "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                   "-I", str(ROOT / "include"),
                   str(ROOT / "tests/r43305-power-atomic-text456-native.cpp"),
                   "-o", str(binary)]
        subprocess.run(command, check=True, capture_output=True, timeout=70)
        result = subprocess.run([str(binary)], capture_output=True,
                                text=True, timeout=20)
        if result.returncode or "R43305_POWER_TEXT456=PASS" not in result.stdout:
            raise ValueError("Localized Power host test failed")


def main() -> None:
    """Require source-only integration and never infer a flashed release."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    pins()
    text = TARGET.read_text()
    expected = derived()
    require(text, expected)
    if mutations(text, expected) != 7:
        raise ValueError("A Power .456 source mutation was not rejected")
    host()
    logger.info("R43305_FULL456=SOURCE_ONLY_PASS"
                " home=ONE_VIEW power=ONE_VIEW mutations=7"
                " full_build=NOT_RUN physical=NO_GO ota=0")


if __name__ == "__main__":
    main()
