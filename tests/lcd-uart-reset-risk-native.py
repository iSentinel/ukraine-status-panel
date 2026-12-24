#!/usr/bin/env python3
"""Verify dangerous USB-UART capture refuses to open without explicit consent."""

import argparse
import ast
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts/lcd-uart-readonly-capture.py"


def invoke(*params):
    """Call the script as a process without opening any hardware."""
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)  # Verify QA venv without pyserial.
    return subprocess.run([sys.executable, str(TOOL), *params],
                          cwd=ROOT, env=env, capture_output=True,
                          text=True, check=False, timeout=10)


def verify_refusal():
    """Refuse an actual named USB port before the opening path."""
    with TemporaryDirectory(prefix="usp-uart-safe-") as folder:
        raw = str(Path(folder) / "unopened.raw")
        report = str(Path(folder) / "unopened.json")
        result = invoke("--port", "/dev/serial/by-id/usb-1a86_USB_Single_Serial_5B90167791-if00",
                        "--duration", "15", "--raw", raw,
                        "--summary", report)
        assert result.returncode == 2
        assert "UART open may REBOOT ESP32" in result.stderr
        assert not Path(raw).exists() and not Path(report).exists()


def verify_static_safety():
    """Ensure script advertises reboot risk and never transmits bytes."""
    text = TOOL.read_text()
    tree = ast.parse(text)
    names = [node.name for node in ast.walk(tree)
             if isinstance(node, ast.FunctionDef)]
    assert {"arguments", "read_passively", "summarize", "main"} <= set(names)
    assert "--acknowledge-reset-risk" in text
    assert "import serial" not in text.split("def arguments")[0]
    assert "if not args.acknowledge_reset_risk:" in text
    assert "uart.dtr = False" in text and "uart.rts = False" in text
    assert "uart.write(" not in text
    assert "uart_open_may_reboot_esp32" in text
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            assert node.end_lineno - node.lineno + 1 <= 40


def main():
    """Prove default-off guard without contacting the ESP32."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    help_result = invoke("--help")
    assert help_result.returncode == 0
    assert "--acknowledge-reset-risk" in help_result.stdout
    verify_refusal()
    verify_static_safety()
    logger.info("LCD_UART_RESET_RISK_GUARD=PASS "
                "default_denied=True hardware_contact=False")


if __name__ == "__main__":
    main()
