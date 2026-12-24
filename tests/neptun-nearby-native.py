#!/usr/bin/env python3
"""Test the "nearest threat" list on a desktop computer.

Builds tests/neptun-nearby-native.cpp together with the real NEPTUN
parser from components/usp_neptun and runs it. No panel is needed.

Usage:
    python3 tests/neptun-nearby-native.py
"""

import argparse

from native_cpp_test import ROOT, run_native_test


def main():
    """Parse the (empty) command line and run the test."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source = ROOT / "components/usp_neptun"
    run_native_test(
        "neptun-nearby",
        [ROOT / "tests/neptun-nearby-native.cpp",
         source / "neptun_threat_parser.cpp",
         source / "neptun_alert_parser.cpp"],
        [source])


if __name__ == "__main__":
    main()
