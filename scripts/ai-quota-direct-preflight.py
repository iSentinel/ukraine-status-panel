#!/usr/bin/env python3
"""Offline Direct quota feasibility gate; no credentials or network access."""

import argparse
import json
import os
from pathlib import Path

from loguru import logger

TLS_FLAGS = (
    "CONFIG_ESP_HTTP_CLIENT_ENABLE_HTTPS",
    "CONFIG_ESP_TLS_USING_MBEDTLS",
    "CONFIG_MBEDTLS_EXTERNAL_MEM_ALLOC",
    "CONFIG_MBEDTLS_CERTIFICATE_BUNDLE",
)
SECURITY_FLAGS = (
    "CONFIG_SECURE_BOOT",
    "CONFIG_SECURE_FLASH_ENC_ENABLED",
    "CONFIG_NVS_ENCRYPTION",
)
METRICS = (
    "Internal Heap Free", "Internal Heap Largest Block",
    "Internal DMA Largest Block", "Free PSRAM",
)


def flags(path):
    """Extract only selected boolean build flags, not private settings."""
    keys = set(TLS_FLAGS + SECURITY_FLAGS)
    data = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" not in line or not line.startswith("CONFIG_"):
            continue
        name, value = line.split("=", 1)
        if name in keys:
            data[name] = value == "y"
    return {name: data.get(name, False) for name in sorted(keys)}


def observations(path, expected_version):
    """Summarize finite, nonnegative numeric Native API evidence."""
    import math
    raw = path.read_bytes()
    if len(raw) > 32768:
        raise ValueError("observation file too large")
    rows = [json.loads(line) for line in raw.splitlines()]
    if not 3 <= len(rows) <= 24:
        raise ValueError("observation count")
    samples = {name: [] for name in METRICS}
    for row in rows:
        if row.get("version") != expected_version or row.get("services_invoked") != 0:
            raise ValueError("unsafe or wrong-version evidence")
        for name in METRICS:
            value = row["values"][name]
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError("bad heap metric")
            samples[name].append(value)
    return {"samples": len(rows), "memory_bytes": {
        name: {"minimum": min(items), "maximum": max(items)}
        for name, items in samples.items()}, "tls_delta_measured": False}


def evaluate(build, snapshot, version):
    """Keep provider auth, credential security and TLS test gates distinct."""
    secured = all(build[k] for k in SECURITY_FLAGS)
    return {
        "candidate": version,
        "status": "NO_GO",
        "direct_subscription_quota_supported": False,
        "documented_provider_interfaces": {
            "codex": "local_app_server_account_rateLimits_read",
            "claude_code": "local_claude_status_line",
        },
        "direct_http_status": "undocumented_provider_internal_endpoints",
        "credential_storage_configured": secured,
        "credential_storage_ready": False,
        "device_efuse_security_readback": "not_performed",
        "tls_build_support": all(build[k] for k in TLS_FLAGS),
        "tls_extra_handshake_on_target": "not_tested",
        "build_flags": build,
        "baseline": snapshot,
        "production_release_approved": False,
        "new_ota_attempts": 0,
        "provider_calls": 0,
        "requirements": [
            "public_supported_subscription_quota_API_or_provider_approved_device_flow",
            "hardware_key_protection_NVS_encryption_secure_boot_and_flash_encryption",
            "measured_TLS_heap_peak_and_post_handshake_recovery",
            "matched_LCD_optical_and_UARTraces_no_regression",
        ],
    }


def arguments():
    """Require explicit sources and a new private result path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdkconfig", required=True, type=Path)
    parser.add_argument("--memory", required=True, type=Path)
    parser.add_argument("--version", default="0.115.470-dev")
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main():
    """Compute a fail-closed static report without accessing the device."""
    args = arguments()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("output already exists")
        build = flags(args.sdkconfig)
        snapshot = observations(args.memory, args.version)
        report = evaluate(build, snapshot, args.version)
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
    except (ValueError, OSError, TypeError, KeyError):
        logger.error("DIRECT_PREFLIGHT=FAIL no provider/device network access")
        return 1
    logger.info("DIRECT_PREFLIGHT=NO_GO official_rest=0 secure_storage={} TLS_build={}",
                report["credential_storage_configured"], report["tls_build_support"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
