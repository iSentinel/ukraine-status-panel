#!/usr/bin/env python3
"""Check boot contamination and missing physical frame provenance offline."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/lcd-switch-evidence-gate.py"


def load_gate():
    """Import the standalone parser without contacting the ESP32."""
    spec = spec_from_file_location("usp_lcd_switch_gate", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def model_cases(module):
    """Require blockers even when apparent software timing is healthy."""
    boot = module.analyze(b"[I][app]: Running through setup()\n"
                          b"LVGL_SETUP_PROFILE phase=start\n")
    assert boot["status"]=="BOOT_CONTAMINATED_NO_SWITCH_ACCEPTANCE"
    assert "startup_contaminates_runtime_timing" in boot["blockers"]
    clean = module.analyze(b"LVGL_FLUSH_WAIT_PROFILE complete=YES\n")
    assert clean["status"]=="NO_SCREEN_SWITCH_EVIDENCE"
    event = module.analyze(b"TRANSITION_PROFILE complete=1\n")
    assert event["status"]=="TRANSITION_LOG_ONLY_HW_CONFIRMATION_MISSING"
    assert "hardware_frame_trace_missing" in event["blockers"]
    failed = module.analyze(b"TRANSITION_PROFILE\n"
                             b"Native RGB frame timeout confirmed\n")
    assert failed["counts"]["hard_restart"] == 1
    for sample in (boot, clean, event, failed):
        assert sample["screen_switch_flicker_absent_proven"] is False
        assert sample["manual_visual_acceptance"] is False
    assert module.ANSI.sub("", "\x1b[0;32mTEST\x1b[0m") == "TEST"
    return 5


def cli_cases():
    """Reject bad evidence and existing outputs without UART access."""
    with TemporaryDirectory(prefix="usp-switch-evidence-") as folder:
        directory = Path(folder)
        log = directory / "test.raw"
        output = directory / "report.json"
        log.write_bytes(b"LVGL_SETUP_PROFILE phase=start\n")
        call = [sys.executable, str(SCRIPT),
                "--log", str(log), "--output", str(output)]
        completed = subprocess.run(call, capture_output=True,
                                   text=True, timeout=10)
        assert completed.returncode == 0
        assert json.loads(output.read_text())[
            "status"] == "BOOT_CONTAMINATED_NO_SWITCH_ACCEPTANCE"
        again = subprocess.run(call, capture_output=True,
                               text=True, timeout=10)
        assert again.returncode == 2
        assert not (directory / "irrelevant.json").exists()
    return 2


def main():
    """Run synthetic diagnostics; no hardware or filesystem mutation."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checks = model_cases(load_gate()) + cli_cases()
    logger.info("LCD_SCREEN_SWITCH_EVIDENCE_NATIVE=PASS cases={} "
                "physical_acceptance=False uart_contact=False", checks)


if __name__ == "__main__":
    main()
