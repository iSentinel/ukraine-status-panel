#!/usr/bin/env python3
"""Native negative QA for QR423 saved compiler input graph."""

import argparse
import importlib.util
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/firmware-423-compiler-input-graph.py"


def import_audit():
    """Load read-only compiler analysis without running its CLI."""
    spec = importlib.util.spec_from_file_location("qr423compgraph", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(operation):
    """Require invalid or altered inputs to fail without file writes."""
    try:
        operation()
    except (ValueError, KeyError, TypeError, AssertionError):
        return 1
    raise AssertionError("Compiler input graph tampering was accepted")


def path_cases(module, historical_root):
    """Reject unexpected toolchain origins and missing custom directories."""
    result = module.inspect(historical_root)
    assert result["historical_reference_used"] is True
    assert result["compile_command_count"] == 1628
    assert result["generated_local_cpp_direct_matches"] == 59
    assert result["covered_local_components"] == 26
    assert result["independent_rebuild_executed"] is False
    count = 1
    for bad in ("/tmp/forged.cpp", "/opt/unknown/sdk.cpp",
                "/root/config/private/unrelated.cpp"):
        count += reject(lambda: module.categorize(Path(bad)))
    assert module.local_original(Path("/tmp/forged.cpp")) is None
    count += 1
    return count


def tamper_cases(module, historical_root):
    """Simulate altered saved DB digest without changing the actual file."""
    original_digest = module.digest
    qa = json.loads(module.INVENTORY.read_text())
    assert qa["source_file_count"] == 523
    count = 1

    def forged(path):
        """Supply a fake QA database digest only in memory."""
        if path == module.DB:
            return "0" * 64
        return original_digest(path)

    try:
        module.digest = forged
        count += reject(lambda: module.inspect(historical_root))
    finally:
        module.digest = original_digest
    assert module.inspect(historical_root)["gcc_depfiles_count"] == 0
    return count + 1


def restore_sht4x_reference(historical):
    """Use the exact archived sensor source for the historical QR423 graph."""
    path = Path("components/usp_optional_sht4x/optional_sht4x.cpp")
    archived = (ROOT / "artifacts/review433-weather-room-preview-20261118/r2"
                / "before" / path)
    target = historical / path
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(archived, target)


def main():
    """Run source-only checks with an ordinary --help interface."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = import_audit()
    reference = ROOT / "artifacts/review-fixes-20261116/before"
    count = reject(module.inspect)
    with TemporaryDirectory(prefix="qr423-compiler-historical-") as tmp:
        historical = Path(tmp)
        shutil.copytree(reference, historical, dirs_exist_ok=True)
        backups = (
            ROOT / "artifacts/review433-neptun-schema-20261117/prechange",
            ROOT / "artifacts/review433-neptun-freshness-20261117/prechange",
        )
        for folder in backups:
            for name in ("neptun_alert_parser.cpp", "neptun_client.cpp"):
                saved = folder / name
                if not saved.exists():
                    continue
                target = historical / "components/usp_neptun" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(saved, target)
        alarm_saved = (ROOT / "artifacts/review433-alarm-nvs-20261118/"
                       "prechange/alarm_manager.cpp")
        assert alarm_saved.is_file()
        alarm_target = historical / "components/usp_alarm/alarm_manager.cpp"
        alarm_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(alarm_saved, alarm_target)
        outage_saved = (ROOT / "artifacts/review433-outage-frame-20261118/"
                        "prechange/outage_client.cpp")
        outage_target = historical / "components/usp_outage/outage_client.cpp"
        assert outage_saved.is_file()
        outage_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(outage_saved, outage_target)
        restore_sht4x_reference(historical)
        count += path_cases(module, historical)
        count += tamper_cases(module, historical)
    logger.info("QR423_COMPILER_SOURCE_GRAPH_NATIVE=PASS cases={} "
                "firmware_builds=0 ota=0 uart=0", count)


if __name__ == "__main__":
    main()
