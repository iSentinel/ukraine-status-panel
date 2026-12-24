#!/usr/bin/env python3
"""Offline regression for saved Shelly recovery evidence validation."""

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from loguru import logger


def load_module():
    """Import script without performing hardware calls."""
    source = Path(__file__).with_name("shelly-offline-online-acceptance.py")
    spec = spec_from_file_location("shelly_acceptance", source)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot(online=False):
    """Create synthetic qualified and disconnected readback records."""
    values = {
        "Shelly Host": "192.0.2.178",
        "Shelly Endpoint": "192.0.2.178:80",
        "Shelly Status": "CONNECTED" if online else "OFFLINE",
        "Shelly HTTP Status": "200",
        "Shelly CH0 Voltage": 213.4,
    }
    return {
        "version": "0.115.415-dev", "qualified": online,
        "reason": "VALID_LIVE_SAMPLE" if online else "SHELLY_NOT_CONNECTED",
        "mains_channel_index": 0,
        "mains_voltage": 213.4 if online else None,
        "expected_header_text": "213V" if online else "--",
        "header_live_sample": online, "custom_actions_called": False,
        "values": values,
    }


def test_recovery(module):
    """Require two successful live records after a genuine offline state."""
    with TemporaryDirectory() as directory:
        files = [Path(directory) / f"{i}.json" for i in range(3)]
        for index, path in enumerate(files):
            path.write_text(json.dumps(snapshot(online=index > 0)))
        args = SimpleNamespace(offline=files[0], online=files[1:],
                               expected_version="0.115.415-dev",
                               expected_host="192.0.2.178")
        result = module.analyze(args)
        assert result["status"].startswith("PASS_")
        assert len(result["online"]) == 2
        assert not result["visual_lcd_confirmed"]
        bad = snapshot(online=True)
        bad["values"]["Shelly Endpoint"] = "192.0.2.179:80"
        files[2].write_text(json.dumps(bad))
        try:
            module.analyze(args)
        except ValueError:
            pass
        else:
            raise AssertionError("Wrong endpoint was accepted")


def main():
    """Run the saved snapshot fixtures without device access."""
    module = load_module()
    test_recovery(module)
    logger.info("SHELLY_OFFLINE_ONLINE_NATIVE=PASS recovery mismatch")


if __name__ == "__main__":
    main()
