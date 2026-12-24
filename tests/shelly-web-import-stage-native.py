#!/usr/bin/env python3
"""Offline Shelly backup migration and rejection fixtures."""

import importlib.util
from pathlib import Path

from loguru import logger


def load_tool():
    """Import future-only plan validator without network or Web UI."""
    file = Path(__file__).with_name("shelly-web-import-stage.py")
    spec = importlib.util.spec_from_file_location("shelly_web_stage", file)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def legacy_fixture():
    """Represent the current v1 safe backup without credentials."""
    return {"schema": "usp-safe-config-v1", "settings": {
        "shelly": {"enabled": "ON", "host": "192.0.2.178",
                   "port": 80, "channel": "Channel 0"}}}


def test_legacy(tool):
    """Preserve network settings but fail closed before model discovery."""
    result = tool.convert_backup(legacy_fixture())
    assert result["host"] == "192.0.2.178"
    assert result["channel"] == "Channel 0"
    assert result["model"] == "Unconfigured"
    assert result["requested_enabled"] and not result["enabled"]
    assert not result["settings_applied"]
    assert tool.valid_host("shelly.lan")
    legacy = legacy_fixture()
    legacy["settings"]["shelly"]["port"] = "80"
    assert tool.convert_backup(legacy)["port"] == 80
    legacy["settings"]["shelly"]["port"] = 80.0
    assert tool.convert_backup(legacy)["port"] == 80
    for invalid in ("http://shelly.lan", "", "x..local", "host:80"):
        assert not tool.valid_host(invalid)


def test_v2(tool):
    """Validate explicit model/phase settings before staged import."""
    base = legacy_fixture()
    base["schema"] = "usp-safe-config-v2"
    settings = base["settings"]["shelly"]
    settings.update(model="Pro 3EM", profile="Triphase",
                    channel="None", phase="B")
    plan = tool.convert_backup(base)
    assert plan["phase"] == "B" and not plan["enabled"]
    settings["channel"] = "Channel 1"
    try:
        tool.convert_backup(base)
    except ValueError:
        pass
    else:
        raise AssertionError("Ambiguous phase/channel was accepted")


def test_rejection(tool):
    """Reject malformed backup fields and unsupported identity strings."""
    base = legacy_fixture()
    base["settings"]["shelly"]["port"] = 0
    try:
        tool.convert_backup(base)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid port was accepted")


def test_host_drift_and_v1_identity_injection(tool):
    """Warn on stale factory default and reject forged v1 model fields."""
    old = legacy_fixture()
    plan = tool.convert_backup(old, "192.0.2.179")
    assert plan["host"] == "192.0.2.178"
    assert plan["host_mismatch_notice"] == (
        "SAVED_HOST_DIFFERS_FROM_OLD_DEFAULT")
    assert not plan["enabled"] and not plan["network_auto_discovery"]
    assert tool.convert_backup(old, "192.0.2.178")[
        "host_mismatch_notice"] == "NONE"
    old["settings"]["shelly"]["model"] = "Pro 3EM"
    try:
        tool.convert_backup(old, "192.0.2.179")
    except ValueError:
        pass
    else:
        raise AssertionError("v1 backup model override was accepted")


def main():
    """Exercise safe backup plans without connecting to hardware."""
    tool = load_tool()
    test_legacy(tool)
    test_v2(tool)
    test_rejection(tool)
    test_host_drift_and_v1_identity_injection(tool)
    logger.info("SHELLY_WEB_IMPORT_STAGE_NATIVE=PASS legacy v2 failclosed")


if __name__ == "__main__":
    main()
