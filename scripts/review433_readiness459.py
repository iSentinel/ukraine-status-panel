"""Read-only release readiness for the frozen Ukraine Status Panel .459."""

from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = Path("artifacts/r43310-deterministic-web459-20261120")
FROZEN = BASE / "frozen-459"
JOINT = Path("artifacts/review433-single-pass459-qr423-ct106-20261120")
SOURCE = Path(
    "firmware/ukraine-status-panel-web-repro-preview-0.115.459-dev.yaml"
)
VERSION = "0.115.459-dev"
SOURCE_SHA = (
    "19d92dd2c44e9f8c403665ba98e4e1ec29d5ce42d29ba6e46c2290653e9a7d7c"
)
MANIFEST_SHA = (
    "38e66b1a39d320cea348f8261151fdf806ccf1d85e90d670fb9145ac3522bc97"
)
OTA_SHA = (
    "7f3d5999d484d773ea761118546bb1e8a4c875a2351c1b80bc734774ccd6a33c"
)
ARCHIVE = BASE / "application-graph-459/build-graph.tar.gz"
FILES = {
    "frozen": FROZEN / "build-evidence.json",
    "run": JOINT / "receipt-final.json",
    "input": JOINT / "intent.json",
    "physical": BASE / "r43308-post459-physical441-readonly-final.json",
    "graph": BASE / "application-graph-459/receipt.json",
}
STATE_KEYS = {
    "frozen": (
        "r43310_full459_frozen_20261120", "manifest", "manifest_sha256",
    ),
    "run": (
        "r43317_single_pass459_qr423_ct106_20261120", "receipt", "sha256",
    ),
    "physical": (
        "r43308_post459_physical441_20261120", "receipt", "receipt_sha256",
    ),
    "graph": (
        "r43310_application_graph459_20261120", "receipt", "receipt_sha256",
    ),
}


def unique_fields(pairs):
    """Reject an ambiguous JSON object before interpreting any status."""
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError(f"Duplicate evidence field: {key}")
        values[key] = value
    return values


def invalid_number(value):
    """Reject the optional JSON extensions for non-finite numbers."""
    raise ValueError(f"Invalid evidence number: {value}")


def parse_document(raw):
    """Load a bounded, unambiguous JSON object."""
    data = json.loads(raw, object_pairs_hook=unique_fields,
                      parse_constant=invalid_number)
    if type(data) is not dict:
        raise ValueError("Expected an evidence object")
    return data


def regular(root, relative):
    """Resolve a project-relative file without following symbolic links."""
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("Unsafe evidence path")
    path = root
    for item in relative.parts:
        path = path / item
        if path.is_symlink():
            raise ValueError(f"Linked evidence: {relative}")
    if not path.is_file():
        raise ValueError(f"Missing evidence: {relative}")
    return path


def read_json(root, relative):
    """Return the parsed JSON and the SHA-256 of the exact bytes read."""
    path = regular(root, relative)
    with path.open("rb") as stream:
        raw = stream.read(2**20 + 1)
    if len(raw) > 2**20:
        raise ValueError(f"Oversized evidence: {relative}")
    return parse_document(raw), sha256(raw).hexdigest()


def digest_file(root, relative):
    """Hash a required regular file in constant memory."""
    path = regular(root, relative)
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def load_records(root, state):
    """Require every live checkpoint pointer to match the stored receipt."""
    records = {}
    digests = {}
    for kind, path in FILES.items():
        records[kind], digests[kind] = read_json(root, path)
        if kind in STATE_KEYS:
            name, path_field, hash_field = STATE_KEYS[kind]
            entry = state[name]
            same_file = entry[path_field] == str(path)
            same_hash = entry[hash_field] == digests[kind]
            if not same_file or not same_hash:
                raise ValueError(f"Checkpoint evidence mismatch: {kind}")
    if digests["frozen"] != MANIFEST_SHA:
        raise ValueError("Evidence describes another frozen image")
    return records, digests


def verify_images(root, frozen, intent):
    """Match every frozen output and source with the one-pass inputs."""
    expected_names = {
        "firmware.ota.bin", "firmware.factory.bin",
        "firmware.elf", "compile_commands.json",
    }
    images = frozen["images"]
    if set(images) != expected_names:
        raise ValueError("Frozen file set is incomplete or changed")
    if frozen["candidate"] != VERSION:
        raise ValueError("Wrong frozen candidate")
    if images["firmware.ota.bin"]["sha256"] != OTA_SHA:
        raise ValueError("Wrong frozen OTA SHA-256")
    entries = {str(FROZEN / name): item["sha256"]
               for name, item in images.items()}
    entries[str(SOURCE)] = SOURCE_SHA
    for name, digest in entries.items():
        if intent["before"].get(name) != digest:
            raise ValueError(f"One-pass input mismatch: {name}")
        if digest_file(root, Path(name)) != digest:
            raise ValueError(f"Frozen file or source changed: {name}")
    for name, item in images.items():
        if regular(root, FROZEN / name).stat().st_size != item["bytes"]:
            raise ValueError(f"Frozen file size changed: {name}")


def verify_run(run, tested_cases):
    """Recompute counts and require the lone historical failure explicitly."""
    tests = run["tests"]
    if type(tests) is not dict or set(tests) != set(tested_cases):
        raise ValueError("One-pass test inventory is different")
    accepted = {"PASS", "PASS_AFTER_TEST_CORRECTION"}
    if set(tests.values()) - (accepted | {"FAIL"}):
        raise ValueError("Unknown one-pass test outcome")
    totals = {
        "passed": sum(status in accepted for status in tests.values()),
        "total": len(tests),
    }
    if run["results_after_test_corrections"] != totals:
        raise ValueError("One-pass totals do not match individual outcomes")
    failed = {name for name, status in tests.items() if status == "FAIL"}
    if failed != {"firmware-423-ninja-header-index-native"}:
        raise ValueError("Unexpected failure disposition")
    if run["qr423_original_found"] is not False:
        raise ValueError("Historical QR423 requires a separate review")
    if run["frozen_candidate_unchanged"] is not True:
        raise ValueError("One-pass input stability was not proven")
    return totals


def verify_graph(root, graph, frozen, intent):
    """Require the archived application graph bound to the same candidate."""
    if (graph["version"] != VERSION
            or graph["frozen_manifest_sha256"] != MANIFEST_SHA):
        raise ValueError("Build graph points to different firmware")
    if graph["compiler_objects"] != 1629:
        raise ValueError("Incomplete archived object graph")
    archived = graph["members"]
    database = frozen["images"]["compile_commands.json"]
    if archived["build/compile_commands.json"] != database:
        raise ValueError("Archived compiler database differs from frozen")
    compiled = {
        digest for name, digest in intent["before"].items()
        if name.endswith("/src/main.cpp")
    }
    source = frozen["generated_main_sha256"]
    if compiled != {source} or archived["src/main.cpp"]["sha256"] != source:
        raise ValueError("Archive generated source does not match the build")
    if digest_file(root, ARCHIVE) != graph["archive"]["sha256"]:
        raise ValueError("Archived compiler graph changed")


def verify_boundary(state, records):
    """Keep the installed panel distinct from software checked offline."""
    physical = records["physical"]
    for name in ("frozen", "run", "physical", "graph"):
        if records[name].get("release_go") is not False:
            raise ValueError(f"Unexpected release decision in {name}")
    for name in ("frozen", "run", "physical"):
        tries = records[name].get("ota_attempts")
        if type(tries) is not int or tries != 0:
            raise ValueError(f"Unexpected OTA count in {name}")
    version = physical["installed_panel_version"]
    if physical["candidate_firmware"] != VERSION:
        raise ValueError("Physical observation points to another candidate")
    recorded = state["physical_device_version_actual"]
    if version != recorded or version == VERSION:
        raise ValueError("Panel version changed; obtain fresh evidence")
    return version


def blockers(frozen, run, physical):
    """Describe unresolved release requirements from the exact receipts."""
    checks = (
        (run["qr423_original_found"], "ORIGINAL_QR423_GRAPH"),
        (run["full_historical_regression_pass"], "FULL_HISTORICAL_REGRESSION"),
        (physical["optical_flicker_absence_proven"], "LCD_OPTICAL_ACCEPTANCE"),
        (physical["physical_frame_completion_proven"],
         "LCD_PHYSICAL_FRAME_TRACE"),
        (physical["real_touch_swipes_accepted"], "GT911_TOUCH_ACCEPTANCE"),
        (frozen["lcd_gt911_sht45_ct_accepted"], "SHT45_HARDWARE_ACCEPTANCE"),
        (run["ct_calibration_proven"], "SHELLY_CT_CALIBRATION"),
        (frozen["owner_approval_exact459_ota"], "EXACT_IMAGE_OWNER_APPROVAL"),
    )
    return [name for passed, name in checks if passed is not True]


def collect_459(root=ROOT):
    """Validate the release snapshot on disk and report current open gates."""
    state, _ = read_json(root, Path(".work-state/firmware-progress.json"))
    records, pins = load_records(root, state)
    frozen, run = records["frozen"], records["run"]
    verify_images(root, frozen, records["input"])
    verify_graph(root, records["graph"], frozen, records["input"])
    totals = verify_run(run, records["input"]["tests"])
    installed = verify_boundary(state, records)
    return {
        "stage": "R433-17",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "candidate": VERSION, "status": "SOFTWARE_PARTIAL_PASS_RELEASE_NO_GO",
        "software": {
            "compilation": "PASS_FROZEN",
            "one_pass": totals,
            "source_sha256": SOURCE_SHA,
            "candidate_ota_sha256": OTA_SHA,
            "application_graph_objects": records["graph"]["compiler_objects"],
            "full_historical_regression": False,
        },
        "panel_version_readonly": installed,
        "physical_evidence_from_saved_readback": True,
        "physical_observed_at": records["physical"]["timestamp"],
        "blockers": blockers(frozen, run, records["physical"]),
        "maintenance": {
            "proxmox_mounted_flag_probably_stale": run[
                "proxmox_mount_flag_probably_stale"
            ],
            "proxmox_unlock_performed": run["proxmox_unlock_performed"],
        },
        "input_sha256": pins,
        "ota_attempts": 0, "release_go": False, "device_modified": False,
    }
