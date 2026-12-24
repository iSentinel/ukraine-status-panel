"""Compile the candidate's real snapshot and commit methods with a test clock."""

import argparse
import subprocess
import tempfile
from pathlib import Path

from loguru import logger


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / "migrations/review465/components/usp_shelly_pro3em_edge"


def fragment(text, first, end):
    """Read the exact source between two declarations."""
    start = text.index(first)
    return text[start:text.index(end, start)]


def actual_source():
    """Replace only the HTTP, RTOS and clock environment with test services."""
    header = (SOURCE / "shelly_pro3em_client.h").read_text()
    cpp = (SOURCE / "shelly_pro3em_client.cpp").read_text()
    phase = fragment(header, "struct EmPhase {", "class ShellyPro3EmClient")
    snapshot = fragment(header, "  struct Snapshot {", "  Snapshot snapshot()")
    support = """
      mutable std::mutex state_mutex_, config_mutex_;
      Snapshot snapshot_{};
      uint64_t config_generation_{0};
      std::atomic<bool> refresh_requested_{false}, update_pending_{false};
      Snapshot snapshot() const;
      void invalidate_locked_();
      void commit_(const Snapshot &, uint64_t);
    };"""
    methods = [
        fragment(cpp, "void ShellyPro3EmClient::invalidate_locked_()",
                 "void ShellyPro3EmClient::set_enabled"),
        fragment(cpp, "ShellyPro3EmClient::Snapshot ShellyPro3EmClient::snapshot()",
                 "void ShellyPro3EmClient::request_refresh"),
        fragment(cpp, "void ShellyPro3EmClient::commit_(", "}  // namespace"),
    ]
    return phase + "struct ShellyPro3EmClient {\n" + snapshot + support + "".join(methods)


def main():
    """Run isolated checks without contacting a meter or touching panel settings."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    fixture = (HERE / "health.cpp.in").read_text()
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        case = folder / "case.cpp"
        case.write_text(fixture.replace("// ACTUAL_TYPES_AND_METHODS", actual_source()))
        binary = folder / "health"
        command = ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                   "-fsanitize=undefined,address", "-I", str(SOURCE),
                   str(case), "-o", str(binary)]
        subprocess.run(command, check=True)
        subprocess.run([str(binary)], check=True)
    logger.info("Shelly reading, expiry, failure, recovery and endpoint change passed")


if __name__ == "__main__":
    main()
