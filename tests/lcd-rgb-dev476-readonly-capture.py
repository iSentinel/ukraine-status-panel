#!/usr/bin/env python3
"""Capture RGB telemetry for the exact .476 dev profile without actions."""

import asyncio
from hashlib import sha256
import os

import aioesphomeapi as api
from loguru import logger

import importlib
base = importlib.import_module("lcd-rgb-native-readonly-capture")

VERSION = "0.115.476-dev"
CONFIG_SHA256 = "dc38389b76b6ecdc725f0f806650a9ab706d455dc596ef37f5a7fbc7070c74a8"
EXPECTED_ARGS = (
    ("provider_index", api.UserServiceArgType.INT),
    ("window_index", api.UserServiceArgType.INT),
    ("remaining_percent", api.UserServiceArgType.FLOAT),
    ("observed_at", api.UserServiceArgType.INT),
    ("reset_at", api.UserServiceArgType.INT),
    ("window_minutes", api.UserServiceArgType.INT),
)


def discover(entities, services):
    """Verify the precise known service schema; never execute any service."""
    if len(services) != 1 or not isinstance(services[0], api.UserService):
        raise RuntimeError("Unexpected dev service inventory")
    service = services[0]
    if (service.name != "ai_quota_window"
            or service.supports_response != api.SupportsResponseType.NONE
            or any(not isinstance(arg, api.UserServiceArg)
                   for arg in service.args)
            or tuple((arg.name, arg.type) for arg in service.args)
            != EXPECTED_ARGS):
        raise RuntimeError("Unexpected dev service schema")
    return base.discover(entities, [])


async def collect(args):
    """Read identity and subscribe once; no custom API actions or UART."""
    client = base.build_client(args.config, args.address)
    try:
        await client.connect(login=True)
        info = await client.device_info()
        if (info.name != "ukraine-status-panel"
                or info.project_version != VERSION or not info.compilation_time):
            raise RuntimeError("Unexpected physical identity")
        entities, services = await client.list_entities_services()
        keys = discover(entities, services)
        values, updates, ready = {}, {}, asyncio.Event()
        client.subscribe_states(base.callback(keys, values, updates, ready))
        await asyncio.wait_for(ready.wait(), timeout=30)
        descriptor = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            base.record(stream, {
                "kind": "meta", "schema": 1,
                "source": "native_api_readonly", "version": VERSION,
                "native_identity_checked": True, "read_only": True,
                "dev_service_schema_verified": True, "services_invoked": 0,
                "compilation_time": info.compilation_time,
            })
            count = await base.sample_loop(args, client, stream, values, updates)
            logger.info("RGB_DEV476_READONLY=PASS samples={} actions=0", count)
    finally:
        await client.disconnect()


def main():
    """Require the exact frozen profile and the explicit passive CLI switch."""
    args = base.get_args()
    if (args.expected_version != VERSION
            or sha256(args.config.read_bytes()).hexdigest() != CONFIG_SHA256):
        raise SystemExit("Exact .476 config and version required")
    asyncio.run(collect(args))


if __name__ == "__main__":
    main()
