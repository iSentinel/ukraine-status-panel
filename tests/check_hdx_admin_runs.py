"""Compare candidate C++ spans with the independently decoded administrative rasters."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "artifacts/hdx-adm1-v05-preview/baseline-raster"
INCLUDE = ROOT / "include"
SOURCE = ROOT / "tests/hdx_admin_runs_host.cpp"

BASELINE_NAMESPACE = {
    "dashboard": "usp_dashboard_map_cache_data",
    "fullscreen": "usp_map_cache_data",
}


def read_raster(base: Path, view: str, kind: str) -> bytes:
    """Read pixel values without applying a color palette."""
    with Image.open(base / f"{view}-{kind}.png") as image:
        return image.tobytes()


def oracle(base: Path, view: str, cities: set[int]) -> tuple[bytes, int]:
    """Check protected shapes and derive an independent dense reference image."""
    old = read_raster(OLD, view, "owners")
    owner = read_raster(base, view, "owners")
    border = read_raster(base, view, "outline")
    changes = 0
    for a, b in zip(old, owner, strict=True):
        if a != b:
            if view == "fullscreen" or a in cities | {0} or b in cities | {0}:
                raise ValueError("Protected territory moved")
            changes += 1
    colors = {128: 28, 255: 29}
    data = bytes(
        colors[b] if b else a for a, b in zip(owner, border, strict=True)
    )
    if set(data) != set(range(30)):
        raise ValueError("A territory or outline disappeared")
    return data, changes


def host_test(
    header: Path,
    namespace: str,
    tmp: Path,
    label: int,
    reference: Path | None = None,
) -> dict:
    """Compile the original paint primitive and collect scoped host measurements."""
    exe = tmp / "paint-test"
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(INCLUDE),
            f'-DASSET_HEADER="{header.resolve()}"',
            f"-DASSET_NAMESPACE={namespace}",
            str(SOURCE),
            "-o",
            str(exe),
        ],
        check=True,
        timeout=60,
    )
    args = [str(exe), str(label)]
    if reference is not None:
        args.append(str(reference))
    return json.loads(subprocess.check_output(args, timeout=30))


def run(directory: Path, tmp: Path) -> dict:
    """Compare both new tables and baseline tables with the same host primitive."""
    manifest = json.loads((directory / "manifest.json").read_bytes())
    regions = manifest["regions"]
    cities = {r["index"] for r in regions if r["pcode"] in {"UA80", "UA85"}}
    new_key = next(r["index"] for r in regions if r["pcode"] == "UA32")
    geometry = ROOT / "assets/dashboard-map-0.115.44/geometry.json"
    old_views = json.loads(geometry.read_bytes())["views"]
    results = {}
    for view, meta in manifest["views"].items():
        pixels, changes = oracle(directory, view, cities)
        reference = tmp / f"{view}.raw"
        reference.write_bytes(pixels)
        old_key = list(old_views[view]["regions"]).index("UA-32") + 1
        old = INCLUDE / f"usp_{view}_map_runs.h"
        old_result = host_test(old, BASELINE_NAMESPACE[view], tmp, old_key)
        new_result = host_test(
            directory / f"{view}.h", f"hdx_{view}", tmp, new_key, reference
        )
        if (
            changes != meta["changed_owners"]
            or new_result["runs"] != meta["runs"]
        ):
            raise ValueError("Generated table metadata mismatch")
        results[view] = {
            "old": old_result,
            "candidate": new_result,
            "changed_owners": changes,
            "oracle_sha256": sha256(pixels).hexdigest(),
            "city_pixels": {
                r["pcode"]: pixels.count(r["index"])
                for r in regions
                if r["index"] in cities
            },
        }
    return results


def main() -> None:
    """Write a new JSON receipt after every comparison passes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        report = run(args.candidate, Path(tmp))
    with args.report.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    logger.info("Both compiled views and all 58 isolated repaints passed")


if __name__ == "__main__":
    main()
