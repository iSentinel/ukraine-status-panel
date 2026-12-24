#!/usr/bin/env python3
"""Test a single locked outage frame and actual LVGL segment renderer."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def compile_case(source, binary, include_dirs):
    """Use strict native C++ with address and undefined behavior checks."""
    command = [
        shutil.which("g++") or "g++", "-std=c++17",
        "-Wall", "-Wextra", "-Werror", "-pthread",
        "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
    ]
    for directory in include_dirs:
        command += ["-I", str(directory)]
    subprocess.run(command + [str(source), "-o", str(binary)], check=True)
    result = subprocess.run([str(binary)], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    logger.info("{}", result.stdout.strip())


def main():
    """Bind tests to a chosen source checkout or an isolated staging area."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path)
    args = parser.parse_args()
    components = args.source_dir or ROOT / "components/variants/qr433"
    client = (components / "outage_client.cpp").read_text() if args.source_dir \
        else (ROOT / "components/usp_outage/outage_client.cpp").read_text()
    start = client.index("OutageClient::TodaySlotFrame OutageClient::today_slot_frame() const {")
    end = client.index("size_t OutageClient::today_slot_count() const", start)
    method = client[start:end]
    fixtures = args.source_dir or ROOT / "tests/outage_frame"
    with TemporaryDirectory(prefix="r433-outage-frame-") as directory:
        root = Path(directory)
        compiled = root / "frame.cpp"
        compiled.write_text(
            (fixtures / "outage-client-frame-native.cpp.in").read_text()
            .replace("@METHOD@", method)
        )
        compile_case(compiled, root / "frame", [])
        compile_case(fixtures / "outage-render-native.cpp", root / "render",
                     [fixtures / "shims", components])


if __name__ == "__main__":
    main()
