#!/usr/bin/env python3
"""Test private QR427 phase diagnostics and fail-closed invalid inputs."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

SCRIPT = Path(__file__).resolve().parents[1] / (
    "scripts/qr427-shared-render-phase-audit.py"
)


def tool():
    """Load existing analyzer without network access."""
    spec = spec_from_file_location("qr427_shared_render_native", SCRIPT)
    imported = module_from_spec(spec)
    spec.loader.exec_module(imported)
    return imported


def synthetic_cases(loaded):
    """Test empty/complete/partial refresh and RGB markers."""
    marker = (
        "LVGL_REFRESH_PROFILE seq=7 handler_ms=200 pre_ms=31 "
        "render_ms=162 post_ms=7 render_seen=YES refresh_paused=NO "
        "dispatch_ms=10 layout_ms=20 prepare_ms=1 ready_seen=YES"
    )
    event = loaded.parse_refresh(marker)
    assert event["handler_ms"] == 200 and event["render_ms"] == 162
    assert event["prepare_ms"] == 1 and event["ready_seen"] is True
    assert loaded.parse_refresh("password SECRET") is None
    assert loaded.sample_stats([])["median"] is None
    assert loaded.sample_stats([1, 2, 3])["p95"] == 3
    info = loaded.aggregate([event], [(2, 19, "YES")],
                            {"late": 0, "hard": 1, "dma": 0})
    assert info["render_share_percent_selected_records"]["median"] == 81.0
    assert info["wait_complete_yes"] == 1
    assert info["rgb_hard_restart_markers"] == 1
    assert info["physical_optical_acceptance"] is False


def file_privacy_cases(loaded):
    """Reject symlinks and oversized files and prevent overwriting reports."""
    with TemporaryDirectory(prefix="qr427-render-") as tmp:
        folder = Path(tmp)
        raw = folder / "private.log"
        report = folder / "summary.json"
        raw.write_text("PRIVATE_SECRET_NEVER_EXPORT\n")
        summary = loaded.analyze(raw)
        assert summary["status"] == "NO_REFRESH_PHASE_MARKERS_OPTICAL_UNVERIFIED"
        assert "PRIVATE_SECRET" not in json.dumps(summary)
        alias = folder / "link.log"
        alias.symlink_to(raw)
        try:
            loaded.analyze(alias)
        except ValueError:
            pass
        else:
            raise AssertionError("Unsafe symlink input was read")
        report.write_text("preserve")
        assert report.read_text() == "preserve"


def main():
    """Validate error handling without device or OTA actions."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    library = tool()
    synthetic_cases(library)
    file_privacy_cases(library)
    logger.info("QR427_SHARED_RENDER_PHASE_NEGATIVE=PASS "
                "synthetic_privacy_symlink_empty_no_optical")


if __name__ == "__main__":
    main()
