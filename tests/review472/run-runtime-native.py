#!/usr/bin/env python3
"""Compile exact candidate runtime headers against isolated API mocks."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "migrations/review472-memory/components/lvgl"
MOCKS = {
    "esp_timer.h": "#pragma once\n#include <cstdint>\nint64_t esp_timer_get_time();\n",
    "esp_heap_caps.h": """#pragma once
#include <cstdint>
constexpr uint32_t MALLOC_CAP_INTERNAL=1, MALLOC_CAP_DMA=2,
 MALLOC_CAP_SPIRAM=4, MALLOC_CAP_8BIT=8;
struct multi_heap_info_t { uint32_t total_free_bytes, largest_free_block; };
void heap_caps_get_info(multi_heap_info_t *, uint32_t);
""",
    "freertos/FreeRTOS.h": """#pragma once
using TaskHandle_t = void *;
extern bool mock_isr;
inline bool xPortInIsrContext() { return mock_isr; }
""",
    "freertos/task.h": """#pragma once
#include "FreeRTOS.h"
extern TaskHandle_t mock_task;
inline TaskHandle_t xTaskGetCurrentTaskHandle() { return mock_task; }
""",
    "lvgl_esphome.h": """#pragma once
#include <cstdint>
namespace esphome::lvgl {
struct LvglComponent {
 uint32_t late{}, restarts{};
 uint32_t get_rgb_late_frame_confirmations() const { return late; }
 uint32_t get_rgb_hard_restart_attempts() const { return restarts; }
};
}
"""
}


def run(skip_deadline):
    """Compile original headers without substituting their implementation."""
    with TemporaryDirectory(prefix="usp472-runtime-") as temp:
        folder = Path(temp)
        for path in list(SOURCE.glob("memory-*.h")) + [SOURCE / "usp_lcd_task_snapshot.h"]:
            shutil.copy2(path, folder / path.name)
        for name, body in MOCKS.items():
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body)
        binary = folder / "native"
        subprocess.run(["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-no-pie", "-I", str(folder),
                        str(Path(__file__).with_name("runtime-native.cpp")),
                        "-o", str(binary)], check=True, timeout=45)
        subprocess.run([str(binary)] + (["skip"] if skip_deadline else []),
                       check=True, timeout=10)
    logger.info("RUNTIME472_HOST_SANITIZERS=PASS")


def main():
    """Run all tests by default; allow isolating the original deadline defect."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-deadline", action="store_true")
    run(parser.parse_args().skip_deadline)


if __name__ == "__main__":
    main()
