#!/usr/bin/env python3
"""Offline optional sensor contract, using only a synthetic API client."""
import asyncio
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
from typing import Any, Callable

stub = ModuleType("history_native_api_common")
stub.build_client = lambda *args: None
sys.modules[stub.__name__] = stub
path = (Path(sys.argv[1]) if len(sys.argv) == 2 else
        Path(__file__).resolve().parents[1] / "scripts/panel-optional-sensors-readonly.py")
spec = importlib.util.spec_from_file_location("sensor_probe", path)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
NAMES = probe.SENSOR_NAMES
checks = 0


def check(ok: bool, name: str) -> None:
    """Fail explicitly even with optimized Python."""
    global checks
    if not ok:
        raise RuntimeError(name)
    checks += 1
    print("PASS", name)


def entity(key: int, name: str) -> SimpleNamespace:
    """Build a synthetic entity."""
    return SimpleNamespace(key=key, name=name)


def state(key: int, value: Any, missing: bool = False) -> SimpleNamespace:
    """Build a synthetic sensor state."""
    return SimpleNamespace(key=key, state=value, missing_state=missing)


class Client:
    """Synthetic API client with no network operations."""
    def __init__(self, entities: list[SimpleNamespace],
                 states: list[SimpleNamespace], version: str = "test") -> None:
        """Initialize isolated entity and state fixtures."""
        self.entities, self.states = entities, states
        self.version = version
        self.listed = False
        self.closed = False

    async def connect(self, login: bool) -> None:
        """Validate the synthetic connection request."""
        if not login:
            raise RuntimeError("login not requested")

    async def device_info(self) -> SimpleNamespace:
        """Return the configured fixture version."""
        return SimpleNamespace(project_version=self.version)

    async def list_entities_services(self) -> tuple[list[SimpleNamespace], list[Any]]:
        """Return only fixture entities and no services."""
        self.listed = True
        return self.entities, []

    def subscribe_states(self, callback: Callable[[SimpleNamespace], None]) -> None:
        """Emit the synthetic states synchronously."""
        for item in self.states:
            callback(item)

    async def disconnect(self) -> None:
        """Mark the synthetic client closed."""
        self.closed = True


async def observe_cases() -> None:
    """Verify complete, missing and ambiguous entity evidence."""
    entities = [entity(i+1, n) for i, n in enumerate(NAMES)]
    states = [state(1, "Ready"), state(2, 21.5), state(3, 45), state(9, "ignored")]
    mapping, values = await probe.observe(Client(entities, states), set(NAMES), .01)
    check(values == dict(zip(NAMES, ["Ready", 21.5, 45.0])), "allowlist")
    check(probe.make_record("test", mapping, values)["status"] == "READONLY_COMPLETE", "complete")
    mapping, values = await probe.observe(Client(entities, states[:2]), set(NAMES), .01)
    record = probe.make_record("test", mapping, values)
    check(record["status"] == "READONLY_INCOMPLETE", "timeout incomplete")
    check(record["unobserved_sensor_names"] == [NAMES[2]], "missing emission")
    mapping, values = await probe.observe(Client([], []), set(NAMES), .01)
    check(probe.make_record("test", mapping, values)["status"] == "READONLY_INCOMPLETE", "no entities")
    for items in ([entity(1,NAMES[0]),entity(1,NAMES[1])],
                  [entity(1,NAMES[0]),entity(2,NAMES[0])]):
        try:
            await probe.observe(Client(items, []), set(NAMES), .01)
        except ValueError:
            check(True,"duplicate entity rejected")
        else:
            check(False,"duplicate entity accepted")


async def run_cases(folder: Path) -> None:
    """Verify identity and exclusive evidence publication."""
    args = SimpleNamespace(config=Path("synthetic"), address="synthetic",
                           expected_version="test", output=folder/"out.json")
    wrong = Client([], [], "wrong")
    probe.build_client = lambda *args: wrong
    try:
        await probe.run(args)
    except ValueError:
        check(not wrong.listed and wrong.closed and not args.output.exists(),
              "wrong version fails before observation")
    else:
        check(False,"version mismatch accepted")
    valid = Client([entity(1,NAMES[0])], [state(1,"Ready")])
    probe.build_client = lambda *args: valid
    check(await probe.run(args)==1 and valid.closed,"incomplete exit code")
    check(args.output.stat().st_mode & 0o777 == 0o600,"private evidence")
    before = args.output.read_bytes()
    try:
        probe.write_record(args.output, {})
    except FileExistsError:
        check(args.output.read_bytes()==before,"no overwrite")
    else:
        check(False,"overwrite accepted")


def value_cases() -> None:
    """Verify finite typed values and bounded text."""
    for value in (True, "21", float("nan"), float("inf"), 10**1000):
        check(probe.sensor_value(NAMES[1],state(2,value)) is None,"invalid numeric")
    check(probe.sensor_value(NAMES[1],state(2,21,True)) is None,"missing flag")
    check(probe.sensor_value(NAMES[0],state(1,False)) is None,"invalid status")
    check(probe.sensor_value(NAMES[0],state(1,"")) is None,"empty status")
    check(len(probe.sensor_value(NAMES[0],state(1,"x"*200)))==120,"bounded status")
    record=probe.make_record("test",{1:NAMES[0]},{NAMES[0]:None})
    check(record["invalid_sensor_names"]==[NAMES[0]],"invalid evidence classified")


async def main() -> None:
    """Execute all offline tests."""
    value_cases()
    await observe_cases()
    with tempfile.TemporaryDirectory() as tmp:
        await run_cases(Path(tmp))
    print("CHECKS",checks)


if __name__ == "__main__":
    asyncio.run(main())
