#!/usr/bin/env python3
"""Reject non-path mutations and verify the .463 codegen receipt."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def load():
    """Import the production audit without running its CLI."""
    spec = spec_from_file_location(
        "codegen463", ROOT / "scripts/r43317-codegen463-path-audit.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(callback):
    """Require a strict validation error for an altered input."""
    try:
        callback()
    except ValueError:
        return
    raise AssertionError("Unexpected codegen mutation accepted")


def main():
    """Check the real saved bytes and three negative mutations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    m = load()
    evidence = ROOT / m.BASE / "repro-audit-chat-061146"
    report = m.inspect(ROOT, evidence)
    assert report["historical_yaml_path_replacements"] == 2053
    assert report["historical_original_file_recovered"] is False
    assert report["release_go"] is False
    raw = (ROOT / m.FROZEN).read_bytes()
    prefix = str(ROOT).encode() + b"/"
    bad = raw.replace(prefix + m.YAML, b"other.yaml", 1)
    reject(lambda: m.canonical(bad, ROOT))
    changed = raw + b"\n// other code\n"
    reject(lambda: m.historical_from_compiled(changed, ROOT))
    changed = raw.replace(b'#line ', b'#line 9', 1)
    reject(lambda: m.historical_from_compiled(changed, ROOT))
    logger.info("CODEGEN463_PATH_AUDIT_NATIVE=PASS negative_cases=3")


if __name__ == "__main__":
    main()
