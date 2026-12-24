"""Read-only release readiness for exact frozen Ukraine Status Panel .461."""

from datetime import datetime
from pathlib import Path

from review433_readiness459 import digest_file, read_json
from review433_expanded461 import collect_expanded


ROOT = Path(__file__).resolve().parents[1]
BASE = Path("artifacts/review433-weather-quality461-20261120")
FROZEN = BASE / "frozen-461"
RUN = BASE / "full461-1926/receipt-final.json"
MANIFEST_SHA = "144b4d82d28ae516ca6e521e5da7aeaa5a75a25f32be399a3c4591128684e05d"
RUN_SHA = "29826dc7eee8e5493f01edb2fcb782376fe031b6000c89dc8059f1c1a34972dc"
OTA_SHA = "39434137dd66816b9a21253b8fa149e09b92d59e4a9365e26216f0f1b12cab5d"
VERSION = "0.115.461-dev"
PARENT = Path("artifacts/r43310-deterministic-web459-20261120/"
              "frozen-459/build-evidence.json")
PARENT_SHA = "38e66b1a39d320cea348f8261151fdf806ccf1d85e90d670fb9145ac3522bc97"
RUN_OPEN = (
    "ct_calibration_proven", "full_461_regression_pass",
    "qr423_original_graph_recovered", "physical_lcd_gt911_sht45_accepted",
    "owner_approval_exact461_ota", "release_go",
)
BLOCKERS = (
    "ORIGINAL_QR423_GRAPH", "FULL_461_REGRESSION",
    "LCD_OPTICAL_ACCEPTANCE", "LCD_PHYSICAL_FRAME_TRACE",
    "GT911_TOUCH_ACCEPTANCE", "SHT45_HARDWARE_ACCEPTANCE",
    "SHELLY_CT_CALIBRATION", "EXACT_IMAGE_OWNER_APPROVAL",
    "PROXMOX_MOUNTED_LOCK_MAINTENANCE",
)


def validate(frozen, run, state):
    """Disallow mixed-version or embellished acceptance evidence."""
    if frozen["candidate"] != VERSION or run["candidate"] != VERSION:
        raise ValueError("Wrong candidate")
    if (run["frozen_manifest_sha256"] != MANIFEST_SHA
            or frozen["parent459_manifest_sha256"] != PARENT_SHA):
        raise ValueError("Wrong parent or build manifest")
    if frozen["images"]["firmware.ota.bin"]["sha256"] != OTA_SHA:
        raise ValueError("Wrong OTA image")
    if (run["targeted_pass"] != 8 or run["targeted_total"] != 8
            or len(run["test_logs_sha256"]) != 8):
        raise ValueError("Incomplete targeted test evidence")
    if any(run[key] is not False for key in RUN_OPEN):
        raise ValueError("Premature release qualification")
    if frozen["release_go"] is not False:
        raise ValueError("Frozen development image claims release")
    for data in (frozen, run):
        for key in ("ota_attempts", "device_writes"):
            if type(data[key]) is not int or data[key] != 0:
                raise ValueError("Unexpected device operation")
    if (run["installed_version"] != "0.115.441-dev"
            or state["physical_device_version_actual"] != run["installed_version"]
            or frozen["physical_panel_version_last_read"] != run["installed_version"]):
        raise ValueError("Panel epoch mismatch")
    if run["sht45_status"] != "NOT DETECTED" or run["shelly_readonly_samples"] != 3:
        raise ValueError("Unrecognized physical evidence")


def verify_files(root, frozen, run):
    """Check exact archived binaries, new inputs and QA receipts."""
    if digest_file(root, PARENT) != PARENT_SHA:
        raise ValueError("Parent manifest changed")
    images = frozen["images"]
    names = {"firmware.ota.bin", "firmware.elf", "firmware.factory.bin",
             "compile_commands.json"}
    if set(images) != names:
        raise ValueError("Missing or substituted build artifact")
    entries = {str(FROZEN / name): data["sha256"]
               for name, data in images.items()}
    entries[str(FROZEN / "graph-metadata.tar.gz")] = (
        frozen["graph_metadata_archive_sha256"])
    entries.update(frozen["new_source_pins"])
    entries.update(run["test_logs_sha256"])
    entries.update(run["evidence_sha256"])
    for name, checksum in entries.items():
        if digest_file(root, Path(name)) != checksum:
            raise ValueError("Evidence changed: " + name)


def collect_461(root=ROOT):
    """Produce exact .461 offline readiness; no hardware actions."""
    frozen, frozen_sha = read_json(root, FROZEN / "build-evidence.json")
    run, run_sha = read_json(root, RUN)
    state, _ = read_json(root, Path(".work-state/firmware-progress.json"))
    if frozen_sha != MANIFEST_SHA or run_sha != RUN_SHA:
        raise ValueError("Unrecognized exact .461 evidence")
    validate(frozen, run, state)
    verify_files(root, frozen, run)
    expanded = collect_expanded(root)
    return {
        "stage": "R433-17",
        "timestamp": datetime.now().astimezone().isoformat(),
        "candidate": VERSION,
        "status": "TARGETED_SOFTWARE_PASS_RELEASE_NO_GO",
        "software": {
            "compilation": "PASS",
            "targeted": {"passed": 8, "total": 8},
            "expanded": expanded,
            "complete_461_regression": "NOT_RUN",
            "generated_main_reproducibility": "PASS",
            "independent_binary_reproducibility": "NOT_TESTED",
            "candidate_ota_sha256": OTA_SHA,
        },
        "panel_version_readonly": run["installed_version"],
        "evidence_report_timestamp": run["timestamp"],
        "sht45_status": run["sht45_status"],
        "shelly_readonly_samples": run["shelly_readonly_samples"],
        "blockers": list(BLOCKERS),
        "ota_attempts": 0, "release_go": False, "device_modified": False,
    }
