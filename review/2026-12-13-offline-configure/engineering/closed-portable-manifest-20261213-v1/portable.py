"""Closed Improv component export for the public476 profile."""
import hashlib
import shutil
from pathlib import Path

import yaml

PACKAGE = "improv/Improv"
OVERRIDE = "../vendor/Improv"
MANAGED = {"bblanchon/arduinojson":"7.4.3", "lvgl/lvgl":"9.6.0",
           "espressif/mdns":"1.15.0"}
META = {"CMakeLists.txt", "idf_component.yml", "sbom.yml"}


def require(ok, message):
    """Reject unexpected dependencies or files."""
    if not ok:
        raise ValueError(message)


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys instead of silently overwriting."""


def unique_mapping(loader, node):
    """Construct a mapping with unique scalar keys."""
    result = {}
    for key, value in node.value:
        name = loader.construct_object(key)
        require(isinstance(name, str) and name not in result, "Duplicate/non-string key")
        result[name] = loader.construct_object(value)
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map", unique_mapping)


def manifest(path, override):
    """Validate the exact dependency manifest and requested override."""
    require(path.resolve() == path and path.is_file(), "Manifest path")
    require(path.stat().st_size <= 65536, "Manifest size")
    doc = yaml.load(path.read_text(), Loader=UniqueLoader)
    expected = {n: {"version": v} for n, v in MANAGED.items()}
    expected[PACKAGE] = {"override_path": override}
    require(doc == {"dependencies": expected}, "Manifest graph")
    return doc


def verify_component(root, pins):
    """Check exact files and hashes including generated metadata."""
    require(root.resolve() == root and root.is_dir(), "Vendor path")
    expected = set(pins)
    entries = list(root.rglob("*"))
    require(all(p.resolve() == p and (p.is_file() or p.is_dir())
                for p in entries), "Unsafe vendor entry")
    require({str(p.relative_to(root)) for p in entries if p.is_file()} ==
            expected, "Vendor file set")
    for name, digest in pins.items():
        path = root / name
        require(path.stat().st_nlink == 1 and path.stat().st_size <= 1024**2,
                "Vendor file bound")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                "Vendor digest")


def verify(root, pins):
    """Check portable dependencies inside a generated or exported tree."""
    require(root.resolve() == root and root.is_dir(), "Tree path")
    mf = root / "src/idf_component.yml"
    manifest(mf, OVERRIDE)
    vendor = root / "vendor/Improv"
    require((mf.parent / OVERRIDE).resolve() == vendor, "Relative closure")
    require({p.name for p in vendor.parent.iterdir()} == {"Improv"},
            "Unexpected vendor component")
    verify_component(vendor, pins)


def relocate(build, cache, pins):
    """Copy the exact component into the build and rewrite its one override."""
    mf = build / "src/idf_component.yml"
    doc = manifest(mf, str(cache))
    vendor = build / "vendor/Improv"
    require(not vendor.parent.exists(), "Existing vendor")
    for name, digest in pins.items():
        source = cache / name
        require(source.resolve() == source and source.is_file(), "Cache file")
        require(hashlib.sha256(source.read_bytes()).hexdigest() == digest,
                "Cache digest")
        target = vendor / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    doc["dependencies"][PACKAGE]["override_path"] = OVERRIDE
    mf.write_text(yaml.safe_dump(doc, sort_keys=False))
    verify(build, pins)
