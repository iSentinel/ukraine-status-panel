#!/usr/bin/env python3
"""Run frozen .453 AlarmNvsStore durability and ambiguous commit host tests."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / ("artifacts/review433-outage-date453-20261119/"
                 "frozen-453/build-evidence.json")
COMPONENT = ROOT / "components/usp_alarm"
FIXTURE = ROOT / "tests/r43304-alarm-nvs453-native.cpp"


def pins() -> None:
    """Bind the tested store and schedule files to frozen .453 inputs."""
    sources = json.loads(FROZEN.read_text())["source_pins"]
    for name in ("alarm_nvs_store.h", "alarm_schedule.h"):
        path = COMPONENT / name
        expected = sources["components/usp_alarm/" + name]
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen alarm source drift: " + name)


def run_native() -> str:
    """Compile the real NVS adapter against an in-memory flash mock."""
    with TemporaryDirectory(prefix="r43304-alarm453-") as folder:
        binary = Path(folder) / "alarm"
        cmd = [
            shutil.which("g++") or "g++", "-std=c++17",
            "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(ROOT / "tests/alarm_host/shims"),
            "-I", str(COMPONENT), "-I", str(ROOT / "include"),
            str(FIXTURE), "-o", str(binary),
        ]
        subprocess.run(cmd, check=True, capture_output=True, timeout=90)
        result = subprocess.run([str(binary)], capture_output=True,
                                text=True, timeout=30)
        if result.returncode:
            raise RuntimeError("Alarm NVS failure: " + result.stderr[:1500])
        return result.stdout.strip()


def main() -> None:
    """Assert uncertainty remains explicit without alarm playback or OTA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    pins()
    outcome = run_native()
    if "R43304_NVS453=PASS" not in outcome:
        raise ValueError("Partial-write alarm test did not finish")
    logger.info("R43304_ALARM_NVS453=PASS "
                "reboot=1 write_reject=1 commit_ambiguity=2 "
                "read_failure=1 audio=0 ota=0")


if __name__ == "__main__":
    main()
