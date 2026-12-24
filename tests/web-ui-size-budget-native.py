#!/usr/bin/env python3
"""Validate the gzip-based Web UI flash budget and its boundaries."""

import argparse
import importlib.util
import os
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch
from pathlib import Path
import random
import string

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "scripts/build-web-ui.py"
RUNTIME = ROOT / "firmware/webui/usp-web-ui.js"


def load_build_module() -> ModuleType:
    """Load the production builder without depending on its filename syntax."""
    spec = importlib.util.spec_from_file_location("usp_build_web_ui", BUILD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def incompressible_text(length: int) -> str:
    """Create deterministic printable data whose gzip size stays large."""
    rng = random.Random(120240)
    alphabet = string.ascii_letters + string.digits + string.punctuation
    return "".join(rng.choice(alphabet) for _ in range(length))


def snapshot_cases(module: ModuleType) -> None:
    """Reject unsafe files and preserve universal-newline compatibility."""
    with TemporaryDirectory() as name:
        root = Path(name)
        source = root / "source.js"
        source.write_bytes(b"one\r\ntwo\r")
        if module.read_asset(source) != ("one\ntwo\n", 9):
            raise AssertionError("Snapshot newline or length mismatch")
        alias = root / "alias"
        alias.symlink_to(source)
        fifo = root / "fifo"
        os.mkfifo(fifo)
        empty = root / "empty"
        empty.touch()
        invalid = root / "invalid"
        invalid.write_bytes(b"\xff")
        for path in (alias, fifo, empty, invalid, root, root / "missing"):
            try:
                module.read_asset(path)
            except (OSError, ValueError):
                continue
            raise AssertionError("Unsafe asset accepted")
        with patch.object(module, "MAX_ASSET_BYTES", 8):
            try:
                module.read_asset(source)
            except ValueError:
                pass
            else:
                raise AssertionError("Oversized asset accepted")


def main() -> None:
    """Prove raw >32 KiB may pass while compressed >16 KiB fails closed."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_build_module()
    runtime = RUNTIME.read_text()
    current = module.enforce_budget(runtime)
    if module.GZIP_BUDGET_BYTES != 16384 or current >= module.GZIP_BUDGET_BYTES:
        raise AssertionError("Unexpected current gzip budget")

    compressible = "const pad='" + ("A" * 40000) + "';"
    if (len(compressible.encode()) <= 32768
            or module.enforce_budget(compressible) >= module.GZIP_BUDGET_BYTES):
        raise AssertionError("Compressible boundary failed")

    noisy = incompressible_text(26000)
    if module.gzip_size(noisy) <= module.GZIP_BUDGET_BYTES:
        raise AssertionError("Invalid oversized fixture")
    try:
        module.enforce_budget(noisy)
    except SystemExit as exc:
        if "gzip size" not in str(exc):
            raise AssertionError("Unexpected budget diagnostic") from exc
    else:
        raise AssertionError("compressed over-budget fixture was accepted")

    snapshot_cases(module)
    print(
        "WEB_UI_SIZE_BUDGET=PASS "
        f"current_gzip={current} budget={module.GZIP_BUDGET_BYTES} "
        "raw_over_32k_allowed=1 gzip_over_budget_rejected=1"
    )


if __name__ == "__main__":
    main()
