#!/usr/bin/env python3
"""Target-compile a future FreeRTOS static ISR queue; no firmware image."""

import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/future/lcd_frame_freertos_queue_probe.cpp"
REFERENCE = ROOT / "tests/mains-color-xtensa-syntax.py"


def target_command():
    """Reuse real project's ESP-IDF Xtensa compiler and flags."""
    spec = spec_from_file_location("xtensa_ref", REFERENCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    directory, args = module.compile_command()
    assert Path(args[0]).name == "xtensa-esp32s3-elf-g++"
    return directory, args


def compile_probe(directory, base, folder):
    """Check target API symbols without creating any runnable image."""
    obj = folder / "freertos-bridge.o"
    args = list(base)
    args[args.index("-c") + 1] = str(SOURCE)
    args[args.index("-o") + 1] = str(obj)
    args.append("-Werror")
    result = subprocess.run(args, cwd=directory, capture_output=True,
                            text=True, check=False, timeout=115)
    if result.returncode:
        raise RuntimeError("Xtensa compile: " + result.stderr[-2500:])
    nm = Path(args[0]).with_name("xtensa-esp32s3-elf-nm")
    names = subprocess.run([str(nm), "-u", str(obj)], check=True,
                           capture_output=True, text=True, timeout=25)
    return names.stdout.splitlines(), obj.stat().st_size


def validate_symbols(symbols):
    """Reject implicit atomic helpers and missing FreeRTOS API use."""
    text = "\n".join(symbols)
    if "__atomic_" in text or "__sync_" in text:
        raise RuntimeError("Unexpected atomic helper in ISR bridge")
    expected = ("xQueueGenericSendFromISR", "xQueueGenericCreateStatic",
                "xQueueReceive")
    missing = [name for name in expected if name not in text]
    if missing:
        raise RuntimeError("FreeRTOS queue API not emitted: " +
                           ", ".join(missing))


def main():
    """Prove only syntax/API linkage, never hardware ISR placement."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and (args.output.exists() or
                        not args.output.parent.is_dir()):
        parser.error("Output must be new and parent must exist")
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    directory, base = target_command()
    with TemporaryDirectory(prefix="usp-freertos-bridge-") as folder:
        symbols, size = compile_probe(directory, base, Path(folder))
    validate_symbols(symbols)
    assert digest == hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    report = {
        "status": "TARGET_STATIC_QUEUE_SYNTAX_PASS_ISR_REVIEW_NO_GO",
        "source_sha256": digest,
        "target": "ESP32-S3 Xtensa ESP-IDF",
        "object_bytes": size,
        "undefined_symbols": symbols,
        "no_external_atomic_helper": True,
        "queue_storage_static": True,
        "overflow_count_implemented": False,
        "iram_link_map_verified": False,
        "real_interrupt_latency_tested": False,
        "runtime_isr_integration": False,
        "firmware_builds": 0, "ota_attempts": 0, "device_writes": 0,
    }
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    logger.info("LCD_FREERTOS_XTENSA=PASS target_syntax_only "
                "IRAM_runtime_verified=False object_bytes={}", size)


if __name__ == "__main__":
    main()
