#!/usr/bin/env python3
"""Compile the .430 weather client and verify age and clock boundaries."""

import argparse
import importlib.util
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def main():
    """Run deterministic C++ checks with the production JSON library."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    spec = importlib.util.spec_from_file_location(
        "weather_gate", ROOT / "tests/weather-integrity-native.py"
    )
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    source = ROOT / "components/usp_weather"
    variant = ROOT / "components/variants/qr430/usp_weather"
    fixture = "tests/weather_host/weather-integrity.cpp"
    with TemporaryDirectory(prefix="usp-weather-freshness-") as folder:
        binary = Path(folder) / "check"
        command = gate.compile_command(
            "g++", gate.dependency_path(), binary, True
        )
        command = [
            str(ROOT / "tests/weather_host/weather-observation-freshness.cpp")
            if arg.endswith(fixture)
            else arg.replace(str(source), str(variant))
            for arg in command
        ]
        command.extend(["-I", str(ROOT / "tests/alarm_host/shims")])
        subprocess.run(command, check=True, timeout=60)
        subprocess.run([str(binary)], check=True, timeout=10)
    logger.info("WEATHER_OBSERVATION_FRESHNESS_NATIVE=PASS")


if __name__ == "__main__":
    main()
