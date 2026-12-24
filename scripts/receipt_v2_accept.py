#!/usr/bin/env python3
"""Select owner approval by default or opt into independent Ed25519 approval.

Preview is always read-only. Real acceptance requires two separate commands:
the owner records explicit approval and the operator confirms exact hashes.
Never compile, flash, run OTA or contact devices from this entry point.
"""

import argparse
from pathlib import Path
import subprocess
import sys

from loguru import logger

from receipt_v2_owner_review import policy

SCRIPTS = Path(__file__).resolve().parent


def arguments():
    """Make owner the default without weakening the original signed route."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["owner", "independent_signed"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record-approval", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--recover-txid")
    parser.add_argument("--confirm-version")
    parser.add_argument("--confirm-receipt-sha256")
    parser.add_argument("--confirm-packet-sha256")
    parser.add_argument("--owner-statement")
    parser.add_argument("--approval-sha256")
    parser.add_argument("--receipt-sha256")
    parser.add_argument("--packet-sha256")
    parser.add_argument("--output")
    return parser.parse_args()


def command(args):
    """Use one approved local executable, never a shell or external script."""
    mode = args.mode or policy()["default_mode"]
    if args.record_approval:
        if mode != "owner":
            raise ValueError("Only owner mode can record local owner consent")
        script = "receipt_v2_owner_review.py"
    elif mode == "owner":
        script = "receipt_v2_owner_production.py"
    else:
        script = "receipt_v2_production.py"
    selected = [sys.executable, "-B", str(SCRIPTS / script)]
    return mode, selected


def options(args, mode):
    """Pass only arguments supported by the selected guarded operation."""
    if args.record_approval:
        keys = ("confirm_version", "confirm_receipt_sha256",
                "confirm_packet_sha256", "owner_statement", "output")
        return ["--record-approval"] + supplied(args, keys)
    keys = ("confirm_version", "approval_sha256", "receipt_sha256", "output")
    if mode == "owner":
        keys = keys + ("packet_sha256",)
    prefix = ["--apply"] if args.apply else []
    if args.recover_txid:
        prefix = ["--recover-txid", args.recover_txid]
    return prefix + supplied(args, keys)


def supplied(args, names):
    """Include only expressly provided values in a child command."""
    result = []
    for name in names:
        value = getattr(args, name)
        if value is not None:
            result.extend(("--" + name.replace("_", "-"), value))
    return result


def main():
    """Dispatch the verified default or explicitly selected signed route."""
    args = arguments()
    try:
        mode, selected = command(args)
        status = subprocess.run(
            selected + options(args, mode), check=False
        ).returncode
    except (ValueError, OSError) as error:
        logger.error("RELEASE_APPROVAL=BLOCKED {}", error)
        raise SystemExit(2) from error
    logger.info("RELEASE_APPROVAL_MODE={} exit={}", mode, status)
    raise SystemExit(status)


if __name__ == "__main__":
    main()
