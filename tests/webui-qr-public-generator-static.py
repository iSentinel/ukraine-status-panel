#!/usr/bin/env python3
"""Ensure public USB-only firmware excludes authenticated Web UI QR links."""

import argparse
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/ukraine-status-panel.yaml"
PUBLIC = ROOT / "firmware/ukraine-status-panel-public-first-flash.yaml"
GENERATOR = ROOT / "scripts/generate-public-first-flash.py"


def load_generator():
    """Import generator functions without launching the CLI."""
    spec = importlib.util.spec_from_file_location(
        "usp_qr_public_generator", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fails_closed(generator, source):
    """Reject an unexpected or missing QR section rather than leaking UI."""
    for source_token in (
            "    - include/usp_webui_qr_url.h\n",
            "                    id: settings_web_qr_title\n",
            "          lv_obj_add_flag(id(settings_web_qr_overlay), "
            "LV_OBJ_FLAG_HIDDEN);\n"):
        assert source_token in source
        changed = source.replace(source_token, "", 1)
        try:
            generator.strip_webui_qr(changed)
        except (RuntimeError, ValueError):
            continue
        raise AssertionError("QR removal must reject missing source contract")


def check_generated(generator):
    """Require exact checked-in public output without Web UI or QR data."""
    generated = generator.generate(SOURCE)
    checked = PUBLIC.read_text(encoding="utf-8")
    assert generated == checked
    for token in ("usp_webui_qr", "settings_web_qr", "qrcode:",
                  "web_server_password", "\nweb_server:\n"):
        assert token not in generated, token
    assert "improv_serial:\n" in generated
    return generated


def main():
    """Run reproducibility and fail-closed checks with -h/--help."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    generator = load_generator()
    source = SOURCE.read_text(encoding="utf-8")
    fails_closed(generator, source)
    check_generated(generator)
    logger.info("WEBUI_QR_PUBLIC_PROFILE=PASS exact_public=True "
                "no_qr=True fail_closed=3")


if __name__ == "__main__":
    main()
