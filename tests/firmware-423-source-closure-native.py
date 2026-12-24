#!/usr/bin/env python3
"""Fail-closed native QA for the unsealed QR423 source input inventory."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/firmware-423-source-closure.py"
REPORT = (ROOT / "artifacts/0.115.423-dev-qr-preview-20261113-0312/"
          "qr423-current-source-input-inventory-unsealed.json")


def load_module():
    """Import saved-tree checks without rebuilding the firmware."""
    spec = importlib.util.spec_from_file_location("usp423inputclosure", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(call):
    """Raise when a forged inventory evades strict current-source checks."""
    try:
        call()
    except (ValueError, KeyError, TypeError, OSError):
        return 1
    raise AssertionError("Tampered input inventory was accepted")


def top_level_cases(module, original):
    """Refuse forged release, build, and missing-source claims."""
    mutations = (
        ("status", "SOURCE_FROZEN"),
        ("target", "0.115.422-dev"),
        ("source_file_count", 522),
        ("direct_headers_count", 89),
        ("local_asset_count", 118),
        ("external_component_count", 25),
        ("untracked_source_files", 0),
        ("tracked_modified_source_files", 0),
        ("files_newer_than_build", 1),
        ("formal_release_approved", True),
        ("original_build_source_snapshot_sealed", True),
        ("independent_rebuild_executed", True),
        ("private_secrets_values_or_hashes_included", True),
        ("external_fonts_cached_binary_verified", True),
        ("transitive_cpp_includes_exhaustively_resolved", True),
        ("current_tree_matches_original_compile_inputs_proven", True),
        ("firmware_secrets_required", False),
        ("external_font_references", []),
        ("external_component_names", []),
    )
    count = 0
    for key, value in mutations:
        mutated = deepcopy(original)
        mutated[key] = value
        count += reject(lambda: module.validate_report(mutated))
    return count


def source_row_cases(module, original):
    """Reject missing, substituted, and wrong-hash source files."""
    mutations = (
        ("sha256", "f" * 64),
        ("bytes", -1),
        ("path", "firmware/secrets.yaml"),
        ("git_tracked", not original["source_files"][0]["git_tracked"]),
        ("git_modified", not original["source_files"][0]["git_modified"]),
        ("mtime_after_saved_build",
         not original["source_files"][0]["mtime_after_saved_build"]),
    )
    count = 0
    for key, value in mutations:
        mutated = deepcopy(original)
        mutated["source_files"][0][key] = value
        count += reject(lambda: module.validate_report(mutated))
    shorter = deepcopy(original)
    shorter["source_files"].pop()
    count += reject(lambda: module.validate_report(shorter))
    duplicated = deepcopy(original)
    duplicated["source_files"][1] = deepcopy(duplicated["source_files"][0])
    return count + reject(lambda: module.validate_report(duplicated))


def settings_power_hashes(patched, expected_new, before):
    """Link reviewed Settings and Power inputs to the historical closure."""
    from hashlib import sha256

    folder = ROOT / "artifacts/review433-power-timeline-20261118"
    change = json.loads((folder / "source-apply.json").read_text())
    feedback = json.loads((folder / "settings-feedback-header.json").read_text())
    expected_new["include/usp_settings_change_feedback.h"] = feedback["sha256"]
    expected_new["include/usp_power_timeline.h"] = change["applied"]["include/usp_power_timeline.h"]
    for name in ("components/usp_outage/outage_client.cpp",
                 "components/usp_outage/outage_client.h",
                 "components/variants/qr433/usp_outage_segments.h"):
        if name not in before:
            continue
        snapshot = folder / (Path(name).name + ".before")
        assert sha256(snapshot.read_bytes()).hexdigest() == patched.get(
            name, before[name]["sha256"])
        patched[name] = change["applied"][name]


def weather_room_hashes(patched, expected_new, before):
    """Link the reviewed sensor files to their exact pre-change versions."""
    from hashlib import sha256

    folder = ROOT / "artifacts/review433-weather-room-preview-20261118/r2"
    change = json.loads((folder / "source-apply.json").read_text())
    header = "include/usp_room_sensor_health.h"
    expected_new[header] = change["applied"][header]
    for name in ("optional_sht4x.cpp", "optional_sht4x.h"):
        path = f"components/usp_optional_sht4x/{name}"
        if path in before:
            backup = folder / "before" / path
            digest = sha256(backup.read_bytes()).hexdigest()
            assert digest == patched.get(path, before[path]["sha256"])
            patched[path] = change["applied"][path]


# Reviewed post-448 additions. Digests are from the saved 451/452/456/
# 457/458/460/461/463 source gates, not derived from the current tree.
LATER_HEADERS = {
    "include/usp_fullscreen_region_watch_452.h":
        "41452a51446890d476126736a26b01830e1f449d1bda9227479d2d013a458099",
    "include/usp_outage_next460.h":
        "686db9658f4369b480813ce7bb0a257336f7378f0d4f6f336b564c3cdb77b4a6",
    "include/usp_power_atomic_text456.h":
        "1d1534a8e2223a020a13eed70a4000f86ccfed5d83c0c5c542ebb6c51c304fa1",
    "include/usp_power_atomic_text457.h":
        "787c9759538a48b9337b3ed3c385936f0ca57113c1acc1920cc10f905c49bb07",
    "include/usp_pro3em_phase_quality_451.h":
        "315ea54b5fe22b1b4b10cac5a19ff5fe32bd4d3c8f6eff1210932aaa0b08acb4",
    "include/usp_timeline_marker463.h":
        "cbc0439a58a3eef4568f6b8cd96e24fef118843ff7ce488e9e36c9d32826f4fd",
    "include/usp_ui_power_quality_palette457.h":
        "a45278bdbfe194241fb3eecf4b1ea54a01b6a9dd9732d2f3186e9a8f84ac8aa5",
    "include/usp_ui_room_quality_palette458.h":
        "9061ffbb516c9926f59c2474d134934fff909c7cea761611d1482ad85b83b924",
    "include/usp_weather_quality461.h":
        "0245d405cefc051b7923759b7757fac3c5de0a5bd5897d713044aa68fe7eaf75",
}


def verify_added_sources(before, after, expected):
    """Require the exact reviewed additions and their independently pinned SHA."""
    if set(after) - set(before) != set(expected):
        raise ValueError("Unexpected or missing post-QR423 source additions")
    if set(before) - set(after):
        raise ValueError("Original QR423 source missing")
    for name, checksum in expected.items():
        if after[name]["sha256"] != checksum:
            raise ValueError("Post-QR423 source changed: " + name)


def added_source_mutations(before, after, expected):
    """Reject incorrect hashes, unexpected files and missing additions."""
    count = 0
    for name in LATER_HEADERS:
        changed_row = dict(after[name], sha256="0" * 64)
        changed = dict(after, **{name: changed_row})
        count += reject(lambda: verify_added_sources(before, changed, expected))
    unknown = dict(after, **{"include/unreviewed.h": {"sha256": "0" * 64}})
    count += reject(lambda: verify_added_sources(before, unknown, expected))
    missing = dict(after)
    missing.pop(next(iter(LATER_HEADERS)))
    return count + reject(lambda: verify_added_sources(before, missing, expected))


def current_source_closure_case(module, original):
    """Check historical hashes, then require the expanded tree to fail closed."""
    from hashlib import sha256

    extra = {
        "include/usp_map_cache_renderer_qr428.h",
        "include/usp_fullscreen_map_cache_qr428.h",
        "components/usp_neptun/neptun_alert_schema.h",
        "components/usp_neptun/neptun_freshness_policy.h",
        "components/usp_alarm/alarm_nvs_store.h",
        "include/usp_fullscreen_region_watch.h",
        "include/usp_stable_threat_markers.h",
        "include/usp_ui_design_tokens.h",
        "include/usp_settings_sound_titles.h",
        "include/usp_settings_change_feedback.h",
        "include/usp_power_timeline.h",
        "include/usp_room_sensor_health.h",
        "include/usp_pro3em_health_448.h",
    }
    current = module.create_report()
    before = {row["path"]: row for row in original["source_files"]}
    after = {row["path"]: row for row in current["source_files"]}
    assert original["source_file_count"] == 523
    extra |= set(LATER_HEADERS)
    assert set(after) - set(before) == extra
    assert set(before) - set(after) == set()
    fixes = ROOT / "artifacts/review-fixes-20261116"
    changed = {
        "components/usp_shelly_em/shelly_em_client.cpp",
        "components/usp_shelly_em/shelly_em_client.h",
    }
    expected = json.loads((fixes / "regression-inputs.json").read_text())
    neptun = ROOT / "artifacts/review433-neptun-schema-20261117"
    freshness = ROOT / "artifacts/review433-neptun-freshness-20261117"
    patches = (
        json.loads((neptun / "r433-02-source-apply.json").read_text()),
        json.loads((freshness / "r433-03-source-apply.json").read_text()),
    )
    expected_new = {}

    warning_receipt = json.loads((ROOT / "artifacts/"
        "review433-pro3em-warning448-20261119/frozen-448/"
        "build-evidence.json").read_text())
    assert warning_receipt["status"] == (
        "FULL_XTENSA_BUILD_AND_SOURCE_BOUND_PASS_HARDWARE_NO_GO")
    assert warning_receipt["release_go"] is False
    expected_new["include/usp_pro3em_health_448.h"] = (
        warning_receipt["health_header_sha256"])
    patched = {}
    for patch in patches:
        for basename, digest in patch["prechange"].items():
            name = f"components/usp_neptun/{basename}"
            if name in before:
                assert before[name]["sha256"] == digest
        for name, digest in patch["applied"].items():
            candidate = (name if "/" in name else
                         f"components/usp_neptun/{name}")
            if candidate in before or candidate in extra:
                expected_new[candidate] = digest
                patched[candidate] = digest
    assert set(patched) == {
        "components/usp_neptun/neptun_alert_parser.cpp",
        "components/usp_neptun/neptun_alert_parser.h",
        "components/usp_neptun/neptun_client.cpp",
        "components/usp_neptun/neptun_client.h",
        "components/usp_neptun/neptun_alert_schema.h",
        "components/usp_neptun/neptun_freshness_policy.h",
    }
    alarm = json.loads((ROOT / "artifacts/review433-alarm-nvs-20261118/"
                        "r433-04-source-apply.json").read_text())
    old_alarm = "components/usp_alarm/alarm_manager.cpp"
    new_alarm = "components/usp_alarm/alarm_nvs_store.h"
    assert before[old_alarm]["sha256"] == alarm["src_before"][old_alarm]
    assert old_alarm not in patched and new_alarm not in patched
    for name in (old_alarm, new_alarm):
        assert name in alarm["src_after"]
        patched[name] = alarm["src_after"][name]
        expected_new[name] = alarm["src_after"][name]
    outage = json.loads((ROOT / "artifacts/review433-outage-frame-20261118/"
                         "r43305-source-apply.json").read_text())
    outage_names = ("components/usp_outage/outage_client.cpp",
                    "components/usp_outage/outage_client.h")
    for name in outage_names:
        assert before[name]["sha256"] == outage["prechange"][name]
        assert name not in patched
        patched[name] = outage["applied"][name]
    ordered = json.loads((ROOT / "artifacts/review433-outage-order-20261118/"
                          "r43306-source-apply.json").read_text())
    for name in outage_names:
        assert ordered["prechange"][name] == outage["applied"][name]
        patched[name] = ordered["applied"][name]
    watch = json.loads((ROOT / "artifacts/review433-fullscreen-region-watch-20261118/"
                        "source-apply.json").read_text())
    watch_header = "include/usp_fullscreen_region_watch.h"
    assert watch_header in watch["applied"]
    expected_new[watch_header] = watch["applied"][watch_header]
    stable = json.loads((ROOT / "artifacts/review433-stable-markers-20261118/"
                         "source-apply.json").read_text())
    stable_header = "include/usp_stable_threat_markers.h"
    assert stable_header in stable["applied"]
    expected_new[stable_header] = stable["applied"][stable_header]
    design = json.loads((ROOT / "artifacts/review433-design-tokens-20261118/"
                         "source-correction.json").read_text())
    token_header = "include/usp_ui_design_tokens.h"
    token_helper = "include/usp_threat_icons_ui.h"
    assert token_header in design["applied"]
    assert token_helper in design["applied"]
    expected_new[token_header] = design["applied"][token_header]
    patched[token_helper] = design["applied"][token_helper]
    sounds = json.loads((ROOT / "artifacts/review433-sound-titles-20261118/"
                         "source-apply.json").read_text())
    sounds_header = "include/usp_settings_sound_titles.h"
    expected_new[sounds_header] = sounds["files"][sounds_header]
    settings_power_hashes(patched, expected_new, before)
    weather_room_hashes(patched, expected_new, before)
    for name, row in before.items():
        if name in patched:
            assert after[name]["sha256"] == patched[name]
        elif name in changed:
            saved = fixes / "before" / name
            assert sha256(saved.read_bytes()).hexdigest() == row["sha256"]
            assert after[name]["sha256"] == expected[name]
        else:
            assert after[name]["sha256"] == row["sha256"]
    manifest = json.loads((ROOT / "artifacts/"
        "0.115.428-dev-fullscreen-cache-color-guard-source-only-20261114/"
        "qr428-source-only-manifest.json").read_text())
    expected_additions = {name: expected_new[name]
                          for name in extra & set(expected_new)}
    expected_additions.update(LATER_HEADERS)
    for name, key in (
        ("include/usp_map_cache_renderer_qr428.h", "renderer"),
        ("include/usp_fullscreen_map_cache_qr428.h", "cache"),
    ):
        expected_additions[name] = manifest["files_sha256"][key]
    assert set(expected_additions) == extra
    verify_added_sources(before, after, expected_additions)
    count = added_source_mutations(before, after, expected_additions)
    return count + reject(lambda: module.validate_report(original))


def main():
    """Validate real inventory and reject modifications without device use."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_module()
    original = json.loads(REPORT.read_text())
    # The current include tree has two QR428 files absent from QR423.
    # Require the old inventory to FAIL CLOSED rather than call it sealed.
    cases = current_source_closure_case(module, original)
    cases += top_level_cases(module, original)
    cases += source_row_cases(module, original)
    logger.info("QR423_SOURCE_CLOSURE_NATIVE=PASS cases={} "
                "snapshot_sealed=False builds=0 ota=0", cases)


if __name__ == "__main__":
    main()
