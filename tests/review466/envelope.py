#!/usr/bin/env python3
"""Prove local signing and independent verification preserve observation time."""

import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT / "scripts/ai-quota466-envelope.py"))
FIXTURE = runpy.run_path(str(Path(__file__).with_name("enrollment.py")))


def command(script, args, ok=True):
    """Run a local subprocess and check its return code without exposing input."""
    cmd = [sys.executable, str(ROOT / "scripts" / script)] + args
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    assert (result.returncode == 0) == ok


def write_private(path, data):
    """Materialize only synthetic input inside a disposable private directory."""
    path.write_text(data)
    path.chmod(0o600)


def cli_roundtrip():
    """Exercise all three CLI steps with no sockets or real key files."""
    config, body = FIXTURE["fixture"]()
    row = body["windows"][0]["args"]
    now = int(time.time())
    row.update(observed_at=now-75, reset_at=now+1800)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        reg, key, args = root/"registry", root/"key", root/"args"
        packet, output = root/"packet", root/"output"
        write_private(reg, json.dumps(config))
        write_private(key, FIXTURE["KEY"].hex())
        write_private(args, json.dumps([row]))
        common = ["--registry", str(reg), "--publisher", "pc",
                  "--key-file", str(key)]
        sign = common + ["--input", str(args), "--output", str(packet)]
        verify = common + ["--packet", str(packet), "--output", str(output)]
        command("ai-quota466-envelope.py", sign)
        command("ai-quota466-enrollment.py", verify)
        assert json.loads(output.read_text()) == [row]
        assert output.stat().st_mode & 0o777 == 0o600
        command("ai-quota466-send.py", ["--input", str(output)])
        command("ai-quota466-envelope.py", sign, False)
        command("ai-quota466-enrollment.py", verify, False)
        assert json.loads(output.read_text()) == [row]
    return 2


def main():
    """Check sign/verify roundtrip, permissions and no-overwrite semantics."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    config, body = FIXTURE["fixture"]()
    rows = [body["windows"][0]["args"]]
    now, key = FIXTURE["NOW"], FIXTURE["KEY"]
    packet = API["seal"](config, "pc", rows, key, now)
    assert packet["payload"]["windows"][0]["args"]["observed_at"] == now-60
    negative = cli_roundtrip()
    for bad in [dict(rows[0], window_index=1),
                dict(rows[0], window_minutes=600),
                dict(rows[0], observed_at=now-901)]:
        try:
            API["seal"](config, "pc", [bad], key, now)
        except ValueError:
            negative += 1
        else:
            raise AssertionError("invalid signed row accepted")
    logger.info("AI466_ENVELOPE_NATIVE=PASS negative={} network=0", negative)


if __name__ == "__main__":
    main()
