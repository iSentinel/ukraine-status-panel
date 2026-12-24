#!/usr/bin/env python3
"""Exercise owner-approved six-file transactions only in temporary fixtures.

No real owner approval is created; no device is contacted and no project
checkpoint is modified. The original crash-safe transaction engine is reused.
"""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
sys.path.insert(0, str(ROOT / "scripts"))


def load(name, relative):
    """Import an existing module without its executable command line."""
    path = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_modules():
    """Load the original transaction and new owner approval components."""
    return (
        load("owner_fixture_engine", "scripts/receipt_v2_atomic.py"),
        load("owner_fixture_prod", "scripts/receipt_v2_production.py"),
        load("owner_fixture_payload", "scripts/receipt_v2_owner_payload.py"),
        load("owner_fixture_auth", "scripts/receipt_v2_owner_production.py"),
    )


def create_payload(payload, owner):
    """Prepare an owner-marked six-file receipt in memory, not on disk."""
    review, signed, base, engine = payload.modules()
    fake = {
        "owner_login": "iSentinel",
        "approval_sha256": "7" * 64,
        "receipt_sha256": review.DRAFT_SHA,
    }
    with patch.object(review, "verified_approval", return_value=fake):
        with patch.object(payload, "modules",
                          return_value=(review, signed, base, engine)):
            _, contents = payload.build()
    assert json.loads(contents[engine.TARGETS[0]])["independently_signed"] is False
    return contents, owner.authorization(fake)


def fixture_root(engine):
    """Copy the six real target shapes to an isolated temporary directory."""
    temp = TemporaryDirectory(prefix="usp-receipt-v2-owner-fixture-")
    root = Path(temp.name)
    for name in engine.TARGETS:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        original = ROOT / name
        if original.is_file():
            target.write_bytes(original.read_bytes())
    return temp, root


def commit_verified(engine, prod, contents, auth):
    """Commit an owner fixture and confirm exact journal authorization."""
    folder, root = fixture_root(engine)
    with folder:
        before = prod.snapshot(root, engine)
        result = prod.transaction(
            engine, root, before, contents, auth, "owner-accepted-test"
        )
        assert result == "COMMITTED"
        assert prod.snapshot(root, engine) == contents
        journal = engine.inspect(root, root / engine.TXNS / "owner-accepted-test")
        assert journal["authorization"] == auth
        assert auth["approval_mode"] == "owner"
        assert auth["independently_signed"] is False
        engine.require_clean_transactions(root)
    return 1


def recover_at_each_boundary(engine, prod, contents, auth):
    """Roll back interrupted fixtures after each of six atomic replacements."""
    for offset in range(1, 7):
        folder, root = fixture_root(engine)
        with folder:
            original = prod.snapshot(root, engine)
            with engine.locked(root):
                before = engine.verify_before(root, contents)
                journal = engine.prepare(
                    root, "owner-crash", before, contents, authorization=auth
                )
                try:
                    engine.commit_steps(
                        root, journal, contents, crash_after=offset
                    )
                except KeyboardInterrupt:
                    pass
                else:
                    raise AssertionError("Expected interrupted owner transaction")
            assert prod.recover_transaction(
                engine, root, "owner-crash", auth
            ) == "RECOVERED"
            assert prod.snapshot(root, engine) == original
            engine.require_clean_transactions(root)
    return 6


def reject_unauthorized_recovery(engine, prod, contents, auth):
    """Refuse another owner's hash or a forged independent-review marker."""
    folder, root = fixture_root(engine)
    with folder:
        original = prod.snapshot(root, engine)
        with engine.locked(root):
            before = engine.verify_before(root, contents)
            journal = engine.prepare(
                root, "owner-wrong-auth", before, contents, authorization=auth
            )
            try:
                engine.commit_steps(root, journal, contents, crash_after=1)
            except KeyboardInterrupt:
                pass
        for invalid in (
            dict(auth, approval_sha256="0" * 64),
            dict(auth, independently_signed=True),
        ):
            try:
                prod.recover_transaction(
                    engine, root, "owner-wrong-auth", invalid
                )
            except ValueError:
                continue
            raise AssertionError("Wrong owner authorization was accepted")
        assert prod.recover_transaction(
            engine, root, "owner-wrong-auth", auth
        ) == "RECOVERED"
        assert prod.snapshot(root, engine) == original
    return 2


def main():
    """Run disposable owner recovery tests and verify original bytes."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    engine, prod, payload, owner = test_modules()
    before = prod.snapshot(ROOT, engine)
    contents, auth = create_payload(payload, owner)
    count = commit_verified(engine, prod, contents, auth)
    count += recover_at_each_boundary(engine, prod, contents, auth)
    count += reject_unauthorized_recovery(engine, prod, contents, auth)
    assert prod.snapshot(ROOT, engine) == before
    assert all(sha256(value).hexdigest() for value in contents.values())
    logger.info(
        "OWNER_V2_TRANSACTION=PASS cases={} production_writes=0 "
        "independently_signed=false",
        count,
    )


if __name__ == "__main__":
    main()
