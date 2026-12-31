#!/usr/bin/env python3
"""Check what the panel shows when alert services fail one after another.

Takes the real functions that fill the alert snapshot from the client, joins
them with the real rules of the map and plays a failure of each service.
Needs g++. No device or network is used.
"""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "components/usp_neptun"
FUNCTIONS = (
    "FetchEnd NeptunClient::fetch_alert_list_(",
    "int NeptunClient::fetch_kyiv_level_(",
    "void NeptunClient::store_list_(",
    "void NeptunClient::store_kyiv_(",
    "bool NeptunClient::fetch_alerts_(",
)


def cut(text: str, start: str, end: str) -> str:
    """Copy the text from `start` to the end of the first `end`."""
    first = text.index(start)
    return text[first:text.index(end, first) + len(end)]


def test_source() -> str:
    """Put the real code of the client into the test program."""
    client = (COMPONENT / "neptun_client.cpp").read_text(encoding="utf-8")
    header = (COMPONENT / "neptun_client.h").read_text(encoding="utf-8")
    functions = "\n".join(cut(client, name, "\n}\n") for name in FUNCTIONS)
    snapshot = cut(header, "  struct Snapshot {", "\n  };\n")
    template = (ROOT / "tests/alert-snapshot-native.cpp").read_text(
        encoding="utf-8")
    return (template.replace("\nSNAPSHOT\n", "\n" + snapshot)
            .replace("\nMETHODS\n", "\n" + functions))


def main() -> None:
    """Compile with memory checks and run the cases."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-alert-snapshot-") as directory:
        source = Path(directory) / "test.cpp"
        binary = Path(directory) / "test"
        source.write_text(test_source(), encoding="utf-8")
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             "-I", str(COMPONENT), "-I", str(ROOT / "include"), str(source),
             str(COMPONENT / "neptun_alert_parser.cpp"),
             "-o", str(binary)],
            check=True)
        result = subprocess.run([str(binary)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    logger.info("{}", result.stdout.strip())


if __name__ == "__main__":
    main()
