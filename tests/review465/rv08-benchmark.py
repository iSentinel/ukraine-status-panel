#!/usr/bin/env python3
"""Compare the actual .465 snapshot copy with a proposed scalar freshness read."""

import argparse
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


HERE = Path(__file__).resolve().parent
ACTUAL = runpy.run_path(str(HERE / "check.py"))
SUPPORT = ACTUAL["SOURCE"]


def source():
    """Reuse the exact production methods and replace only the environment."""
    fixture = (HERE / "health.cpp.in").read_text().split("int main() {", 1)[0]
    return fixture.replace("// ACTUAL_TYPES_AND_METHODS",
                           ACTUAL["actual_source"]()) + r"""
#include <chrono>
#include <iostream>

__attribute__((noinline)) bool scalar(ShellyPro3EmClient &d) {
  bool complete;
  uint64_t last;
  Reason reason;
  {
    std::lock_guard<std::mutex> lock(d.state_mutex_);
    complete = d.snapshot_.complete;
    last = d.snapshot_.last_success_ms;
    reason = d.snapshot_.reason;
  }
  return complete && usp_shelly_status465::current(
      reason, last, millis_64(), network::is_connected()) == Reason::Ready;
}

__attribute__((noinline)) bool full(ShellyPro3EmClient &d) {
  return d.snapshot().complete;
}

template<class Fn> long long measure(ShellyPro3EmClient &d, Fn fn) {
  volatile unsigned count = 0;
  const auto begin = std::chrono::steady_clock::now();
  for (unsigned i = 0; i < 1000000; ++i) {
    tick = i % 40000;
    count += unsigned(fn(d));
  }
  const auto elapsed = std::chrono::steady_clock::now() - begin;
  assert(count == 500025);
  return std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed).count();
}

int main() {
  ShellyPro3EmClient d;
  for (bool complete : {false, true})
    for (auto reason : {Reason::Waiting, Reason::Ready, Reason::Stale,
                        Reason::NoNetwork, Reason::Auth, Reason::NoResponse,
                        Reason::HttpError, Reason::Identity, Reason::Incomplete})
      for (bool online : {false, true})
        for (uint64_t now : {0ULL, 1ULL, 19999ULL, 20000ULL, 20001ULL, 4294967306ULL}) {
          d.snapshot_.complete = complete;
          d.snapshot_.last_success_ms = 0;
          d.snapshot_.reason = reason;
          network::connected = online;
          tick = now;
          assert(full(d) == scalar(d));
        }
  d.snapshot_.complete = true;
  d.snapshot_.reason = Reason::Ready;
  d.snapshot_.last_success_ms = 0;
  network::connected = true;
  std::cout << "{\"snapshot_size\":" << sizeof(d.snapshot_) << ",\"rounds\":[";
  for (int round = 0; round < 7; ++round) {
    long long a,b;
    if (round % 2) { b = measure(d, scalar); a = measure(d, full); }
    else { a = measure(d, full); b = measure(d, scalar); }
    if (round) std::cout << ",";
    std::cout << "{\"full_ns\":" << a << ",\"scalar_ns\":" << b << "}";
  }
  std::cout << "],\"loops_per_variant_per_round\":1000000,\"parity_cases\":216}\n";
}
"""


def main():
    """Run a host microbenchmark; never claim ESP32 timing from these data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="usp-rv08-") as temp:
        folder = Path(temp)
        cpp, binary = folder / "bench.cpp", folder / "bench"
        cpp.write_text(source())
        subprocess.run(["g++", "-O2", "-std=c++17", "-Wall", "-Wextra",
                        "-Werror", "-I", str(SUPPORT), str(cpp), "-o", str(binary)],
                       check=True, timeout=30)
        result = subprocess.run([str(binary)], capture_output=True, text=True,
                                check=True, timeout=30)
        data = json.loads(result.stdout)
    data["scope"] = "host microbenchmark, no target timing"
    data["firmware_modified"] = False
    with args.output.open("x") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
    logger.info("RV08_HOST=PASS parity={} rounds={}", data["parity_cases"],
                len(data["rounds"]))


if __name__ == "__main__":
    main()
