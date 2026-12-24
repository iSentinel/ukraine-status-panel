#!/usr/bin/env python3
"""Safe, explicit, read-only Pro 3EM-3CT63 first-contact preflight."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import ipaddress
import json
import math
from pathlib import Path
import urllib.error
import urllib.request

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / ".work-state/shelly-pro3em-3ct63-candidate.json"
EXPECTED = "SPEM-003CEBEU63"
METHODS = (
    "Shelly.GetDeviceInfo", "EM.GetConfig?id=0", "EM.GetStatus?id=0",
)
MAX_REPLY = 16384


class RedirectDenied(urllib.request.HTTPRedirectHandler):
    """Forbid following redirects to a different HTTP service."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """Never send a second request to a redirect destination."""
        raise ValueError("REDIRECT_DENIED")


def unique_object(pairs):
    """Reject duplicate keys in all nested RPC replies."""
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("DUPLICATE_RPC_KEY")
        data[key] = value
    return data


def reject_constant(value):
    """Reject nonstandard JSON NaN, Infinity and -Infinity."""
    raise ValueError("NONSTANDARD_RPC_NUMBER")


def strict_rpc_json(raw):
    """Decode one bounded JSON object without duplicate/invalid keys."""
    if len(raw) > MAX_REPLY or not raw:
        raise ValueError("RPC_REPLY_SIZE_INVALID")
    try:
        result = json.loads(raw, object_pairs_hook=unique_object,
                            parse_constant=reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("RPC_JSON_INVALID") from exc
    if type(result) is not dict:
        raise ValueError("RPC_JSON_NOT_OBJECT")
    return result


def read_registry(path):
    """Require one exact owner-supplied LAN address, not hostnames."""
    data = strict_rpc_json(path.read_bytes())
    if (data.get("schema") != "usp-shelly-candidate-v1"
            or data.get("expected_model") != EXPECTED
            or data.get("production_selected") is not False):
        raise ValueError("UNSAFE_DEVICE_REGISTRY")
    address = ipaddress.ip_address(data.get("owner_reported_ip", ""))
    if address.version != 4 or not address.is_private:
        raise ValueError("NONPRIVATE_DEVICE_IP")
    if str(address) != "192.0.2.176":
        raise ValueError("IP_NOT_THE_OWNER_APPROVED_CANDIDATE")
    if data.get("source") != "owner_provided_2026-11-18":
        raise ValueError("IP_NOT_OWNER_REPORTED")
    if (data.get("em50_hardware_status") != "REMOVED_BY_OWNER"
            or data.get("legacy_live_fallback_allowed") is not False
            or data.get("legacy_em50_history_retained") is not True):
        raise ValueError("RETIRED_METER_FALLBACK_UNSAFE")
    return data, str(address)


def verify_identity(info):
    """Reject any unexpected model or device generation."""
    if (info.get("model") != EXPECTED or
            type(info.get("gen")) is not int or info["gen"] != 2):
        raise ValueError("DEVICE_MODEL_OR_GENERATION_MISMATCH")
    firmware = info.get("ver")
    if firmware is not None and type(firmware) is not str:
        raise ValueError("DEVICE_FIRMWARE_TYPE_INVALID")
    return firmware if firmware else "NOT_REPORTED"


def captured_status(status, gate):
    """Validate three phase voltages through existing strict QA gate."""
    capture = {
        "schema": "usp-shelly-readonly-capture-v1",
        "source": "saved_readonly_rpc",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "model": EXPECTED, "gen": 2, "profile": "triphase",
        "http_status": 200, "rpc_method": "EM.GetStatus",
        "rpc_status": status,
    }
    validated = gate.quality_report(capture, EXPECTED)
    return validated["phase_voltages"]


def validate_status(status, gate):
    """Keep per-phase frequency and warnings separate from errors."""
    volts = captured_status(status, gate)
    quality = {}
    for phase in "abc":
        frequency = status.get(f"{phase}_freq")
        if (type(frequency) not in (int, float)
                or not math.isfinite(frequency)
                or not 40.0 <= frequency <= 70.0):
            raise ValueError("PHASE_FREQUENCY_INVALID")
        flags = status.get(f"{phase}_flags", [])
        if (type(flags) is not list or
                any(type(item) is not str or not item for item in flags)):
            raise ValueError("PHASE_WARNING_FLAGS_INVALID")
        quality[phase] = {
            "voltage": volts[phase], "frequency": float(frequency),
            "warnings": list(flags),
        }
    return quality


def real_transport(ip, timeout):
    """Create fixed-path, no-proxy HTTP GET transport only."""
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), RedirectDenied(),
    )

    def fetch(method):
        if method not in METHODS:
            raise ValueError("FORBIDDEN_RPC_METHOD")
        url = f"http://{ip}/rpc/{method}"
        request = urllib.request.Request(url, method="GET")
        with opener.open(request, timeout=timeout) as response:
            if response.status != 200:
                raise ValueError("NON_200_RPC_STATUS")
            raw = response.read(MAX_REPLY + 1)
        return strict_rpc_json(raw)

    return fetch


def read_sequence(fetch, gate):
    """Verify identity first, then config and three phase samples."""
    info = fetch(METHODS[0])
    version = verify_identity(info)
    config = fetch(METHODS[1])
    if type(config.get("id")) is not int or config["id"] != 0:
        raise ValueError("EM_CONFIGURATION_ID_MISMATCH")
    samples = [validate_status(fetch(METHODS[2]), gate)
               for _ in range(3)]
    return {
        "device_model": EXPECTED, "device_firmware": version,
        "configuration_id": 0, "phase_samples": samples,
        "device_identity_readonly_checked": True,
        "hardware_acceptance": False,
    }


def load_quality_gate():
    """Reuse the strict, tested saved-RPC QA rules."""
    path = ROOT / "tests/shelly-pro3em-capture-gate.py"
    spec = importlib.util.spec_from_file_location("pro3em_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evaluate(registry, probe, power_confirmed, fetch=None):
    """Stay offline by default; refuse to probe while power is OFF."""
    item, ip = read_registry(registry)
    receipt = {
        "ip": ip, "expected_model": EXPECTED,
        "owner_reported_power": item["power_state_owner_report"],
        "contact_attempted": False, "hardware_accepted": False,
        "production_modified": False, "ota_attempts": 0,
    }
    if not probe:
        return dict(receipt, status="PREPARED_READONLY_NO_DEVICE_CONTACT")
    if (not power_confirmed or
            item.get("power_state_owner_report") != "ON" or
            item.get("live_probe_authorized") is not True):
        raise ValueError("POWER_OR_OWNER_APPROVAL_NOT_CONFIRMED")
    receipt["contact_attempted"] = True
    method = fetch or real_transport(ip, 2.0)
    receipt.update(read_sequence(method, load_quality_gate()))
    receipt["status"] = "RPC_SCHEMA_READBACK_PASS_HARDWARE_UNQUALIFIED"
    return receipt


def main():
    """Require explicit opt-in for live GET, never write device state."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--power-confirmed", action="store_true")
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new in an existing directory")
    try:
        report = evaluate(args.registry, args.probe, args.power_confirmed)
    except (ValueError, OSError, urllib.error.URLError) as exc:
        report = {
            "status": "NO_GO_READONLY_CONTACT", "reason": type(exc).__name__,
            "hardware_accepted": False, "production_modified": False,
            "ota_attempts": 0,
        }
        exit_code = 2
    else:
        exit_code = 0
    with args.output.open("x") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    logger.info("SHELLY_3CT63_FIRST_CONTACT={} live={}",
                report["status"], args.probe)
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
