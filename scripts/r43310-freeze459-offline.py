#!/usr/bin/env python3
"""Freeze exact .459 offline image and deterministic Web generator provenance."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ("firmware/.esphome/.esphome/build/"
                "usp-web-repro-preview-0-115-459")
BASE = ROOT / "artifacts/r43310-deterministic-web459-20261120"
DEST = BASE / "frozen-459"
PARENT = ROOT / ("artifacts/review433-r43312-room-palette458-20261120/"
                 "frozen-458/build-evidence-v2.json")
PARENT_SHA = "b877cd025f71f828069b283515fcb10f54346dc0c7983cdef7953a11ce092c7a"
FORK = ROOT / "migrations/r43310-web459/components/web_server"
UPSTREAM = Path("/opt/esphome-2026.11.0/lib/python3.13/"
                "site-packages/esphome/components/web_server")
EXPECTED = {
    "firmware.ota.bin": "7f3d5999d484d773ea761118546bb1e8a4c875a2351c1b80bc734774ccd6a33c",
    "firmware.factory.bin": "69afe059d7e7547ac61d2f48a83f6789e8989dac9932681448bf7bb3c66f1a88",
    "firmware.elf": "46b136bf2dc485f7e4d2d0b3e2967427393640dfbe0d64bbd5504bd09213dbc1",
    "compile_commands.json": "d67b5a97793dfdeac463b97d768fd13504257da1db989a71c94652e1993df627",
}
YAML = ROOT / ("firmware/ukraine-status-panel-web-repro-"
               "preview-0.115.459-dev.yaml")
YAML_SHA = "19d92dd2c44e9f8c403665ba98e4e1ec29d5ce42d29ba6e46c2290653e9a7d7c"
MAIN_SHA = "cf4c095d4adb892bc9a22f8c192c2fc5eb8b200a9daa482ca031fa90855cef1a"


def digest(path: Path) -> str:
    """Hash files in chunks before and after freezing."""
    hash_value = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hash_value.update(block)
    return hash_value.hexdigest()


def prior_sources() -> dict:
    """Honor all 629 preserved .458 source pins including generated main."""
    if digest(PARENT) != PARENT_SHA:
        raise ValueError("Historic .458 full build evidence changed")
    pins = json.loads(PARENT.read_text())["source_pins"]
    if len(pins) != 629:
        raise ValueError("Prior source closure incomplete")
    old_main = ROOT / ("firmware/.esphome/.esphome/build/"
                       "usp-room-palette-pilot-preview-0-115-458/src/main.cpp")
    for name, value in pins.items():
        source = old_main if name == "generated/src/main.cpp" else ROOT / name
        if digest(source) != value:
            raise ValueError("Protected prior source changed: " + name)
    return pins


def new_sources() -> dict:
    """Require the exact .459 YAML, generated C++ and eight local Web files."""
    main = BUILD / "src/main.cpp"
    if digest(YAML) != YAML_SHA or digest(main) != MAIN_SHA:
        raise ValueError("Full build input differs from reproducible .459 source")
    paths = [YAML, main] + sorted(p for p in FORK.iterdir() if p.is_file())
    if len(paths) != 10:
        raise ValueError("Expected the exact eight-file Web fork")
    for file in paths[2:]:
        upstream = UPSTREAM / file.name
        if file.name != "__init__.py" and file.read_bytes() != upstream.read_bytes():
            raise ValueError("Unexpected change to Web C++/resource: " + file.name)
    compiled = BUILD / "src/esphome/components/web_server/web_server.cpp"
    if compiled.read_bytes() != (FORK / "web_server.cpp").read_bytes():
        raise ValueError("Compiled Web C++ did not use isolated source fork")
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def freeze() -> dict:
    """Copy only verified images without writing to any panel or network."""
    DEST.mkdir(parents=False, mode=0o700, exist_ok=False)
    result = {}
    for name, value in EXPECTED.items():
        source = BUILD / "build" / name
        if digest(source) != value:
            raise ValueError("Full .459 output SHA mismatch: " + name)
        image = DEST / name
        with source.open("rb") as input_file, image.open("xb") as output:
            shutil.copyfileobj(input_file, output, 1024 * 1024)
            output.flush()
            os.fsync(output.fileno())
        if digest(image) != value:
            raise ValueError("Frozen .459 output changed during copy")
        image.chmod(0o400)
        result[name] = {"sha256": value, "bytes": image.stat().st_size}
    return result


def report_data(previous: dict, sources: dict, images: dict) -> dict:
    """Bind the frozen outputs to their source ancestry and NO_GO gates."""
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "FROZEN459_DETERMINISTIC_MAIN_FULL_COMPILE_PASS_RELEASE_NO_GO",
        "candidate": "0.115.459-dev",
        "esphome_version": "2026.11.0",
        "esp_idf_version": "5.5.6",
        "lvgl_version": "9.6.0",
        "previous458_manifest_sha256": PARENT_SHA,
        "inherited_source_pins": len(previous),
        "new_source_pins": sources,
        "total_source_closure": len(previous) + len(sources),
        "generated_main_sha256": MAIN_SHA,
        "codegen_cross_seed_equal": True,
        "binary_reproducibility_proven": False,
        "images": images,
        "qr423_original_graph_recovered": False,
        "physical_panel_version_last_read": "0.115.441-dev",
        "lcd_gt911_sht45_ct_accepted": False,
        "owner_approval_exact459_ota": False,
        "ota_attempts": 0,
        "device_writes": 0,
        "release_go": False,
    }


def main() -> None:
    """Create immutable full-build receipt, never authorize a firmware install."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=DEST)
    args = parser.parse_args()
    if args.destination.resolve() != DEST or DEST.exists():
        parser.error("Frozen .459 directory must be new and canonical")
    previous = prior_sources()
    sources = new_sources()
    if set(sources) & set(previous):
        raise ValueError("New source pins collide with inherited evidence")
    images = freeze()
    report = report_data(previous, sources, images)
    manifest = DEST / "build-evidence.json"
    with manifest.open("x") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    manifest.chmod(0o400)
    logger.info("FROZEN459=PASS new_pins={} closure={} images={} "
                "manifest_sha256={} release=NO_GO ota=0",
                len(sources), len(previous) + len(sources),
                len(images), digest(manifest))


if __name__ == "__main__":
    main()
