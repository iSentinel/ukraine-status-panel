#!/usr/bin/env python3
"""Exercise QR427 page-load parser with incomplete or untrusted source."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

SCRIPT = Path(__file__).resolve().parents[1] / (
    "scripts/qr427-page-load-work-audit.py"
)


def audit():
    """Load exact read-only parser under test."""
    spec = spec_from_file_location("qr427_page_work_native", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_cases(code):
    """Reject omitted callbacks and ensure multiline actions are parsed."""
    direct = "        - script.execute: refresh_dashboard_ui"
    nested = ("        - script.execute:",
              "            id: sync_lcd_navigation_page")
    assert code.callbacks([direct, *nested]) == [
        "refresh_dashboard_ui", "sync_lcd_navigation_page"]
    try:
        code.on_load(["        widgets:", "        - label:"])
    except AssertionError:
        pass
    else:
        raise AssertionError("Missing on_load accepted")
    try:
        code.on_load(["        on_load:", "          - script.execute: x"])
    except AssertionError:
        pass
    else:
        raise AssertionError("Missing widgets boundary accepted")


def safe_source_cases(code):
    """Guard symlinks, absent source and exclusive report creation."""
    with TemporaryDirectory(prefix="qr427-page-work-") as name:
        folder = Path(name)
        raw = folder / "plain.yaml"
        link = folder / "link.yaml"
        result = folder / "report.json"
        raw.write_text("PRIVATE_SECRET_SHOULD_NOT_BE_PRINTED\n")
        link.symlink_to(raw)
        for item in (link, folder / "absent.yaml"):
            try:
                code.assess(item)
            except ValueError:
                pass
            else:
                raise AssertionError("Unsafe input path accepted")
        code.save(result, {"safe": True})
        assert json.loads(result.read_text()) == {"safe": True}
        assert (result.stat().st_mode & 0o777) == 0o600
        try:
            code.save(result, {"safe": False})
        except FileExistsError:
            pass
        else:
            raise AssertionError("Existing report overwritten")


def main():
    """Test malformed source, privacy and exclusive write behavior."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    code = audit()
    parse_cases(code)
    safe_source_cases(code)
    logger.info("QR427_PAGE_LOAD_WORK_NEGATIVE=PASS incomplete_source "
                "symlink_missing_source exclusive_output")


if __name__ == "__main__":
    main()
