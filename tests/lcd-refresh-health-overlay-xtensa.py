#!/usr/bin/env python3
"""Verify future-only LCD health integration in actual ESP32-S3 LVGL code."""

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / "firmware/.esphome/build/usp-panel-shelly-qa"
COMPONENT = QA / "src/esphome/components/lvgl"
DB = QA / "build/compile_commands.json"
STAGE = ROOT / "prototypes/lcd-next"
HEADER = "lvgl_esphome.h"
CPP = "lvgl_esphome.cpp"


def inject_header(contents):
    """Add the future health counter as a main-loop-owned LVGL field."""
    old_include = '#include "refresh_profile.h"\n'
    old_member = "  RefreshProfile refresh_profile_;\n"
    if ("refresh_health_stage.h" in contents or
            "RefreshHealthCounters refresh_health_" in contents or
            contents.count(old_include) != 1 or
            contents.count(old_member) != 1):
        raise ValueError("QA header already patched or changed")
    text = contents.replace(
        old_include, old_include + '#include "refresh_health_stage.h"\n')
    return text.replace(
        old_member, old_member +
        "  usp_lcd_stage::RefreshHealthCounters refresh_health_{};\n")


def inject_cpp(contents):
    """Observe only after the existing LVGL refresh profiler ends."""
    old = "  const auto sample = this->refresh_profile_.end(now);\n"
    if ("refresh_health_.observe(sample)" in contents or
            contents.count(old) != 1):
        raise ValueError("LVGL profiler already patched or changed")
    return contents.replace(
        old, old + "  this->refresh_health_.observe(sample);\n")


def make_overlay(destination):
    """Copy and patch only two source files in disposable isolation."""
    sub = destination / "esphome/components/lvgl"
    sub.mkdir(parents=True)
    sources = {HEADER: inject_header, CPP: inject_cpp}
    for name, transform in sources.items():
        source = COMPONENT / name
        sub.joinpath(name).write_text(transform(source.read_text()))
    for source in COMPONENT.glob("*.h"):
        if source.name == HEADER:
            continue
        sub.joinpath(source.name).write_bytes(source.read_bytes())
    return sub


def compile_entry():
    """Retrieve exactly the actual QA ESP32-S3 LVGL compilation command."""
    matches = [item for item in json.loads(DB.read_text())
               if item["file"].endswith(
                   "/src/esphome/components/lvgl/lvgl_esphome.cpp")]
    if len(matches) != 1:
        raise RuntimeError("Expected one generated QA LVGL compile entry")
    entry = matches[0]
    args = shlex.split(entry["command"])
    if "xtensa-esp32s3-elf-g++" not in Path(args[0]).name:
        raise RuntimeError("Expected pinned ESP32-S3 target compiler")
    return entry["directory"], args


def build_overlay(overlay, object_path):
    """Compile actual instrumented LVGL source with pinned target flags."""
    directory, original = compile_entry()
    args = list(original)
    idx = args.index("-c")
    args[idx:idx + 2] = ["-c", str(overlay / CPP)]
    idx = args.index("-o")
    args[idx:idx + 2] = ["-o", str(object_path)]
    args.insert(1, "-I" + str(overlay.parents[2]))
    temporary_root = overlay.parents[2]
    args.extend(["-I" + str(STAGE), "-I" + str(overlay),
                 "-Werror", "-g0",
                 "-ffile-prefix-map=" + str(temporary_root) + "=/qa-lvgl",
                 "-frandom-seed=usp-lcd-health"])
    result = subprocess.run(
        args, cwd=directory, text=True, capture_output=True,
        timeout=180, check=False)
    if result.returncode:
        raise RuntimeError("Xtensa compile failed: " +
                           result.stderr[-3500:])
    if object_path.read_bytes()[:4] != b"\x7fELF":
        raise RuntimeError("Not an Xtensa ELF object")
    return hashlib.sha256(object_path.read_bytes()).hexdigest()


def immutable_hashes():
    """Fingerprint the generated QA image and both source roots."""
    paths = (ROOT / "components/lvgl/lvgl_esphome.cpp",
             ROOT / "components/lvgl/lvgl_esphome.h",
             COMPONENT / CPP, COMPONENT / HEADER,
             QA / "build/firmware.ota.bin")
    return {str(path.relative_to(ROOT)): hashlib.sha256(
        path.read_bytes()).hexdigest() for path in paths}


def main():
    """Emit a disposable-target proof, never modify QA firmware images."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path,
                        help="New JSON report path, optional")
    args = parser.parse_args()
    if args.report and args.report.exists():
        parser.error("Report path must not exist")
    untouched = immutable_hashes()
    with TemporaryDirectory(prefix="usp-lvgl-qa-overlay-") as folder:
        path = Path(folder)
        overlay = make_overlay(path)
        obj = path / "lvgl_health_qa.o"
        digest = build_overlay(overlay, obj)
        report = {
            "status": "PASS_REAL_QA_LVGL_HEALTH_OVERLAY_XTENSA",
            "elf_bytes": obj.stat().st_size,
            "elf_sha256": digest,
            "overlay_patch_points": 3,
            "modified_production_sources": False,
            "modified_generated_qa_sources": False,
            "ota_or_flash": False,
            "linked_into_complete_image": False,
        }
    if immutable_hashes() != untouched:
        raise RuntimeError("Generated QA image or production source changed")
    report["protected_sha256"] = untouched
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    logger.info("LCD_HEALTH_LVGL_OVERLAY=PASS object_bytes={} "
                "sha256={} no_flash", report["elf_bytes"], digest)


if __name__ == "__main__":
    main()
