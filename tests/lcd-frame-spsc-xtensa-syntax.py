#!/usr/bin/env python3
"""Compile the future LCD SPSC header for Xtensa; inspect atomic dependencies."""

import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "tests/future/lcd_frame_spsc_handoff.h"
REFERENCE = ROOT / "tests/mains-color-xtensa-syntax.py"


def target_command():
    """Reuse the existing ESP32-S3 ESP-IDF compile command."""
    spec = spec_from_file_location("usp_xtensa_reference", REFERENCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    directory, args = module.compile_command()
    if Path(args[0]).name != "xtensa-esp32s3-elf-g++":
        raise ValueError("Unexpected target compiler")
    return directory, args


def create_probe(path):
    """Exercise the actual queue's atomics in an isolated translation unit."""
    path.write_text(
        f'#include "{HEADER}"\n'
        "#include <atomic>\n"
        "using namespace usp_lcd_future;\n"
        'extern "C" __attribute__((used)) uint32_t check_spsc(\n'
        "    FrameEventSpsc &q) {\n"
        "  FrameEvent e{1, 1, 42, EventKind::SUBMIT};\n"
        "  const bool written = q.push(e);\n"
        "  FrameEvent out{};\n"
        "  const bool read = q.pop(out);\n"
        "  return q.dropped_events() + q.pending() +\n"
        "         unsigned(written) + unsigned(read) +\n"
        "         unsigned(q.complete_capture());\n"
        "}\n"
    )


def check_target(directory, base, folder):
    """Build one target object and reject compiler atomic helper calls."""
    source = folder / "spsc-probe.cpp"
    obj = folder / "spsc-probe.o"
    create_probe(source)
    args = list(base)
    args[args.index("-c") + 1] = str(source)
    args[args.index("-o") + 1] = str(obj)
    args.append("-Werror")
    built = subprocess.run(args, cwd=directory, check=False,
                           capture_output=True, text=True, timeout=115)
    if built.returncode:
        raise RuntimeError("Xtensa compiler: " + built.stderr[-3200:])
    nm = Path(args[0]).with_name("xtensa-esp32s3-elf-nm")
    scan = subprocess.run([str(nm), "-u", str(obj)], check=True,
                          capture_output=True, text=True, timeout=25)
    helpers = [line for line in scan.stdout.splitlines()
               if "__atomic_" in line or "__sync_" in line]
    return scan.stdout.strip().splitlines(), obj.stat().st_size, helpers


def compile_time_lockfree(directory, base, folder, dtype):
    """Detect whether this Xtensa toolchain promises lock-free atomics."""
    name = "uint32" if dtype == "uint32_t" else "bool"
    source = folder / (name + "-lockfree.cpp")
    obj = folder / (name + "-lockfree.o")
    source.write_text(
        "#include <atomic>\n#include <cstdint>\n"
        f"static_assert(std::atomic<{dtype}>::is_always_lock_free);\n")
    args = list(base)
    args[args.index("-c") + 1] = str(source)
    args[args.index("-o") + 1] = str(obj)
    result = subprocess.run(args, cwd=directory, check=False,
                            capture_output=True, text=True, timeout=70)
    if result.returncode == 0:
        return True
    if "static assertion failed" not in result.stderr:
        raise RuntimeError("Non-atomic Xtensa compiler failure: " +
                           result.stderr[-2000:])
    return False


def main():
    """Check target syntax only; never claim ISR or physical acceptance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and (args.output.exists() or
                        not args.output.parent.is_dir()):
        parser.error("Output must be new and parent must exist")
    before = hashlib.sha256(HEADER.read_bytes()).hexdigest()
    directory, command = target_command()
    with TemporaryDirectory(prefix="usp-spsc-xtensa-") as folder:
        temp = Path(folder)
        symbols, size, helpers = check_target(directory, command, temp)
        lockfree = {
            dtype: compile_time_lockfree(directory, command, temp, dtype)
            for dtype in ("uint32_t", "bool")
        }
    assert before == hashlib.sha256(HEADER.read_bytes()).hexdigest()
    report = {
        "status": "NO_GO_XTENSA_ISR_LOCKFREE_NOT_GUARANTEED",
        "source_header_sha256": before,
        "target_compiler": str(command[0]),
        "object_bytes": size,
        "undefined_symbols": symbols,
        "external_atomic_helpers": helpers,
        "compile_time_lockfree": lockfree,
        "iram_placement_verified": False,
        "real_rgb_isr_integration": False,
        "physical_lcd_acceptance": False,
        "firmware_builds": 0, "ota_attempts": 0, "device_writes": 0,
    }
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    logger.info("LCD_FRAME_SPSC_XTENSA_GUARD=PASS "
                "target_isr_adoption=NO_GO lockfree={} "
                "external_helpers={} object_bytes={}",
                lockfree, len(helpers), size)


if __name__ == "__main__":
    main()
