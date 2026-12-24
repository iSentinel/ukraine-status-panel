#!/usr/bin/env python3
"""Check that wrong network settings cannot cut the panel off.

Needs g++. The address rules are run on this computer; the order of the
steps is checked in the text of the profile.
"""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / (
    "firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
)
RULES = """
#include "usp_network_trial.h"
constexpr uint32_t ip(unsigned a, unsigned b, unsigned c, unsigned d) {
  return a << 24 | b << 16 | c << 8 | d;
}
using usp_network_trial::plausible;
using usp_network_trial::tries;
constexpr uint32_t MASK = ip(255, 255, 255, 0), GATE = ip(10, 0, 5, 1);
static_assert(plausible(ip(10, 0, 5, 23), GATE, MASK));
static_assert(!plausible(ip(10, 0, 6, 23), GATE, MASK));
static_assert(!plausible(GATE, GATE, MASK));
static_assert(!plausible(0, GATE, MASK));
static_assert(!plausible(ip(10, 0, 5, 23), 0, MASK));
static_assert(!plausible(ip(10, 0, 5, 23), GATE, 0));
static_assert(tries(true) < tries(false));
int main() {}
"""


def script(text: str, name: str, following: str) -> str:
    """Return the text of one script of the profile."""
    start = text.index(f"  - id: {name}\n")
    return text[start:text.index(f"  - id: {following}\n", start)]


def check_rules() -> None:
    """The address rules hold; the compiler itself checks them."""
    with TemporaryDirectory(prefix="usp-network-trial-") as folder:
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I",
             str(ROOT / "include"), "-x", "c++", "-", "-o",
             str(Path(folder) / "check")],
            input=RULES, text=True, check=True, timeout=60)


def check_profile() -> None:
    """New Wi-Fi is saved only after it worked; else the old one returns."""
    text = PROFILE.read_text(encoding="utf-8")
    apply = script(text, "apply_network_profile", "apply_network_ip_profile")
    steps = ["wifi->set_sta(sta);", "timeout: 45s", "wifi->save_wifi_sta(",
             "wifi->set_sta(usp_network_trial::trial().before);"]
    places = [apply.index(step) for step in steps]
    assert places == sorted(places)
    assert apply.count("save_wifi_sta(") == 1
    address = script(text, "apply_network_ip_profile", "check_static_gateway")
    assert "usp_network_trial::plausible(" in address
    assert "script.execute: check_static_gateway" in address
    assert "id(web_network_ssid).state == in_use" in text
    check = text[text.index("  - id: check_static_gateway\n"):]
    assert "esp_netif_dhcpc_start(" in check[:3500]


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_rules()
    check_profile()
    logger.info("NETWORK_TRIAL=PASS")
