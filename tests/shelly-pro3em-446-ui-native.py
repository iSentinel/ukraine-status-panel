#!/usr/bin/env python3
"""Check the .446 three-phase screen/UI routes never claim stale voltage."""

import argparse
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel-pro3em-fresh-preview-0.115.446-dev.yaml"


def verify(text: str) -> None:
    """Require exact L1/L2/L3 diagnostics and gated Power status."""
    phases = ("L1", "L2", "L3")
    metrics = ("voltage", "current", "power", "apparent_power",
               "pf", "frequency")
    for index, phase in enumerate(phases):
        for metric in metrics:
            marker = f"id: web_shelly_ch{index}_{metric}"
            if marker not in text:
                raise ValueError("Missing phase entity: " + marker)
        value = f"const auto c = id(shelly_em_client).channel({index});"
        if text.count(value) < len(metrics):
            raise ValueError("Wrong phase routing: " + phase)
        if f'Shelly {phase} Voltage' not in text:
            raise ValueError("Wrong phase label: " + phase)
    for marker in (
        '"SHELLY OFFLINE"', '"SHELLY ERROR"',
        "if (!channel.valid)", "if (!shelly.reachable)",
        'channel.warning ? " WARN" : ""',
        '"L1 %.0f · L2 %.0f · L3 %.0f V · %.2f Hz"',
        "const auto shelly = id(shelly_em_client).snapshot();",
    ):
        if marker not in text:
            raise ValueError("Missing fail-closed Power UI: " + marker)


def negative(text: str) -> int:
    """Detect accidental loss of phase or warning in a future revision."""
    changes = (
        text.replace('id: web_shelly_ch2_voltage',
                     'id: web_shelly_ch1_voltage'),
        text.replace('channel.warning ? " WARN" : ""', '""'),
        text.replace('"SHELLY OFFLINE"', '"SHELLY ONLINE"'),
        text.replace('if (!channel.valid)', 'if (false)'),
    )
    for mutated in changes:
        try:
            verify(mutated)
        except ValueError:
            continue
        raise AssertionError("Unsafe Power UI mutation accepted")
    return len(changes)


def main() -> None:
    """Inspect candidate source only; never send touch/device actions."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    text = YAML.read_text()
    verify(text)
    count = negative(text)
    logger.info("SHELLY_PRO3EM_446_UI=PASS three_phases=3 "
                "metrics_per_phase=6 negative_mutations={} ota=0", count)


if __name__ == "__main__":
    main()
