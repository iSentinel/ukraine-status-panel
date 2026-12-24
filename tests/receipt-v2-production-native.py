#!/usr/bin/env python3
"""Exercise the guarded release path using disposable signed fixtures only."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load(name, relative):
    """Import an existing module without executing its command line."""
    source = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copied(engine):
    """Create a real-shaped release tree outside the production project."""
    folder = TemporaryDirectory(prefix="usp-receipt-v2-production-")
    root = Path(folder.name)
    for name in engine.TARGETS:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / name).exists():
            target.write_bytes((ROOT / name).read_bytes())
    return folder, root


def refuse(callback):
    """Require an unsafe operation to fail closed."""
    try:
        callback()
    except (ValueError, OSError, KeyError, TypeError):
        return
    raise AssertionError("Unsafe production action unexpectedly succeeded")


def signed_payload(modules):
    """Prepare an actual signed fixture with a temporary, untrusted key."""
    prod, engine, payload, review, keys = modules
    folder = TemporaryDirectory(prefix="usp-v2-production-review-")
    trust, approval, _ = keys.fixture(Path(folder.name), review)
    signed = review.verify(ROOT, trust, approval, prod.DRAFT)
    signed_preview, desired = payload.build_signed_payload(trust, approval)
    assert signed["status"] == "SIGNED_REVIEW_VERIFIED_NOT_APPLIED"
    assert signed_preview["status"] == "SIGNED_PREVIEW_ONLY_NOT_APPLIED"
    metadata = {
        "approval_sha256": sha256(approval.read_bytes()).hexdigest(),
        "receipt_sha256": signed["receipt_sha256"],
        "authority_sha256": sha256(trust.read_bytes()).hexdigest(),
    }
    return folder, desired, metadata, signed


def commit_case(prod, engine, desired, metadata):
    """Commit the full six-file payload and inspect committed authorization."""
    folder, root = copied(engine)
    with folder:
        old = prod.snapshot(root, engine)
        assert prod.transaction(
            engine, root, old, desired, metadata, "approved-test"
        ) == "COMMITTED"
        assert prod.snapshot(root, engine) == desired
        journal = engine.inspect(root, root / engine.TXNS / "approved-test")
        assert journal["authorization"] == metadata
        engine.require_clean_transactions(root)
    return 1


def recovery_cases(prod, engine, desired, metadata):
    """Recover from interruptions after each of the six file replacements."""
    for offset in range(1, len(engine.TARGETS) + 1):
        folder, root = copied(engine)
        with folder:
            original = prod.snapshot(root, engine)
            txid = "crash-test"
            with engine.locked(root):
                before = engine.verify_before(root, desired)
                journal = engine.prepare(
                    root, txid, before, desired, authorization=metadata
                )
                try:
                    engine.commit_steps(
                        root, journal, desired, crash_after=offset
                    )
                except KeyboardInterrupt:
                    pass
                else:
                    raise AssertionError("Crash was not triggered")
            assert prod.recover_transaction(
                engine, root, txid, metadata
            ) == "RECOVERED"
            assert prod.snapshot(root, engine) == original
            assert prod.recover_transaction(
                engine, root, txid, metadata
            ) == "NO_CHANGE"
            engine.require_clean_transactions(root)
    return len(engine.TARGETS) * 2


def rejected_cases(prod, engine, desired, metadata, signed):
    """Reject wrong trust metadata, stale state and bad confirmations."""
    folder, root = copied(engine)
    with folder:
        old = prod.snapshot(root, engine)
        refuse(lambda: prod.check_confirmation(
            SimpleNamespace(
                confirm_version="0.115.415-dev",
                approval_sha256="0" * 64,
                receipt_sha256=signed["receipt_sha256"],
            ), signed, metadata["approval_sha256"]
        ))
        refuse(lambda: prod.check_confirmation(
            SimpleNamespace(
                confirm_version="0.115.416-dev",
                approval_sha256=metadata["approval_sha256"],
                receipt_sha256=signed["receipt_sha256"],
            ), signed, metadata["approval_sha256"]
        ))
        refuse(lambda: prod.check_confirmation(
            SimpleNamespace(
                confirm_version="0.115.415-dev",
                approval_sha256=metadata["approval_sha256"],
                receipt_sha256="0" * 64,
            ), signed, metadata["approval_sha256"]
        ))
        first = engine.TARGETS[2]
        (root / first).write_bytes(b"unrelated file change\n")
        refuse(lambda: prod.transaction(
            engine, root, old, desired, metadata, "stale"
        ))
        assert not (root / engine.TXNS / "stale").exists()
    return 4


def tampered_journal(prod, engine, desired, metadata):
    """Require a matching signed approval before an unfinished recovery."""
    folder, root = copied(engine)
    with folder:
        old = prod.snapshot(root, engine)
        with engine.locked(root):
            before = engine.verify_before(root, desired)
            journal = engine.prepare(
                root, "pending", before, desired, authorization=metadata
            )
            try:
                engine.commit_steps(root, journal, desired, crash_after=1)
            except KeyboardInterrupt:
                pass
        refuse(lambda: prod.recover_transaction(
            engine, root, "pending", dict(metadata, receipt_sha256="0" * 64)
        ))
        assert prod.recover_transaction(
            engine, root, "pending", metadata
        ) == "RECOVERED"
        assert prod.snapshot(root, engine) == old
    return 2


def main():
    """Verify signed transactions and leave every production byte unchanged."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    modules = (
        load("usp_v2_prod_test", "scripts/receipt_v2_production.py"),
        load("usp_v2_engine_test", "scripts/receipt_v2_atomic.py"),
        load("usp_v2_payload_test", "scripts/receipt_v2_payload_preview.py"),
        load("usp_v2_review_test", "scripts/receipt_v2_review.py"),
        load("usp_v2_key_test", "tests/receipt-v2-review-native.py"),
    )
    prod, engine, _, _, _ = modules
    before = prod.snapshot(ROOT, engine)
    signed_folder, desired, metadata, signed = signed_payload(modules)
    with signed_folder:
        count = commit_case(prod, engine, desired, metadata)
        count += recovery_cases(prod, engine, desired, metadata)
        count += rejected_cases(prod, engine, desired, metadata, signed)
        count += tampered_journal(prod, engine, desired, metadata)
        refuse(lambda: prod.checked_identity(engine, Path("/tmp")))
        count += 1
    assert prod.snapshot(ROOT, engine) == before
    logger.info(
        "RECEIPT_V2_PRODUCTION_NATIVE=PASS cases={} production_writes=0",
        count,
    )


if __name__ == "__main__":
    main()
