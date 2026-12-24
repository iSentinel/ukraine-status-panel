#!/usr/bin/env python3
"""Test actual LVGL 9.6 DIRECT frame copy in an isolated host CMake build."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts/esphome-2026.11.0-lvgl96-preview450-20261119"
LVGL = ROOT / ("firmware/.esphome/.esphome/build/"
               "usp-pro3em-esphome2026-11-lvgl96-preview-0-115-450/"
               "managed_components/lvgl__lvgl")
CMAKE = Path("/root/.cache/esphome/idf/tools/cmake/3.30.2/bin/cmake")
NINJA = Path("/root/.cache/esphome/idf/tools/ninja/1.12.1/ninja")
FIXTURE = ROOT / "tests/lvgl-direct-sync-copy-native.cpp"


def digest(path: Path) -> str:
    """Create one independent, unmodified source fingerprint."""
    return sha256(path.read_bytes()).hexdigest()


def validate() -> dict:
    """Require the genuine LVGL 9.6 component from frozen firmware .450."""
    report = json.loads((EVIDENCE / "frozen-450/build-evidence.json").read_text())
    assert report["lvgl_version"] == "9.6.0"
    header = (LVGL / "include/lvgl/lv_version.h").read_text()
    assert "#define LVGL_VERSION_MAJOR 9" in header
    assert "#define LVGL_VERSION_MINOR 6" in header
    assert "#define LVGL_VERSION_PATCH 0" in header
    assert "lv_draw_buf_handlers_t handlers" in FIXTURE.read_text()
    return {
        "lvgl_version_header_sha256":
            digest(LVGL / "include/lvgl/lv_version.h"),
        "source_test_sha256": digest(FIXTURE),
        "policy_sha256": digest(ROOT /
                                "components/lvgl/lvgl_native_copy_policy.h"),
    }


def write_files(work: Path) -> dict:
    """Create a separate host configuration with the required draw unit."""
    work.mkdir(parents=True, exist_ok=False)
    config = (
        "#ifndef LV_CONF_H\n#define LV_CONF_H\n"
        "#define LV_COLOR_FORMAT_DEFAULT LV_COLOR_FORMAT_RGB565\n"
        "#define LV_MEM_SIZE (1024 * 1024)\n"
        "#define LV_USE_LOG 0\n"
        "#define LV_DRAW_SW_DRAW_UNIT_CNT 1\n"
        "#define LV_USE_DRAW_SW 1\n"
        "#endif\n"
    )
    conf = work / "lv_conf.h"
    conf.write_text(config)
    project = f"""cmake_minimum_required(VERSION 3.16)
project(lvgl96_direct_sync LANGUAGES C CXX)
set(CONFIG_LV_BUILD_DEMOS OFF CACHE BOOL "" FORCE)
set(CONFIG_LV_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(CONFIG_LV_USE_THORVG_INTERNAL OFF CACHE BOOL "" FORCE)
set(LV_BUILD_CONF_PATH "{conf}" CACHE PATH "" FORCE)
add_subdirectory("{LVGL}" lvgl)
add_executable(frame_copy "{FIXTURE}")
target_compile_features(frame_copy PRIVATE cxx_std_17)
target_include_directories(frame_copy PRIVATE
    "{LVGL / 'src'}" "{ROOT / 'components/lvgl'}")
target_compile_options(frame_copy PRIVATE -Wall -Wextra -Werror
    -fsanitize=address,undefined -fno-omit-frame-pointer)
target_link_options(frame_copy PRIVATE -fsanitize=address,undefined)
target_link_libraries(frame_copy PRIVATE lvgl m)
"""
    cmake = work / "CMakeLists.txt"
    cmake.write_text(project)
    return {"lv_conf_sha256": digest(conf),
            "cmake_project_sha256": digest(cmake)}


def command(args: list, output: Path, timeout: int) -> str:
    """Record all host stdout and stderr before checking exit status."""
    finished = subprocess.run(
        args, capture_output=True, text=True, timeout=timeout)
    output.write_text(finished.stdout + "\n" + finished.stderr)
    if finished.returncode != 0:
        tail = output.read_text().splitlines()[-16:]
        raise RuntimeError(f"Host command failed {finished.returncode}: "
                           + "\n".join(tail))
    return finished.stdout



def recheck_saved(work: Path, pins: dict) -> bool:
    """Rerun only a complete build with its exact saved source hashes."""
    path = work / "result.json"
    if not path.is_file():
        return False
    saved = json.loads(path.read_text())
    expected = dict(pins)
    expected["lv_conf_sha256"] = digest(work / "lv_conf.h")
    expected["cmake_project_sha256"] = digest(work / "CMakeLists.txt")
    if saved["source_pins"] != expected:
        raise ValueError("Previous LVGL 9.6 host build inputs changed")
    if saved["status"] != "LVGL96_DIRECT_SYNC_NATIVE_PASS":
        raise ValueError("Cached host result was not a PASS")
    binary = work / "build/frame_copy"
    if not binary.is_file():
        raise ValueError("Cached host binary is missing")
    output = command([str(binary)], work / "runtime-recheck.private.log", 45)
    if "LVGL_DIRECT_SYNC_COPY=PASS" not in output:
        raise ValueError("Cached host binary no longer passes")
    logger.info("LVGL96_HOST_SYNC_CACHED_RECHECK=PASS {}", output.strip())
    return True


def main() -> None:
    """Run the real library's synchronous buffer copy without device I/O."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=EVIDENCE / "lvgl96-host-frame-sync-r2",
        help="New or validated cached directory under project artifacts")
    args = parser.parse_args()
    work = args.output.resolve()
    if not work.is_relative_to((ROOT / "artifacts").resolve()):
        parser.error("--output must be inside project artifacts")
    pins = validate()
    if recheck_saved(work, pins):
        return
    pins.update(write_files(work))
    logger.info("LVGL96_HOST_SYNC=BUILDING")
    command([str(CMAKE), "-S", str(work), "-B", str(work / "build"),
             "-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={NINJA}"],
            work / "configure.private.log", 180)
    command([str(CMAKE), "--build", str(work / "build"), "-j4"],
            work / "compile.private.log", 780)
    output = command([str(work / "build/frame_copy")],
                     work / "runtime.private.log", 45)
    assert "LVGL_DIRECT_SYNC_COPY=PASS" in output
    receipt = {"timestamp": datetime.now().astimezone().isoformat(),
               "status": "LVGL96_DIRECT_SYNC_NATIVE_PASS",
               "source_pins": pins, "runtime_result": output.strip(),
               "device_contact": False, "ota_attempts": 0,
               "release_go": False}
    (work / "result.json").write_text(json.dumps(receipt, indent=2) + "\n")
    logger.info("{}", receipt["runtime_result"])


if __name__ == "__main__":
    main()
