#!/usr/bin/env python3
"""Check that the panel finds the Shelly meter after its address changed.

Needs g++. Prints PASS when the rules work and the firmware uses them.
"""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "migrations/review467/components/usp_shelly_pro3em_edge"
PROFILE = ROOT / (
    "firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
)


def check_rules() -> None:
    """Build and run the C++ checks."""
    with TemporaryDirectory(prefix="usp-shelly-address-") as folder:
        program = Path(folder) / "check"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-I", str(CLIENT),
             str(ROOT / "tests/shelly-new-address-native.cpp"),
             "-o", str(program)], check=True, timeout=60)
        subprocess.run([str(program)], check=True, timeout=20)


def check_search() -> None:
    """Another device or a password must never slip into the search."""
    code = (CLIENT / "shelly_pro3em_client.cpp").read_text(encoding="utf-8")
    search = code[code.index("::find_meter_("):code.index("::read_start_(")]
    offer = search.index("this->found_host_ = found.host;")
    for guard in ("found.password.clear();", "!verified_identity(body)",
                  "meter_name_from(body) != name",
                  "request.generation != this->config_generation_"):
        assert 0 < search.find(guard) < offer, guard


def check_profile() -> None:
    """The name survives a restart and the new address is saved."""
    profile = PROFILE.read_text(encoding="utf-8")
    name = profile[profile.index("  - id: shelly_meter_name\n"):][:120]
    assert "restore_value: yes" in name
    assert "set_meter_name(id(shelly_meter_name));" in profile
    assert "id(web_shelly_host).make_call().set_value(address)" in profile


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_rules()
    check_search()
    check_profile()
    logger.info("SHELLY_NEW_ADDRESS=PASS")
