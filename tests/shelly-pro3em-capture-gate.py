#!/usr/bin/env python3
"""Validate saved Pro 3EM/3CT63 RPC evidence without hardware acceptance."""

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import stat

from loguru import logger

ROOT = Path(__file__).resolve().parent
MODELS = ("SPEM-003CEBEU", "SPEM-003CEBEU63")
KEYS = frozenset((
    "schema", "source", "captured_at", "model", "gen", "profile",
    "http_status", "rpc_method", "rpc_status",
))
PHASES = ("a", "b", "c")
MAX_CAPTURE_BYTES = 16384
MAX_JSON_NESTING = 32


class CaptureError(ValueError):
    """A fixed, nonsecret capture rejection code."""


def reference_parser():
    """Reuse the existing independently tested voltage reference parser."""
    path = ROOT / "shelly-rpc-reference-parser.py"
    spec = importlib.util.spec_from_file_location("shelly_rpc_reference", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def unique_object(pairs):
    """Reject duplicate JSON keys, including nested status keys."""
    result = {}
    for name, value in pairs:
        if name in result:
            raise CaptureError("DUPLICATE_JSON_KEY")
        result[name] = value
    return result


def open_regular_input(path):
    """Open path components without following links, including parents."""
    path = path.absolute()
    if ".." in path.parts or len(path.parts) < 2:
        raise CaptureError("INPUT_UNSAFE_PATH")
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY |
                            os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        return os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW |
                       os.O_NONBLOCK, dir_fd=directory)
    except OSError as exc:
        raise CaptureError("INPUT_MISSING_OR_LINKED") from exc
    finally:
        os.close(directory)


def bounded_input(fd):
    """Read a pinned regular file with an exact 16-KiB upper bound."""
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise CaptureError("INPUT_NOT_REGULAR")
        if before.st_size < 2 or before.st_size > MAX_CAPTURE_BYTES:
            raise CaptureError("INPUT_SIZE_INVALID")
        chunks, size = [], 0
        while size <= MAX_CAPTURE_BYTES:
            chunk = os.read(fd, MAX_CAPTURE_BYTES + 1 - size)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        raw = b"".join(chunks)
        after = os.fstat(fd)
        fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns",
                  "st_ctime_ns")
        if (len(raw) != before.st_size
                or any(getattr(before, key) != getattr(after, key)
                       for key in fields)):
            raise CaptureError("INPUT_CHANGED_DURING_READ")
        return raw
    finally:
        os.close(fd)


def strict_constant(value):
    """Reject JavaScript-style nonstandard numeric JSON constants."""
    raise CaptureError("INPUT_NONSTANDARD_JSON_CONSTANT")


def strict_float(value):
    """Reject JSON exponent overflow rather than coercing to infinity."""
    number = float(value)
    if not math.isfinite(number):
        raise CaptureError("INPUT_NONFINITE_JSON_NUMBER")
    return number


def check_json_nesting(raw):
    """Bound input nesting; ignore brackets inside escaped JSON strings."""
    depth, quoted, escaped = 0, False, False
    for char in raw:
        if quoted:
            if escaped:
                escaped = False
            elif char == 92:
                escaped = True
            elif char == 34:
                quoted = False
        elif char == 34:
            quoted = True
        elif char in (91, 123):
            depth += 1
            if depth > MAX_JSON_NESTING:
                raise CaptureError("INPUT_JSON_TOO_DEEP")
        elif char in (93, 125):
            depth -= 1
            if depth < 0:
                raise CaptureError("INPUT_JSON_INVALID")


def read_capture(path):
    """Load bounded JSON from a stable, non-linked regular file."""
    raw = bounded_input(open_regular_input(path))
    check_json_nesting(raw)
    try:
        data = json.loads(raw, object_pairs_hook=unique_object,
                          parse_constant=strict_constant,
                          parse_float=strict_float)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise CaptureError("INPUT_JSON_INVALID") from exc
    if not isinstance(data, dict) or set(data) != KEYS:
        raise CaptureError("CAPTURE_SCHEMA_FIELDS_INVALID")
    return data, hashlib.sha256(raw).hexdigest()


def check_time(value):
    """Require offset-aware recent capture time, allowing small clock skew."""
    if not isinstance(value, str):
        raise CaptureError("CAPTURE_TIME_INVALID")
    try:
        captured = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CaptureError("CAPTURE_TIME_INVALID") from exc
    if captured.tzinfo is None or captured.utcoffset() is None:
        raise CaptureError("CAPTURE_TIME_NO_TIMEZONE")
    age = (datetime.now(timezone.utc) - captured).total_seconds()
    if age < -120:
        raise CaptureError("CAPTURE_TIME_FUTURE")
    if age > 180:
        raise CaptureError("CAPTURE_TIME_STALE")
    return captured.astimezone(timezone.utc).isoformat(), age


def check_header(data, wanted):
    """Enforce exact model and explicit profile without assuming identity."""
    if data["schema"] != "usp-shelly-readonly-capture-v1":
        raise CaptureError("CAPTURE_SCHEMA_VERSION_INVALID")
    if data["source"] != "saved_readonly_rpc":
        raise CaptureError("CAPTURE_SOURCE_INVALID")
    if data["model"] not in MODELS or data["model"] != wanted:
        raise CaptureError("MODEL_MISMATCH")
    if type(data["gen"]) is not int or data["gen"] != 2:
        raise CaptureError("DEVICE_GENERATION_INVALID")
    mode = data["profile"]
    if mode not in ("triphase", "monophase"):
        raise CaptureError("PROFILE_NOT_CONFIRMED")
    if wanted == "SPEM-003CEBEU63" and mode != "triphase":
        raise CaptureError("THREE_CT63_PROFILE_NOT_QUALIFIED")
    if type(data["http_status"]) is not int or data["http_status"] != 200:
        raise CaptureError("RPC_HTTP_STATUS_INVALID")
    method = "EM.GetStatus" if mode == "triphase" else "EM1.GetStatus"
    if data["rpc_method"] != method:
        raise CaptureError("RPC_METHOD_PROFILE_MISMATCH")
    return mode


def check_phases(data, mode):
    """Parse three explicitly selected phases or EM1 channels."""
    parser = reference_parser()
    samples = data["rpc_status"]
    if mode == "triphase":
        if not isinstance(samples, dict):
            raise CaptureError("TRIPHASE_STATUS_INVALID")
        try:
            return {phase: parser.parse_voltage(
                samples, "triphase", phase=phase) for phase in PHASES}
        except ValueError as exc:
            raise CaptureError("RPC_MEASUREMENT_INVALID") from exc
    if not isinstance(samples, list) or len(samples) != 3:
        raise CaptureError("MONOPHASE_CHANNELS_INVALID")
    try:
        return {phase: parser.parse_voltage(
            samples[index], "em1", channel=index)
            for index, phase in enumerate(PHASES)}
    except ValueError as exc:
        raise CaptureError("RPC_MEASUREMENT_INVALID") from exc


def quality_report(data, wanted):
    """Return sanitized data quality only, never hardware acceptance."""
    mode = check_header(data, wanted)
    captured, age = check_time(data["captured_at"])
    phases = check_phases(data, mode)
    return {
        "status": "PASS_CAPTURE_SCHEMA_ONLY_HARDWARE_NOT_ACCEPTED",
        "model": wanted, "profile": mode, "captured_at_utc": captured,
        "age_seconds": round(age, 3),
        "phase_voltages": phases, "phase_count": len(phases),
        "source_only": True, "device_contacted": False,
        "device_identity_enrolled": False, "hardware_accepted": False,
        "firmware_modified": False, "ota_performed": False,
    }


def arguments():
    """Require a saved input, exact intended model and fresh output path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--expected-model", required=True, choices=MODELS)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new in an existing directory")
    return args


def main():
    """Write a secret-free verdict without touching any real device."""
    args = arguments()
    try:
        sample, digest = read_capture(args.input)
        result = quality_report(sample, args.expected_model)
        result["input_sha256"] = digest
        rc = 0
    except (CaptureError, OSError, TypeError) as error:
        code = str(error) if isinstance(error, CaptureError) else (
            "INPUT_UNREADABLE_OR_MALFORMED")
        result = {
            "status": "NO_GO_CAPTURE_QUALITY", "reason": code,
            "hardware_accepted": False, "device_contacted": False,
            "firmware_modified": False, "ota_performed": False,
        }
        rc = 2
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
    logger.info("SHELLY_3EM_SAVED_CAPTURE={} source_only=1", result["status"])
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
