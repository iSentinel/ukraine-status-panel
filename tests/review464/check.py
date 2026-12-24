"""Run the .464 host regression with test storage and synthetic temperatures."""

import argparse
import subprocess
import tempfile
from pathlib import Path

from loguru import logger


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ALARM = ROOT / "migrations/review464/components/usp_alarm"
MOCK = ROOT / "tests/alarm_host/alarm-nvs-mock.cpp"


def run_case(name, files, directory):
    """Compile the candidate source, then require a clean process exit."""
    binary = directory / name
    includes = [ALARM, ROOT / "include", ROOT / "tests/alarm_host/shims"]
    # The historical host NVS shim defines only OK, FAIL and NOT_FOUND.
    command = ["g++", "-DESP_ERR_NVS_INVALID_LENGTH=0x110c", "-std=c++17", "-Wall", "-Wextra", "-Werror",
               "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
    for folder in includes:
        command.extend(["-I", str(folder)])
    subprocess.run(command + list(map(str, files)) + ["-o", str(binary)],
                   check=True)
    subprocess.run([str(binary)], check=True)
    logger.info("{} passed", name)


def main():
    """Exercise the previous alarm scenarios and the review regressions."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    support = [ALARM / "alarm_manager.cpp", MOCK]
    with tempfile.TemporaryDirectory() as name:
        directory = Path(name)
        run_case("restore", [HERE / "alarm_restore.cpp", *support], directory)
        run_case("prior", [ROOT / "tests/alarm-manager-native.cpp", *support],
                 directory)
        run_case("length", [HERE / "alarm_blob_size.cpp"], directory)
        run_case("range", [HERE / "hourly_range.cpp"], directory)


if __name__ == "__main__":
    main()
