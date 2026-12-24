#!/usr/bin/env python3
"""Offline tests for the explicit .466 Native API sender."""

import argparse
import asyncio
import base64
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT / "scripts/ai-quota466-send.py"))
NOW = 1800000000
MAC = "021122334455"
NAME = "ukraine-status-panel"


def row(**changes):
    """Create fake arguments, never an actual account snapshot."""
    return dict(dict(provider_index=0, window_index=0,
                     remaining_percent=75.5, observed_at=NOW - 30,
                     reset_at=NOW + 3600, window_minutes=300), **changes)


class Client:
    """A fake Native API client with no socket or real credentials."""

    def __init__(self, version=API["VERSION"], mac=MAC, name=NAME,
                 service="ai_quota_window", schema=None, fail=False):
        self.info = SimpleNamespace(project_version=version, mac_address=mac,
                                    name=name)
        types = API["ARG_TYPES"] if schema is None else schema
        args = [SimpleNamespace(name=k, type=v) for k, v in types.items()]
        self.services = [SimpleNamespace(name=service, args=args)]
        self.fail = fail
        self.calls = []
        self.closed = False

    async def connect(self, login):
        """Require encrypted-client login path."""
        assert login

    async def device_info(self):
        """Return the test device identity."""
        return self.info

    async def list_entities_services(self):
        """Provide a fake action schema."""
        return [], self.services

    async def execute_service(self, service, args):
        """Record dispatch and optionally simulate an uncertain delivery."""
        self.calls.append(args)
        if self.fail:
            raise TimeoutError

    async def disconnect(self):
        """Record cleanup even after error."""
        self.closed = True


def reject(fn):
    """Require strict rejection of malformed input."""
    try:
        fn()
    except (ValueError, TypeError):
        return
    raise AssertionError("accepted invalid input")


def input_tests():
    """Test ranges, exact shapes, duplicate keys and key file controls."""
    assert API["validate_rows"]([row()], NOW)[0]["remaining_percent"] == 75.5
    assert API["address"]("192.168.1.10") == "192.168.1.10"
    assert API["mac"]("02:11:22:33:44:55") == MAC
    mutations = [
        dict(provider_index=True), dict(provider_index=4),
        dict(window_index=2), dict(remaining_percent=float("nan")),
        dict(remaining_percent=100.1), dict(remaining_percent=-1),
        dict(observed_at=NOW - 901), dict(observed_at=NOW + 31),
        dict(reset_at=NOW), dict(reset_at=NOW + 86400),
        dict(window_minutes=0), dict(window_minutes=True), dict(token="fake"),
    ]
    for bad in mutations:
        reject(lambda: API["validate_rows"]([row(**bad)], NOW))
    reject(lambda: API["validate_rows"]([row(), row()], NOW))
    reject(lambda: API["address"]("8.8.8.8"))
    reject(lambda: API["mac"]("00:00:00:00:00:00"))
    with tempfile.TemporaryDirectory() as folder:
        key = Path(folder) / "key"
        key.write_bytes(base64.b64encode(bytes(32)))
        key.chmod(0o600)
        assert API["load_psk"](key)
        key.chmod(0o644)
        reject(lambda: API["load_psk"](key))
        args = Path(folder) / "args.json"
        args.write_text('[{"provider_index":0,"provider_index":1}]')
        reject(lambda: API["load_rows"](args, NOW))
        args.write_bytes(b"x" * 16385)
        reject(lambda: API["load_rows"](args, NOW))
    return len(mutations) + 6


async def transport_tests():
    """Check no action before identity validation; never retry a timeout."""
    good = Client()
    assert await API["publish"](good, [row(), row(window_index=1)],
                                MAC, NAME, lambda: NOW) == 2
    assert len(good.calls) == 2 and good.closed
    invalid = [Client(version="0.115.441-dev"), Client(mac="021122334456"),
               Client(name="other-panel"), Client(service="other"),
               Client(schema={**API["ARG_TYPES"], "provider_index": 2}),
               Client(schema={})]
    for client in invalid:
        try:
            await API["publish"](client, [row()], MAC, NAME, lambda: NOW)
        except ValueError:
            assert client.calls == [] and client.closed
        else:
            raise AssertionError("wrong target accepted")
    uncertain = Client(fail=True)
    try:
        await API["publish"](uncertain, [row(), row(window_index=1)],
                             MAC, NAME, lambda: NOW)
    except TimeoutError:
        assert len(uncertain.calls) == 1 and uncertain.closed
    else:
        raise AssertionError("timeout not surfaced")
    return len(invalid) + 1


def main():
    """Run without accessing accounts, the panel or the network."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    count = input_tests() + asyncio.run(transport_tests())
    logger.info("AI466_SENDER=PASS negative={} network=0 ota=0", count)


if __name__ == "__main__":
    main()
