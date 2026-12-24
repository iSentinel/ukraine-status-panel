#!/usr/bin/env python3
"""Verify exact .459 deterministic Web assets and cross-seed sorting IDs."""

import argparse
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / ("firmware/ukraine-status-panel-web-repro-"
               "preview-0.115.459-dev.yaml")
FORK = ROOT / "migrations/r43310-web459/components/web_server"
UPSTREAM = Path("/opt/esphome-2026.11.0/lib/python3.13/"
                "site-packages/esphome/components/web_server")
MAIN = ROOT / ("firmware/.esphome/.esphome/build/"
               "usp-web-repro-preview-0-115-459/src/main.cpp")
EVIDENCE = ROOT / "artifacts/r43310-deterministic-web459-20261120"
PINS = {
    YAML: "19d92dd2c44e9f8c403665ba98e4e1ec29d5ce42d29ba6e46c2290653e9a7d7c",
    FORK / "__init__.py":
        "1543577d6d56a5685684346dc66b93da23ff852020a3313d0ac168adea9e8c6f",
    MAIN: "cf4c095d4adb892bc9a22f8c192c2fc5eb8b200a9daa482ca031fa90855cef1a",
}
ASSETS = {
    "CSS_INCLUDE": "0592f8f0ee1e9e3eb3e61a1445c46ca55b996901442b502e6d687cba347bfb15",
    "JS_INCLUDE": "22fa6e18ddd7df9e83d5c19e309315ed5979ca5f46e75187bcd80b4cfc862e07",
}


def digest(path: Path) -> str:
    """Compute the digest of one actual firmware source or output."""
    return sha256(path.read_bytes()).hexdigest()


def policy(text: str) -> None:
    """Refuse random Python group identifiers or timestamp-bearing assets."""
    required = (
        "import hashlib\n",
        "gzip.compress(content_encoded, mtime=0)",
        "stable_sorting_group_id(group[CONF_ID])",
        "stable_sorting_group_id(config.get(CONF_SORTING_GROUP_ID))",
        'prefix = b"usp-web-sort-v1:"',
        'hashlib.sha256(prefix + label).digest()[:8]',
        "return 0",
    )
    if any(text.count(anchor) != 1 for anchor in required):
        raise ValueError("Web UI generator reproducibility policy violated")
    if text.count("def stable_sorting_group_id(") != 1:
        raise ValueError("Web UI stable sorting helper unavailable")


def upstream_diff() -> None:
    """Check only one Python component file differs from upstream."""
    original = {p.name: p for p in UPSTREAM.iterdir() if p.is_file()}
    altered = {p.name: p for p in FORK.iterdir() if p.is_file()}
    if original.keys() != altered.keys() or len(original) != 8:
        raise ValueError("Unexpected Web UI generator component files")
    for name, path in original.items():
        if name != "__init__.py" and path.read_bytes() != altered[name].read_bytes():
            raise ValueError("Unintended Web UI C++/resource change: " + name)
    code = (FORK / "__init__.py").read_text()
    policy(code)
    code = code.replace("import gzip\nimport hashlib\n", "import gzip\n")
    start = code.index("def stable_sorting_group_id(")
    end = code.index("# (css_url, js_url)", start)
    code = code[:start] + code[end:]
    code = code.replace("gzip.compress(content_encoded, mtime=0)",
                        "gzip.compress(content_encoded)")
    code = code.replace("stable_sorting_group_id(group[CONF_ID])",
                        "hash(group[CONF_ID])")
    code = code.replace("stable_sorting_group_id(config.get(CONF_SORTING_GROUP_ID))",
                        "hash(config.get(CONF_SORTING_GROUP_ID))")
    if code != original["__init__.py"].read_text():
        raise ValueError("Additional unreviewed patch in Web component")


def asset_checks(main: str) -> None:
    """Require original decompressed assets and zero gzip timestamp."""
    for label, expected in ASSETS.items():
        marker = "ESPHOME_WEBSERVER_" + label + "[]"
        rows = [row for row in main.splitlines() if marker in row]
        if len(rows) != 1:
            raise ValueError("Missing exact embedded Web resource")
        match = re.search(r"\{(.*)\};", rows[0])
        if match is None:
            raise ValueError("Wrong embedded Web array")
        compressed = bytes(int(value) for value in match.group(1).split(","))
        if compressed[:3] != b"\x1f\x8b\x08" or compressed[4:8] != b"\0" * 4:
            raise ValueError("Web gzip metadata not deterministic")
        if sha256(gzip.decompress(compressed)).hexdigest() != expected:
            raise ValueError("Compressed Web resource payload changed")


def groups(main: str) -> int:
    """Require stable configured group IDs and consistent entity references."""
    names = re.findall(r"^    - id: (web_group_\w+)$", YAML.read_text(), re.M)
    if len(names) != 10 or len(set(names)) != 10:
        raise ValueError("Configured web groups changed")
    values = {
        int.from_bytes(sha256(b"usp-web-sort-v1:" + n.encode()).digest()[:8],
                       "big") for n in names
    }
    if len(values) != 10:
        raise ValueError("Sorting group ID collision")
    actual = {int(value) for value in re.findall(
        r"add_sorting_group\((\d+)ULL", main)}
    if actual != values:
        raise ValueError("Generated sorting groups differ from stable IDs")
    linked = {int(value) for value in re.findall(
        r"add_entity_config\([^,\n]+,[^,\n]+,\s*(\d+)(?:ULL|LL)?\)", main)}
    if not linked or not (linked & values) or not linked <= values | {0}:
        raise ValueError("Web settings refer to wrong sorting group IDs")
    return len(values)


def negative() -> int:
    """Reject seven source changes that reintroduce randomized Web UI code."""
    source = (FORK / "__init__.py").read_text()
    changes = (
        ("mtime=0", "mtime=None"),
        ("stable_sorting_group_id(group[CONF_ID])", "hash(group[CONF_ID])"),
        ("stable_sorting_group_id(config.get(CONF_SORTING_GROUP_ID))",
         "hash(config.get(CONF_SORTING_GROUP_ID))"),
        ('prefix = b"usp-web-sort-v1:"', 'prefix = b"random:"'),
        ("hashlib.sha256(prefix + label).digest()[:8]", "hash(label)"),
        ("import hashlib\n", "import random\n"),
        ("return 0", "return hash(None)"),
    )
    rejected = 0
    for before, after in changes:
        if source.count(before) != 1:
            raise ValueError("Mutation anchor in Web generator drifted")
        try:
            policy(source.replace(before, after))
        except ValueError:
            rejected += 1
    return rejected


def main() -> None:
    """Prove stable generated C++, never claim binary or physical acceptance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    for path, expected in PINS.items():
        if digest(path) != expected:
            raise ValueError("Exact .459 source or generated C++ SHA changed")
    upstream_diff()
    source = MAIN.read_text()
    asset_checks(source)
    count = groups(source)
    hashes = []
    for seed in ("10001", "99991"):
        line = (EVIDENCE / ("main-seed" + seed + ".sha256")).read_text()
        hashes.append(line.split()[0])
    if hashes != [PINS[MAIN]] * 2:
        raise ValueError("Full Web codegen differs across random hash seeds")
    if negative() != 7:
        raise ValueError("Non-deterministic Web mutation was accepted")
    logger.info("R43310_WEB459=DETERMINISTIC_CODEGEN_PASS "
                "seeds=2 sorting_groups={} assets=2 mutations=7 "
                "binary_repro=NOT_TESTED ota=0", count)


if __name__ == "__main__":
    main()
