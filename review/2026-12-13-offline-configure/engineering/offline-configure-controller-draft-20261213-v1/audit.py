"""Validate the expected public476 dependency lock projection."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import yaml


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate keys in all mappings."""


def mapping(loader, node):
    """Construct a unique-key mapping."""
    result = {}
    for key, val in node.value:
        name = loader.construct_object(key)
        if not isinstance(name, str) or name in result:
            raise ValueError("Duplicate or invalid YAML key")
        result[name] = loader.construct_object(val)
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map", mapping)


def require(ok, msg):
    """Reject mismatches explicitly."""
    if not ok:
        raise ValueError(msg)


def read_lock(path):
    """Read a bounded lock document."""
    require(path.is_file() and path.resolve() == path, "Lock path")
    require(path.stat().st_size <= 65536, "Lock bound")
    return yaml.load(path.read_text(), Loader=UniqueLoader)


def verify(lock, pins, root, expected_manifest_hash):
    """Validate exact locked graph and local component source location."""
    doc = read_lock(lock)
    require(set(doc) == {"dependencies", "direct_dependencies", "manifest_hash",
                         "target", "version"}, "Top-level fields")
    require(doc["target"] == "esp32s3" and doc["version"] == "2.0.0",
            "Target or lock format")
    require(re.fullmatch("[0-9a-f]{64}", expected_manifest_hash) is not None
            and doc["manifest_hash"] == expected_manifest_hash, "Manifest identity")
    deps = doc["dependencies"]
    require(set(deps) == set(pins) | {"idf", "improv/Improv"}, "Graph")
    direct = doc["direct_dependencies"]
    require(isinstance(direct, list) and len(direct) == 4 and
            set(direct) == set(pins) | {"improv/Improv"}, "Direct graph")
    for name, row in pins.items():
        require(deps[name] == row, "Managed component drift: " + name)
    require(deps["idf"] == {"source": {"type": "idf"}, "version": "5.5.6"},
            "IDF identity")
    local = root / "vendor/Improv"
    require(local.resolve() == local and local.is_dir(), "Local component path")
    require(deps["improv/Improv"] == {"source": {"type": "local", "path": str(local)},
                                     "version": "*", "dependencies": []},
            "Local lock entry")


def main():
    """Run the lock checker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lock", type=Path)
    parser.add_argument("pins", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest_hash")
    args = parser.parse_args()
    verify(args.lock, json.loads(args.pins.read_text()), args.root,
           args.manifest_hash)
    print("LOCK_MODEL_AUDIT_PASS")


if __name__ == "__main__":
    main()
