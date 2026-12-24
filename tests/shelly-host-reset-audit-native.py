#!/usr/bin/env python3
"""Offline regression cases for Shelly factory-reset source-host drift."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


def load_module():
    """Load the static auditor without device connections."""
    source = Path(__file__).with_name("shelly-host-reset-audit.py")
    spec = spec_from_file_location("shelly_reset_audit", source)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_default_host(module):
    """Check drift, matching default and incomplete persistence config."""
    text = ('  - platform: template\n'
            '    id: web_shelly_host\n'
            '    restore_value: true\n'
            '    initial_value: "192.0.2.179"\n'
            '  - platform: template\n'
            '    id: web_next_setting\n')
    report = module.analyze(text, "192.0.2.178")
    assert report["status"] == "FACTORY_RESET_HOST_DRIFT_OPEN"
    assert report["factory_reset_drift"] and report["restore_value"]
    assert not module.analyze(text, "192.0.2.179")["factory_reset_drift"]
    try:
        module.analyze(text.replace("restore_value: true", ""), ".178")
    except ValueError:
        pass
    else:
        raise AssertionError("Incomplete Shelly persistence passed")


def test_strict_cli_gate():
    """Keep drift evidence but fail strict release checks with exit code 2."""
    with TemporaryDirectory(prefix="usp-shelly-reset-") as directory:
        folder = Path(directory)
        source = folder / "configuration.yaml"
        output = folder / "drift.json"
        source.write_text(
            "    id: web_shelly_host\n"
            "    restore_value: true\n"
            '    initial_value: "192.0.2.179"\n')
        cmd = [sys.executable, str(Path(__file__).with_name(
            "shelly-host-reset-audit.py")), "--source", str(source),
            "--active-host", "192.0.2.178",
            "--strict", "--output", str(output)]
        result = subprocess.run(cmd, capture_output=True, timeout=8)
        assert result.returncode == 2
        assert json.loads(output.read_text())["factory_reset_drift"]


def main():
    """Check future release safeguards without changing firmware YAML."""
    module = load_module()
    test_default_host(module)
    test_strict_cli_gate()
    logger.info("SHELLY_HOST_RESET_AUDIT_NATIVE=PASS drift persistence")


if __name__ == "__main__":
    main()
