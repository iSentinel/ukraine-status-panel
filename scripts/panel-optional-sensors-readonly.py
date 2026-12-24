#!/usr/bin/env python3
"""Read the panel's optional sensor states without issuing API services."""

import argparse
import asyncio
from datetime import datetime
import json
import math
import os
from pathlib import Path
import sys
from typing import Any, Iterable

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from history_native_api_common import build_client  # noqa: E402

SENSOR_NAMES = ("SHT4x Status", "Environment Temperature",
                "Environment Humidity")


def entity_mapping(entities: Iterable[Any],
                   requested: set[str]) -> dict[int, str]:
    """Require unambiguous names and keys for allowlisted entities."""
    mapping = {}
    names = set()
    for entity in entities:
        if entity.name not in requested:
            continue
        if entity.key in mapping or entity.name in names:
            raise ValueError("Ambiguous optional sensor entity")
        mapping[entity.key] = entity.name
        names.add(entity.name)
    return mapping


def sensor_value(name: str, state: Any) -> str | float | None:
    """Reject missing, nonfinite and incorrectly typed measurements."""
    if getattr(state, "missing_state", False):
        return None
    raw = getattr(state, "state", None)
    if name == "SHT4x Status":
        return raw[:120] if isinstance(raw, str) and raw.strip() else None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        try:
            return float(raw) if math.isfinite(raw) else None
        except OverflowError:
            return None
    return None


async def observe(client: Any, requested: set[str], timeout: float = 12
                  ) -> tuple[dict[int, str], dict[str, str | float | None]]:
    """Capture allowlisted entities only, with a bounded observation window."""
    entities, _ = await asyncio.wait_for(
        client.list_entities_services(), timeout=timeout)
    mapping = entity_mapping(entities, requested)
    result = {}
    event = asyncio.Event()

    def capture(state: Any) -> None:
        """Retain the latest state of a known entity."""
        name = mapping.get(state.key)
        if name is None:
            return
        result[name] = sensor_value(name, state)
        if len(result) == len(mapping):
            event.set()

    if mapping:
        client.subscribe_states(capture)
        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning("Not all optional sensor entities emitted state")
    return mapping, result


def make_record(version: str, mapping: dict[int, str],
                states: dict[str, str | float | None]) -> dict[str, Any]:
    """Distinguish observed state from absent, missing or invalid evidence."""
    available = set(mapping.values())
    missing = set(SENSOR_NAMES) - available
    unseen = available - set(states)
    invalid = {name for name, value in states.items() if value is None}
    status = ("READONLY_INCOMPLETE" if missing or unseen or invalid
              else "READONLY_COMPLETE")
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": status,
        "version": version,
        "available_sensor_names": sorted(available),
        "states": states,
        "missing_sensor_names": sorted(missing),
        "unobserved_sensor_names": sorted(unseen),
        "invalid_sensor_names": sorted(invalid),
        "services_invoked": 0,
        "device_writes": 0,
        "sht4x_hardware_presence": "NOT_ATTESTED_BY_ENTITY_EXISTENCE",
    }


def write_record(path: Path, record: dict[str, Any]) -> None:
    """Create new private evidence; never overwrite an existing file."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


async def run(args: argparse.Namespace) -> int:
    """Verify expected identity before reading optional sensor states."""
    client = build_client(args.config, args.address)
    try:
        await asyncio.wait_for(client.connect(login=True), timeout=12)
        info = await asyncio.wait_for(client.device_info(), timeout=5)
        if info.project_version != args.expected_version:
            raise ValueError("Unexpected panel version")
        mapping, states = await observe(client, set(SENSOR_NAMES))
    finally:
        await asyncio.wait_for(client.disconnect(), timeout=5)
    record = make_record(args.expected_version, mapping, states)
    write_record(args.output, record)
    logger.info("OPTIONAL_SENSOR_READONLY={} entities={} states={}",
                record["status"], len(mapping), len(states))
    return 0 if record["status"] == "READONLY_COMPLETE" else 1


def main() -> int:
    """Parse bounded passive probe arguments, including -h/--help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        return asyncio.run(run(args))
    except (ValueError, OSError, asyncio.TimeoutError) as error:
        logger.error("OPTIONAL_SENSOR_READONLY=FAIL type={}", type(error).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
