#!/usr/bin/env python3
"""Sign already projected AI observations for a locally enrolled publisher."""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import runpy
import time

from loguru import logger

API = runpy.run_path(str(Path(__file__).with_name("ai-quota466-enrollment.py")))
require = API["require"]


def seal(config, publisher, rows, key, now):
    """Bind each observation to its configured account, source and quota pool."""
    enrolled = API["registry"](config)
    API["check_key"](key)
    require(API["identifier"](publisher) and publisher in enrolled,
            "publisher not enrolled")
    API["SENDER"]["validate_rows"](rows, now)
    windows = []
    for row in rows:
        slot = (row["provider_index"], row["window_index"])
        binding = enrolled[publisher].get(slot)
        require(binding is not None, "unauthorized slot")
        windows.append({"binding": dict(binding), "args": dict(row)})
    body = {"schema": 1, "publisher": publisher, "issued_at": now,
            "windows": windows}
    signature = hmac.new(key, API["canonical"](body), hashlib.sha256).hexdigest()
    packet = {"payload": body, "hmac": signature}
    require(API["verify"](config, packet, key, now) == rows,
            "signed projection differs")
    return packet


def main():
    """Create one immutable private envelope; never access providers or panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--publisher", required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = API["decode"](API["private_read"](args.registry, 32768))
        rows = API["decode"](API["private_read"](args.input, 16384))
        key = bytes.fromhex(API["private_read"](args.key_file, 128).decode().strip())
        packet = seal(config, args.publisher, rows, key, int(time.time()))
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(packet, stream, indent=2)
            stream.write("\n")
    except (ValueError, TypeError, OSError, KeyError, OverflowError):
        logger.error("AI466_ENVELOPE=FAIL; network=0")
        return 1
    logger.info("AI466_ENVELOPE=PASS windows={} network=0", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
