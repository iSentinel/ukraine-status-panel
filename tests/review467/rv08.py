#!/usr/bin/env python3
"""Exercise actual .467 scalar freshness and notification path on a test clock."""

import argparse
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "migrations/review467/components/usp_shelly_pro3em_edge"
OLD = runpy.run_path(str(ROOT / "tests/review465/check.py"))


def actual_source():
    """Reuse baseline extractor for the exact new component with minimal stubs."""
    fn = OLD["actual_source"]
    fn.__globals__["SOURCE"] = SOURCE
    actual = fn().replace("Snapshot snapshot() const;",
                          "Snapshot snapshot() const;\n"
                          "      bool ui_sample_fresh() const;")
    assert actual.count("bool ShellyPro3EmClient::ui_sample_fresh() const") == 1
    return actual


def program():
    """Test equivalent results over boundary, stale, fault and recovery states."""
    fixture = (ROOT / "tests/review465/health.cpp.in").read_text()
    fixture = fixture.replace("// ACTUAL_TYPES_AND_METHODS", actual_source())
    anchor = "int main() {"
    body = r'''
int main() {
  {
  ShellyPro3EmClient d;
  for (bool complete : {false, true})
    for (auto reason : {Reason::Waiting, Reason::Disabled, Reason::Unconfigured,
                        Reason::Ready, Reason::Stale, Reason::NoNetwork,
                        Reason::Auth, Reason::NoResponse, Reason::HttpError,
                        Reason::Identity, Reason::Incomplete})
      for (bool online : {false, true})
        for (uint64_t seen : {0ULL, 1ULL, static_cast<unsigned long long>(never)})
          for (uint64_t now : {0ULL, 1ULL, 19999ULL, 20000ULL, 20001ULL,
                               20002ULL, 4294967306ULL}) {
            d.snapshot_.complete = complete;
            d.snapshot_.reason = reason;
            d.snapshot_.last_success_ms = seen;
            network::connected = online;
            tick = now;
            assert(d.snapshot().complete == d.ui_sample_fresh());
          }
  network::connected = true;
  tick = 10;
  ShellyPro3EmClient::Snapshot good;
  good.complete = good.reachable = good.model_verified = true;
  good.reason = Reason::Ready;
  d.commit_(good, 0);
  assert(d.ui_sample_fresh());
  tick += 20000;
  assert(d.ui_sample_fresh());
  tick++;
  assert(!d.ui_sample_fresh());
  d.commit_(good, 0);
  assert(d.ui_sample_fresh());
  network::connected = false;
  assert(!d.ui_sample_fresh());
  network::connected = true;
  assert(d.ui_sample_fresh());
  d.invalidate_locked_();
  assert(!d.ui_sample_fresh());
  }
'''
    return fixture.replace(anchor, body, 1)


def main():
    """Build a test-only binary with UBSan; do not access the real panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    cpp = (SOURCE / "shelly_pro3em_client.cpp").read_text()
    assert "const bool fresh = this->ui_sample_fresh();" in cpp
    assert cpp.count("const bool fresh = this->snapshot().complete;") == 0
    with TemporaryDirectory(prefix="usp-rv08-467-") as temp:
        case, binary = Path(temp)/"test.cpp", Path(temp)/"test"
        case.write_text(program())
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=undefined", "-I", str(SOURCE),
                        str(case), "-o", str(binary)], check=True, timeout=30)
        subprocess.run([str(binary)], check=True, timeout=10)
    logger.info("RV08_467_NATIVE=PASS parity=924 recovery=7 baseline=PASS")


if __name__ == "__main__":
    main()
