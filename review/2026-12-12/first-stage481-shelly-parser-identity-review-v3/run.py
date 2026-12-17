#!/usr/bin/env python3
"""Extract and qualify the review-only Shelly parser with ArduinoJson."""
import argparse
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import os

PREFACE = """#define ARDUINOJSON_ENABLE_STD_STRING 1
#include <ArduinoJson.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <string>
#include <string_view>
#include <vector>
static_assert(ARDUINOJSON_VERSION_MAJOR == 7 &&
              ARDUINOJSON_VERSION_MINOR == 4 &&
              ARDUINOJSON_VERSION_REVISION == 3);
namespace json {
JsonDocument parse_json(const std::string &text) {
    JsonDocument result;
    if (deserializeJson(result, text)) return JsonDocument{};
    return result;
}
}
"""

def section(text: str, start: str, end: str) -> str:
    """Return an unmodified source slice using unique boundaries."""
    if text.count(start) != 1:
        raise ValueError("Non-unique extraction start: " + start)
    first = text.index(start)
    last = text.index(end, first)
    return text[first:last]

def run(directory: Path, include: Path, expected: int) -> None:
    """Compile extracted firmware code and enforce the fixture result."""
    header = (directory / "shelly_pro3em_client.h").read_text()
    source = (directory / "shelly_pro3em_client.review.cpp").read_text()
    fixture = (directory / "fixture.cpp").read_text()
    phase = section(header, "struct EmPhase {", "\n};") + "\n};"
    parser = section(source, "struct JsonKeyScope {", "\n}  // namespace")
    with TemporaryDirectory(prefix="usp-parser-review-") as tmp:
        path = Path(tmp)
        unit = path / "test.cpp"
        unit.write_text(PREFACE + phase + "\n" + parser + "\n" + fixture)
        args = [os.environ.get("CXX", "g++"), "-std=c++17", "-O1",
                "-Wall", "-Wextra", "-Werror", "-Wno-error=maybe-uninitialized",
                "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                "-no-pie", "-isystem", str(include), str(unit), "-o",
                str(path / "test")]
        subprocess.run(args, check=True, timeout=90)
        result = subprocess.run([str(path / "test")], capture_output=True,
                                text=True, timeout=20)
        print(result.stdout, end="")
        if result.returncode or result.stderr:
            raise RuntimeError("Fixture failed: " + result.stderr)
        if sum(line.startswith("PASS ") for line in result.stdout.splitlines()) != expected:
            raise RuntimeError("Fixture count mismatch")

def main() -> None:
    """Run only offline host tests, with explicit input hashes."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("arduinojson", type=Path)
    cli.add_argument("--expected", type=int, default=30)
    args = cli.parse_args()
    directory = Path(__file__).resolve().parent
    for name in ("shelly_pro3em_client.h", "shelly_pro3em_client.review.cpp", "fixture.cpp"):
        print(name, hashlib.sha256((directory / name).read_bytes()).hexdigest())
    run(directory, args.arduinojson.resolve(), args.expected)
    print(f"SUMMARY {args.expected}/{args.expected} PASS")

if __name__ == "__main__":
    main()
