#!/usr/bin/env python3
"""Check .446 Pro3EM freshness against disconnect and clock rollover."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "components/usp_shelly_pro3em_fresh"
TEST = ROOT / "tests/shelly-pro3em-freshness-native.cpp"


def compile_test(output: Path, include: Path) -> None:
    """Compile the actual embedded helper under UBSan."""
    args = [
        shutil.which("g++") or "g++", "-std=c++17", "-Wall",
        "-Wextra", "-Werror", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", "-I", str(include),
        str(TEST), "-o", str(output),
    ]
    subprocess.run(args, check=True, capture_output=True,
                   text=True, timeout=80)


def verify_wiring() -> None:
    """Require each getter to use one fail-closed snapshot path."""
    source = (COMPONENT / "shelly_pro3em_client.cpp").read_text()
    signatures = (
        "sample_is_fresh(millis(), result.last_success_ms, 20000,",
        "result.complete = false;",
        "result.reachable = false;",
        "result.channels = {};",
        "return this->snapshot().complete;",
        "return this->snapshot().reachable;",
        "const auto state = this->snapshot();",
        "last_success_ms = next.complete ? millis() : 0;",
    )
    for marker in signatures:
        if marker not in source:
            raise ValueError("Freshness guard is not wired: " + marker)


def run_case(name: str, include: Path, folder: Path) -> bool:
    """Return whether this exact helper passes all assertions."""
    binary = folder / name
    compile_test(binary, include)
    result = subprocess.run(
        [str(binary)], capture_output=True, text=True, timeout=30)
    if name == "normal":
        assert result.returncode == 0, result.stderr
        assert "PRO3EM_FRESHNESS_NATIVE=PASS checks=8" in result.stdout
    else:
        assert result.returncode != 0
    return result.returncode == 0


def main() -> None:
    """Never contact physical ESP32 or Shelly during local checks."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify_wiring()
    with TemporaryDirectory(prefix="usp-pro3em-fresh-") as directory:
        folder = Path(directory)
        assert run_case("normal", COMPONENT, folder)
        source = (COMPONENT / "pro3em_freshness.h").read_text()
        old = "return network_online && limit_ms > 0 &&"
        assert source.count(old) == 1
        mutant = folder / "mutant"
        mutant.mkdir()
        (mutant / "pro3em_freshness.h").write_text(
            source.replace(
                old, "return (network_online || !network_online) && "
                     "limit_ms > 0 &&"))
        assert not run_case("negative-network-bypass", mutant, folder)
    logger.info("PRO3EM_FRESHNESS_NATIVE=PASS checks=8 "
                "bypass_mutation=DETECTED_PASS ota=0")


if __name__ == "__main__":
    main()
