"""Closed event schema and bounded selected-QA evidence identities."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import stat
from typing import Any, BinaryIO

CASES = frozenset({"ENG-AST-TEST", "ENG-CI-PIN", "ENG-CI-DEPS",
                   "ENG-LIVE-DENY", "ENG-REGISTRATION", "ENG-AST",
                   "ENG-EVIDENCE-TEST"})
STATUSES = frozenset({"PASS", "FAIL", "BLOCKED"})
REASONS = frozenset({"exit", "timeout", "execution_error",
                     "baseline_review_pending", "invalid_report",
                     "completed", "evidence_error", "output_limit"})
LIMIT = 64 * 1024 * 1024


def event_json(case: str, status: str, reason: str,
               duration_s: float) -> str:
    """Encode only predefined identifiers and finite monotonic durations."""
    if (type(case) is not str or case not in CASES | {"ENG-SELECTED"}
            or type(status) is not str or status not in STATUSES
            or type(reason) is not str or reason not in REASONS
            or type(duration_s) not in (float, int)
            or not 0 <= duration_s <= 3600):
        raise ValueError("Invalid engineering event")
    return json.dumps({"schema": "usp-engineering-event-v1",
                       "utc": datetime.now(timezone.utc).isoformat(),
                       "case": case, "status": status, "reason": reason,
                       "duration_s": round(duration_s, 6)},
                      separators=(",", ":"), allow_nan=False)


def file_identity(path: Path) -> dict[str, Any]:
    """Hash a bounded regular file without following its final symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = _file_state(stream)
        digest, count = sha256(), 0
        while chunk := stream.read(65536):
            count += len(chunk)
            if count > LIMIT:
                raise ValueError("Evidence exceeds limit")
            digest.update(chunk)
        _verify_read(stream, before, count)
    return {"bytes": count, "sha256": digest.hexdigest()}


def _file_state(stream: BinaryIO) -> os.stat_result:
    """Require a regular evidence file within the shared size limit."""
    state = os.fstat(stream.fileno())
    if not stat.S_ISREG(state.st_mode) or state.st_size > LIMIT:
        raise ValueError("Invalid evidence file")
    return state


def _verify_read(stream: BinaryIO, before: os.stat_result, size: int) -> None:
    """Reject evidence that changed while its open file was read."""
    after = os.fstat(stream.fileno())
    if (size != before.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns):
        raise ValueError("Evidence changed")


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate JSON fields rather than using the last value."""
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate evidence field")
        fields[key] = value
    return fields


def _reject_constant(value: str) -> Any:
    """Reject nonstandard JSON numeric constants."""
    raise ValueError("Nonfinite evidence number")


def _finite_float(value: str) -> float:
    """Reject a JSON exponent that overflows the finite float range."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Nonfinite evidence number")
    return number


def read_evidence_json(path: Path) -> dict[str, Any]:
    """Read one bounded JSON object without following a final symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = _file_state(stream)
        data = stream.read(before.st_size + 1)
        _verify_read(stream, before, len(data))
    result = json.loads(data, object_pairs_hook=_unique_fields,
                        parse_constant=_reject_constant,
                        parse_float=_finite_float)
    if type(result) is not dict:
        raise ValueError("Invalid evidence JSON object")
    return result


def evidence_inventory(directory: Path,
                       names: tuple[str, ...]) -> dict[str, Any]:
    """Require an independent, unique flat inventory of expected files."""
    if (not names or len(names) != len(set(names))
            or any(not name or Path(name).name != name or name in (".", "..")
                   for name in names)):
        raise ValueError("Invalid evidence inventory")
    return {name: file_identity(directory / name) for name in sorted(names)}


def verify_inventory(directory: Path, expected: tuple[str, ...],
                     recorded: dict[str, Any]) -> None:
    """Recompute the independent inventory and refuse any mismatch."""
    if evidence_inventory(directory, expected) != recorded:
        raise ValueError("Evidence inventory mismatch")
