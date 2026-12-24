#!/usr/bin/env python3
"""Qualify stack report parsing and optimization checks without compilation."""
import argparse
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def require(ok: bool, label: str) -> None:
    """Fail explicitly in normal and optimized Python."""
    if not ok:
        raise AssertionError(label)
    logger.info("PASS {}", label)


def load_module(path: Path) -> ModuleType:
    """Import the offline checks without invoking the compiler CLI."""
    spec = importlib.util.spec_from_file_location("spotify_stack", path)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load stack analyzer")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject_frame(module: ModuleType, root: Path, rows: list[str], label: str) -> None:
    """Require explicit refusal of malformed synthetic stack evidence."""
    (root / "stack-target.su").write_text("\n".join(rows) + "\n")
    try:
        module.check_frames(root)
    except ValueError:
        require(True, label)
    else:
        raise AssertionError(label)


def frame_cases(module: ModuleType, root: Path) -> None:
    """Exercise valid boundary values and invalid reports."""
    rows = [f"source.cpp:1:1:{symbol}(void)\t{limit}\tstatic"
            for symbol, limit in module.LIMITS.items()]
    (root / "stack-target.su").write_text("\n".join(rows) + "\n")
    require(module.check_frames(root) == module.LIMITS, "exact per-frame budgets")
    symbol = next(iter(module.LIMITS))
    prefix = f"source.cpp:1:1:{symbol}(void)"
    cases = (
        (rows[1:], "missing required frame"),
        (rows + [rows[0]], "duplicate required frame"),
        ([prefix + "\t257\tstatic"] + rows[1:], "specific budget overflow"),
        ([prefix + "\t-1\tstatic"] + rows[1:], "negative size"),
        ([prefix + "\t1.5\tstatic"] + rows[1:], "fractional size"),
        ([prefix + "\t1\tdynamic"] + rows[1:], "dynamic required frame"),
        (rows + ["other()\t3073\tstatic"], "global budget overflow"),
        (rows + ["other()\t2\tdynamic"], "dynamic other frame"),
        (rows + ["malformed"], "malformed row"),
        ([], "empty report"),
    )
    for data, label in cases:
        reject_frame(module, root, data, label)


def flag_cases(module: ModuleType, root: Path) -> None:
    """Check production optimization without executing the command string."""
    config = root / "config"
    config.mkdir()
    header = config / "sdkconfig.h"
    header.write_text("#define CONFIG_COMPILER_OPTIMIZATION_SIZE 1\n")
    row = {"command": "synthetic-compiler -Os", "directory": str(root)}
    module.require_production_flags(row)
    require(True, "production optimization")
    for command in ("synthetic-compiler -O0", "synthetic-compiler -Os -O2",
                    "synthetic-compiler"):
        try:
            module.require_production_flags({**row, "command": command})
        except ValueError:
            require(True, "reject optimization " + command)
        else:
            raise AssertionError(command)
    header.write_text("#define CONFIG_COMPILER_OPTIMIZATION_SIZE 10\n")
    try:
        module.require_production_flags(row)
    except ValueError:
        require(True, "reject incorrect sdkconfig")
    else:
        raise AssertionError("incorrect sdkconfig")


def main() -> None:
    """Run sixteen synthetic checks in disposable storage."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", type=Path, default=ROOT / "scripts/check-spotify-esp-stack.py")
    args = parser.parse_args()
    module = load_module(args.script)
    with TemporaryDirectory(prefix="usp-eng02-stack-report-") as folder:
        root = Path(folder)
        frame_cases(module, root)
        flag_cases(module, root)


if __name__ == "__main__":
    main()
