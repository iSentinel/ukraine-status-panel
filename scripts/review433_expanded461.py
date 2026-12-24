"""Validate expanded .461 QA and separately archived build graph."""

from pathlib import Path

from review433_readiness459 import digest_file, read_json


BASE = Path("artifacts/review433-weather-quality461-20261120")
RUN = BASE / "expanded-regression-2100"
GRAPH = BASE / "application-graph-461"
PINS = {
    RUN / "intent.json":
        "fb0e13e0ebd5b007c5d49e9f545673c070a88e757afb7287c01b44fc1d459cf9",
    RUN / "results.jsonl":
        "112986908eec3608cd1297ec278e09aab49529c18fc0eedadb53c3f476b26e7f",
    RUN / "report.json":
        "99fbadc6d2dae66caf2926cc766b5b47a2f4ea6a8719e3703afd3bdba94a2e90",
    GRAPH / "receipt.json":
        "aec04e9e48d20d023945aa9072a8f2624230b5bb421e377b9b7e2f50096c5c01",
    GRAPH / "build-graph.tar.gz":
        "784fab6ef903c80e333e584a491ec74f39074a89bb0585ad4e27ab6d85f455c7",
    GRAPH / "independent-index-read.json":
        "19c3effea22179d16b9023cfc87932fb10783b8f783949fa0a18ea21a667c550",
    BASE / "panel-readonly-2054.json":
        "58f851f1a7f8cb623a85afcb5e627bc93593c840af44792d5ca5edd7f1ee3636",
    BASE / "sht45-readonly-2054.json":
        "c9107d67e7ca4c1cf9eeff687cd74bbee2e436b4774ddb4e61fcf9f55c30b4a7",
    RUN / "shelly3em-readonly.jsonl":
        "74eee209ceefdd018b741679287a19c270b1a6a0b516e30d393fbef26a3e26b3",
}
MANIFEST_SHA = "144b4d82d28ae516ca6e521e5da7aeaa5a75a25f32be399a3c4591128684e05d"
TOTALS = {
    "exact461": {"pass": 10, "fail": 0, "timeout": 0, "total": 10},
    "shared_host": {"pass": 10, "fail": 0, "timeout": 0, "total": 10},
    "lineage": {"pass": 16, "fail": 1, "timeout": 0, "total": 17},
}


def validate_results(plan, report):
    """Reject incomplete or relabelled results and any invented release."""
    if plan["candidate"] != "0.115.461-dev" or report["candidate"] != plan["candidate"]:
        raise ValueError("Mixed candidate")
    if plan["live"] is not False or any(report[k] is not False for k in (
            "release_go", "physical_acceptance", "full_legacy_regression_pass")):
        raise ValueError("Unproven live or release qualification")
    for field in ("ota_attempts", "device_writes"):
        if type(report[field]) is not int or report[field] != 0:
            raise ValueError("Unexpected device action")
    rows = report["results"]
    observed = [[r["group"], r["name"], r["args"]] for r in rows]
    if len(rows) != 37 or observed != plan["plan"]:
        raise ValueError("Missing or different test plan")
    if len({r["name"] for r in rows}) != 37:
        raise ValueError("Duplicate test result")
    failed = [r["name"] for r in rows if r["status"] != "PASS"]
    if failed != ["firmware-423-ninja-header-index-native"]:
        raise ValueError("Unexpected regression result")
    for row in rows:
        expected = "PASS" if row["exit_code"] == 0 else "FAIL"
        if row["status"] != expected:
            raise ValueError("Exit status inconsistent")
    counts = {}
    for label in TOTALS:
        group = [r for r in rows if r["group"] == label]
        counts[label] = {key.lower(): sum(r["status"] == key for r in group)
                         for key in ("PASS", "FAIL", "TIMEOUT")}
        counts[label]["total"] = len(group)
    if counts != TOTALS or report["totals"] != counts:
        raise ValueError("Regressed or exaggerated totals")
    return counts


def validate_graph(graph, replay):
    """Require the same exact candidate, archive and independently read graph."""
    if graph["version"] != "0.115.461-dev" or replay["version"] != graph["version"]:
        raise ValueError("Wrong archived candidate")
    if graph["frozen_manifest_sha256"] != MANIFEST_SHA:
        raise ValueError("Wrong graph parent")
    if graph["archive"]["sha256"] != PINS[GRAPH / "build-graph.tar.gz"]:
        raise ValueError("Wrong archive SHA")
    if replay["archive_sha256"] != graph["archive"]["sha256"]:
        raise ValueError("Wrong replay archive")
    if replay["graph_receipt_sha256"] != PINS[GRAPH / "receipt.json"]:
        raise ValueError("Wrong replay receipt")
    if (graph["compiler_objects"], graph["dependency_edges"],
            graph["unique_dependency_paths"]) != (1629, 326458, 4322):
        raise ValueError("Unexpected graph inventory")
    if (replay["objects"], replay["edges"],
            replay["unique_dependency_paths"]) != (1629, 326458, 4322):
        raise ValueError("Graph replay differs")
    if replay["status"] != "ARCHIVED_NINJA_INDEX_INDEPENDENT_READ_PASS":
        raise ValueError("Graph replay missing")
    if replay["ninja_entry_status"] != "STALE" or replay["object_files_restored"] is not False:
        raise ValueError("Confused metadata replay with object recovery")
    if any(replay[k] is not False for k in (
            "original_qr423_graph_recovered", "independent_firmware_rebuild",
            "release_go")) or graph["release_go"] is not False:
        raise ValueError("Incorrect archive qualification")


def collect_expanded(root):
    """Read pinned evidence only; keep initial and expanded QA distinct."""
    for path, expected in PINS.items():
        if digest_file(root, path) != expected:
            raise ValueError("Expanded evidence changed: " + str(path))
    plan, _ = read_json(root, RUN / "intent.json")
    report, _ = read_json(root, RUN / "report.json")
    counts = validate_results(plan, report)
    for row in report["results"]:
        log = RUN / (row["name"] + ".private.log")
        if digest_file(root, log) != row["log_sha256"]:
            raise ValueError("Test log changed: " + row["name"])
    graph, _ = read_json(root, GRAPH / "receipt.json")
    replay, _ = read_json(root, GRAPH / "independent-index-read.json")
    validate_graph(graph, replay)
    return {"passed": 36, "total": 37, "groups": counts,
            "failed": "firmware-423-ninja-header-index-native",
            "full_legacy_suite": "NOT_RUN",
            "graph_archive": "PASS",
            "independent_index_read": "PASS",
            "compiler_objects": 1629, "dependency_edges": 326458,
            "unique_dependency_paths": 4322}
