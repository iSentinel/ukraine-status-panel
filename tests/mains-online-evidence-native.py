#!/usr/bin/env python3
"""Test Mains online evidence validation without network or panel access."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "tests/mains-online-evidence.py"


def load_module():
    """Load the hyphenated evidence validator."""
    spec = importlib.util.spec_from_file_location(
        "mains_evidence", MODULE_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def panel(channel=0, voltage=211.2):
    """Return one valid panel evidence object."""
    return {
        "version": "0.115.409-dev",
        "custom_actions_called": False,
        "qualified": True,
        "header_live_sample": True,
        "mains_channel_index": channel,
        "mains_voltage": voltage,
        "expected_header_text": f"{voltage:.0f}V",
    }


def shelly(channel=0, voltage=212.0):
    """Return one valid direct Shelly EM1 sample."""
    return {
        "id": channel,
        "voltage": voltage,
        "current": 0.1,
        "act_power": 10.0,
    }


def expect_failure(module, panel_data, shelly_data):
    """Require one evidence pair to fail validation."""
    try:
        module.build_result(panel_data, shelly_data, "0.115.409-dev")
    except ValueError:
        return
    raise AssertionError("Invalid evidence unexpectedly passed")


def positive_cases(module):
    """Verify both Mains channels and nonzero sample delta."""
    result = module.build_result(panel(), shelly(), "0.115.409-dev")
    assert result["expected_header_text"] == "211V"
    assert result["sample_delta_v"] > 0
    assert result["physical_visual_gate"] == "PENDING_HUMAN_VISUAL"
    result = module.build_result(
        panel(1, 229.6),
        shelly(1, 230.1),
        "0.115.409-dev",
    )
    assert result["expected_header_text"] == "230V"
    return 2


def negative_cases(module):
    """Verify unsafe, stale, and inconsistent evidence fails closed."""
    cases = []
    bad = panel()
    bad["qualified"] = False
    cases.append((bad, shelly()))
    bad = panel()
    bad["custom_actions_called"] = True
    cases.append((bad, shelly()))
    bad = panel()
    bad["expected_header_text"] = "999V"
    cases.append((bad, shelly()))
    cases.append((panel(), shelly(1)))
    bad_shelly = shelly()
    bad_shelly["voltage"] = None
    cases.append((panel(), bad_shelly))
    bad_panel = panel()
    bad_panel["mains_channel_index"] = True
    cases.append((bad_panel, shelly()))
    bad_panel = panel()
    bad_panel["mains_voltage"] = True
    cases.append((bad_panel, shelly()))
    bad_panel = panel()
    bad_panel["mains_voltage"] = "211.2"
    cases.append((bad_panel, shelly()))
    bad_panel = panel()
    bad_panel["mains_voltage"] = 10 ** 400
    cases.append((bad_panel, shelly()))
    bad_shelly = shelly()
    bad_shelly["id"] = False
    cases.append((panel(), bad_shelly))
    bad_shelly = shelly()
    bad_shelly["voltage"] = "212.0"
    cases.append((panel(), bad_shelly))
    for panel_data, shelly_data in cases:
        expect_failure(module, panel_data, shelly_data)
    return len(cases)


def invoke_cli(panel_file, shelly_file, destination):
    """Exercise the real offline CLI without contacting a panel."""
    return subprocess.run(
        [sys.executable, str(MODULE_PATH),
         "--panel-json", str(panel_file),
         "--shelly-json", str(shelly_file),
         "--expected-version", "0.115.409-dev",
         "--output", str(destination)],
        capture_output=True, text=True, timeout=15)


def malformed_mains_inputs(root, valid_panel, valid_shelly):
    """Create ambiguous and unsafe local files for negative CLI tests."""
    base = valid_panel.read_text()
    shelly_text = valid_shelly.read_text()
    nested = (base[:-1] + ',"extra":{"a":1,"a":2}}').encode()
    infinity = (base[:-1] + ',"extra":Infinity}').encode()
    overflow = (base[:-1] + ',"extra":1e999}').encode()
    depth = (base[:-1] + ',"extra":' + '[' * 80 +
             '0' + ']' * 80 + '}').encode()
    shelly_nan = (shelly_text[:-1] + ',"extra":NaN}').encode()
    corrupt = (
        ("duplicate-qualified", base.replace(
            '"qualified": true', '"qualified": false, '
            '"qualified": true', 1).encode(), True),
        ("nested-duplicate", nested, True),
        ("unused-nan", (base[:-1] + ',"extra":NaN}').encode(), True),
        ("unused-infinity", infinity, True),
        ("overflow-float", overflow, True),
        ("deep-nesting", depth, True),
        ("invalid-utf8", b'\xff' + base.encode(), True),
        ("truncated", base[:22].encode(), True),
        ("oversized", b' ' * 131073, True),
        ("shelly-duplicate-voltage", shelly_text.replace(
            '"voltage": 212.0',
            '"voltage": 185.0, "voltage": 212.0', 1).encode(), False),
        ("shelly-unused-nan", shelly_nan, False),
    )
    result = []
    for name, data, is_panel in corrupt:
        file = root / (name + ".json")
        file.write_bytes(data)
        result.append((name, file, is_panel))
    return result


def special_path_inputs(root, original):
    """Present linked parents, final links, FIFO and directory inputs."""
    link = root / "linked-input"
    link.symlink_to(original)
    parent = root / "linked-parent"
    parent.symlink_to(root, target_is_directory=True)
    fifo = root / "named-pipe"
    os.mkfifo(fifo)
    return (("linked-final", link), ("linked-ancestor", parent /
            original.name), ("fifo", fifo), ("directory", root))


def strict_saved_mains_cli_cases():
    """Check authenticated bytes and fail-closed unsafe file inputs."""
    with TemporaryDirectory(prefix="usp-mains-offline-qa-") as folder:
        root = Path(folder)
        panel_file, shelly_file = root / "panel.json", root / "shelly.json"
        panel_file.write_text(json.dumps(panel()))
        shelly_file.write_text(json.dumps(shelly()))
        receipt = root / "success.json"
        success = invoke_cli(panel_file, shelly_file, receipt)
        assert success.returncode == 0, success.stderr
        result = json.loads(receipt.read_text())
        assert result["status"] == "PASS"
        assert result["physical_visual_gate"] == "PENDING_HUMAN_VISUAL"
        assert result["strict_saved_json_verified"] is True
        assert result["panel_input_sha256"] == hashlib.sha256(
            panel_file.read_bytes()).hexdigest()
        assert result["shelly_input_sha256"] == hashlib.sha256(
            shelly_file.read_bytes()).hexdigest()
        inputs = malformed_mains_inputs(root, panel_file, shelly_file)
        inputs += [(name, path, True)
                   for name, path in special_path_inputs(root, panel_file)]
        for name, source, is_panel in inputs:
            output = root / (name + "-invalid-result.json")
            left = source if is_panel else panel_file
            right = shelly_file if is_panel else source
            attempt = invoke_cli(left, right, output)
            assert attempt.returncode != 0, (name, attempt.stderr)
            assert not output.exists(), name
    return 1 + len(inputs)


def main():
    """Run native evidence validation with synthetic snapshots."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_module()
    cases = positive_cases(module) + negative_cases(module)
    strict = strict_saved_mains_cli_cases()
    print(f"MAINS_STRICT_SAVED_JSON_CLI_NATIVE=PASS cases={strict} "
          "no_network=1")
    print(f"MAINS_ONLINE_EVIDENCE_NATIVE=PASS cases={cases} no_network=1")
    logger.info("MAINS_ONLINE_EVIDENCE_NATIVE=PASS cases={}", cases)


if __name__ == "__main__":
    main()
