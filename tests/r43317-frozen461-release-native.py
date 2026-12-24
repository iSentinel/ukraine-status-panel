#!/usr/bin/env python3
"""Verify frozen .461 development evidence without granting release approval."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tarfile

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "artifacts/review433-weather-quality461-20261120/frozen-461"
MANIFEST = FROZEN / "build-evidence.json"
MANIFEST_SHA = "144b4d82d28ae516ca6e521e5da7aeaa5a75a25f32be399a3c4591128684e05d"
PARENT_SHA = "38e66b1a39d320cea348f8261151fdf806ccf1d85e90d670fb9145ac3522bc97"
PARENT = ROOT / ("artifacts/r43310-deterministic-web459-20261120/"
                 "frozen-459/build-evidence.json")
IMAGES = {
    "firmware.elf": "509eef15fcf4678f2aa2351bddf27699d6065aef59de2b50f70d101274b699e1",
    "firmware.ota.bin": "39434137dd66816b9a21253b8fa149e09b92d59e4a9365e26216f0f1b12cab5d",
    "firmware.factory.bin": "7514d646901577ca0ccd7c3a6fed5ddd56dab4865e62e126031efd8c21e55a5b",
    "compile_commands.json": "3dfdc693a5660ff6448fac97f140f38145587c897fe5a930d945e84cfdcb549c",
}
GRAPH_SHA = "e03887b12c1c85c549098a04c4c67fbfcc8190e1fb9785d3545c505c82c58c33"
BLOCKED = (
    "binary_reproducibility_proven", "qr423_original_graph_recovered",
    "physical_lcd_gt911_sht45_ct_accepted", "owner_approval_exact461_ota",
    "release_go",
)


def digest(path: Path) -> str:
    """Read actual file bytes before accepting a checksum."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def contract(data: dict) -> None:
    """Fail closed if evidence claims an unrelated image or physical approval."""
    if data["candidate"] != "0.115.461-dev":
        raise ValueError("Incorrect candidate")
    if (data["parent459_manifest_sha256"] != PARENT_SHA
            or data["inherited_459_source_pins_verified"] != 639
            or len(data["new_source_pins"]) != 5
            or data["total_lineage_pins"] != 644):
        raise ValueError("Invalid lineage")
    if any(data[key] is not False for key in BLOCKED):
        raise ValueError("Unproven release or hardware claim")
    if data["ota_attempts"] != 0 or data["device_writes"] != 0:
        raise ValueError("Unexpected device operation")
    if data["physical_panel_version_last_read"] != "0.115.441-dev":
        raise ValueError("Wrong installed version")
    if data["graph_metadata_only_not_full_dependency_archive"] is not True:
        raise ValueError("Metadata is not the full source dependency archive")
    if (data["graph_metadata_archive_sha256"] != GRAPH_SHA
            or data["compile_command_count"] != 1629
            or data["codegen_sha_matches_prior_generation"] is not True):
        raise ValueError("Build proof mismatch")
    if set(data["images"]) != set(IMAGES):
        raise ValueError("Missing exact outputs")
    for name, checksum in IMAGES.items():
        if data["images"][name]["sha256"] != checksum:
            raise ValueError("Substituted binary")


def check_files(data: dict) -> None:
    """Verify all new source fingerprints and immutable binaries."""
    if digest(PARENT) != PARENT_SHA:
        raise ValueError("Parent manifest changed")
    for name, checksum in data["new_source_pins"].items():
        if digest(ROOT / name) != checksum:
            raise ValueError("Source changed: " + name)
    for name, checksum in IMAGES.items():
        file = FROZEN / name
        if file.is_symlink() or digest(file) != checksum:
            raise ValueError("Frozen image changed: " + name)
        if file.stat().st_size != data["images"][name]["bytes"]:
            raise ValueError("Invalid artifact size")
    rows = json.loads((FROZEN / "compile_commands.json").read_text())
    if len(rows) != 1629:
        raise ValueError("Compiler graph incomplete")


def check_graph(data: dict) -> None:
    """Verify archived metadata without extracting or modifying build files."""
    path = FROZEN / "graph-metadata.tar.gz"
    if path.is_symlink() or digest(path) != GRAPH_SHA:
        raise ValueError("Archived metadata changed")
    with tarfile.open(path, "r:gz") as stream:
        members = stream.getmembers()
        pins = data["graph_metadata_pins"]
        if len(members) != 5 or {m.name for m in members} != set(pins):
            raise ValueError("Incomplete archived metadata")
        for item in members:
            if not item.isfile():
                raise ValueError("Unexpected archived link")
            with stream.extractfile(item) as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != pins[item.name]:
                    raise ValueError("Archived metadata mismatch")


def mutations(data: dict) -> int:
    """Reject fabricated acceptance and misleading build proof."""
    cases = [(key, True) for key in BLOCKED] + [
        ("candidate", "0.115.459-dev"), ("ota_attempts", 1),
        ("device_writes", 1), ("total_lineage_pins", 643),
        ("compile_command_count", 1628),
        ("graph_metadata_only_not_full_dependency_archive", False),
        ("physical_panel_version_last_read", "0.115.461-dev"),
    ]
    rejected = 0
    for key, value in cases:
        mutant = deepcopy(data)
        mutant[key] = value
        try:
            contract(mutant)
        except ValueError:
            rejected += 1
    return rejected


def main() -> None:
    """Check local frozen evidence; no device communications."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    if digest(MANIFEST) != MANIFEST_SHA:
        raise ValueError("Unrecognized evidence manifest")
    data = json.loads(MANIFEST.read_text())
    contract(data)
    check_files(data)
    check_graph(data)
    assert mutations(data) == 12
    logger.info("FROZEN461_GATE=PASS images=4 metadata=5 "
                "new_pins=5 mutants=12 release=NO_GO ota=0")


if __name__ == "__main__":
    main()
