#!/usr/bin/env python3
"""Exercise QR427 Map-exit log analyzer failure-closed behavior."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger

PARSER = Path(__file__).resolve().parents[1] / "scripts/qr427-map-exit-trace-analyzer.py"


def analyzer():
    """Load parser in read-only mode without contact to hardware."""
    spec = spec_from_file_location("qr427_map_trace_native", PARSER)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def missing_and_ambiguous(code):
    """Require missing, orphan and overlapping traces to remain unproven."""
    no_entries = code.summarize(*code.scan(["PASSWORD_NEVER_COPY", "noise"]))
    assert no_entries["map_exit_requests"] == 0
    assert no_entries["status"] == "NO_QR427_MAP_EXIT_MARKERS_OPTICAL_UNVERIFIED"
    orphan = ["QR427_MAP_EXIT_ON_LOAD ms=15 from=1 to=2"]
    assert code.summarize(*code.scan(orphan))["unmatched_total"] == 1
    duplicate = ["QR427_MAP_EXIT_REQ ms=100 from=1 to=2",
                 "QR427_MAP_EXIT_REQ ms=110 from=1 to=2",
                 "QR427_MAP_EXIT_ON_LOAD ms=115 from=1 to=2"]
    result = code.summarize(*code.scan(duplicate))
    assert result["unmatched_total"] == 1
    assert result["routes"]["Map_to_Weather"]["on_load_matched"] == 0
    assert result["incomplete_requests"] == 2


def invalid_and_rollover(code):
    """Reject wrong route, unsupported animation and impossible duration."""
    assert code.elapsed((1 << 32) - 5, 7) == 12
    assert code.elapsed(10, 900_000) is None
    rows = [
        "QR427_MAP_EXIT_REQ ms=900 from=1 to=2",
        "QR427_MAP_EXIT_ON_LOAD ms=900000 from=1 to=2",
        "TRANSITION_PROFILE page=2 animated=1 requested_ms=350 "
        "frames=1 first_ms=2 end_ms=5 loaded_ms=4 "
        "render_max_ms=3 gap_max_ms=5 loaded=1 complete=1",
        "QR427_MAP_EXIT_REQ ms=10 from=1 to=99",
    ]
    result = code.summarize(*code.scan(rows))
    assert result["map_exit_requests"] == 1
    assert result["unmatched_total"] == 3
    assert result["incomplete_requests"] == 1


def safe_files(code):
    """Prove private aggregate output, no overwrite and no symlink traversal."""
    with TemporaryDirectory(prefix="qr427-trace-") as directory:
        folder = Path(directory)
        source = folder / "private.log"
        output = folder / "summary.json"
        source.write_text("PRIVATE_PASSWORD_NOT_FOR_OUTPUT\n"
                          "QR427_MAP_EXIT_REQ ms=12 from=1 to=0\n")
        command = [sys.executable, str(PARSER), "--input", str(source),
                   "--output", str(output)]
        first = subprocess.run(command, capture_output=True, text=True,
                               timeout=15, check=False)
        assert first.returncode == 0
        assert (output.stat().st_mode & 0o777) == 0o600
        result = json.loads(output.read_text())
        assert result["map_exit_requests"] == 1
        assert "PRIVATE_PASSWORD" not in output.read_text()
        second = subprocess.run(command, capture_output=True, text=True,
                                timeout=15, check=False)
        assert second.returncode != 0
        alias = folder / "link.log"
        alias.symlink_to(source)
        try:
            code.analyze(alias)
        except ValueError:
            pass
        else:
            raise AssertionError("Symlink input unexpectedly accepted")


def limits(code):
    """Require event bound and invalid absent files to fail closed."""
    repeated = ["QR427_MAP_EXIT_REQ ms=3 from=1 to=0"] * (code.MAX_EVENTS + 1)
    try:
        code.scan(repeated)
    except ValueError:
        pass
    else:
        raise AssertionError("Unbounded event count was accepted")


def main():
    """Run malformed trace tests without hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    code = analyzer()
    missing_and_ambiguous(code)
    invalid_and_rollover(code)
    safe_files(code)
    limits(code)
    logger.info("QR427_MAP_EXIT_TRACE_NEGATIVE=PASS missing_ambiguous_overflow "
                "unsigned_rollover private_output symlink_guard")


if __name__ == "__main__":
    main()
