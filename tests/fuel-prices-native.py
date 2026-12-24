#!/usr/bin/env python3
"""Test the fuel price reader on a desktop computer.

Builds tests/fuel-prices-native.cpp with components/usp_fuel and runs it.
No panel and no internet are needed for the built-in checks.

Optionally pass saved Minfin pages to check the real site layout, e.g.:
    curl -sSL -o poltava.html \\
        https://index.minfin.com.ua/ua/markets/fuel/reg/poltavskaya/
    python3 tests/fuel-prices-native.py poltava.html
"""

import argparse
from pathlib import Path

from native_cpp_test import ROOT, run_native_test


def main():
    """Read the optional page files and run the test."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "pages", nargs="*", type=Path,
        help="saved Minfin regional pages (HTML) to read as well")
    args = parser.parse_args()
    source = ROOT / "components/usp_fuel"
    run_native_test(
        "fuel-prices",
        [ROOT / "tests/fuel-prices-native.cpp",
         source / "fuel_table_scanner.cpp"],
        [source],
        [str(page.resolve()) for page in args.pages])


if __name__ == "__main__":
    main()
