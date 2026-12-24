#!/usr/bin/env python3
"""Exercise the independent regional temperature model on the host."""

from pathlib import Path
import subprocess
import tempfile

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "components/usp_region_temperature/region_temperature_model.h"


CPP_SOURCE = r'''
#include "region_temperature_model.h"
#include <cassert>
#include <cmath>
#include <cstdint>
#include <set>

int main() {
  using namespace esphome::usp_region_temperature;
  const uint16_t ids[] = {4,8,16,9,28,10,11,12,13,14,15,9999,27,
                          17,18,19,5,20,21,22,23,3,24,25,26,31};
  std::set<uint16_t> unique;
  for (const auto id : ids) {
    const auto *point = reference_point(id);
    assert(point != nullptr);
    assert(point->region_id == id);
    assert(std::isfinite(point->latitude));
    assert(std::isfinite(point->longitude));
    assert(point->latitude >= 44.0 && point->latitude <= 53.0);
    assert(point->longitude >= 22.0 && point->longitude <= 41.0);
    unique.insert(id);
  }
  assert(unique.size() == 26);
  assert(reference_point(0) == nullptr);
  assert(reference_point(30) == nullptr);
  const auto *kyiv = reference_point(31);
  assert(std::abs(kyiv->latitude - 50.45) < 0.001);
  assert(std::abs(kyiv->longitude - 30.52) < 0.001);
  assert(sample_fresh(100000, 100000));
  assert(sample_fresh(94600, 100000));
  assert(!sample_fresh(94599, 100000));
  assert(sample_fresh(100300, 100000));
  assert(!sample_fresh(100301, 100000));
  assert(temperature_valid(-80.0F));
  assert(temperature_valid(70.0F));
  assert(!temperature_valid(-80.1F));
  assert(!temperature_valid(70.1F));
  assert(!temperature_valid(NAN));
}
'''


def source() -> str:
    """Return the native C++ fixture."""
    return CPP_SOURCE


def main() -> None:
    """Compile and execute the model test without device access."""
    assert HEADER.exists(), HEADER
    with tempfile.TemporaryDirectory(prefix="usp-region-temp-") as folder:
        folder = Path(folder)
        cpp = folder / "test.cpp"
        binary = folder / "test"
        cpp.write_text(source())
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-I", str(HEADER.parent), str(cpp), "-o", str(binary)],
            check=True,
        )
        subprocess.run([str(binary)], check=True)
    logger.info("REGION_TEMPERATURE_MODEL_NATIVE=PASS mappings=26 freshness=5")


if __name__ == "__main__":
    main()
