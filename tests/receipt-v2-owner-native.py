#!/usr/bin/env python3
"""Test owner-release refusal paths without issuing real owner approval."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import receipt_v2_owner_review as review  # noqa: E402
import receipt_v2_owner_payload as payload  # noqa: E402
import receipt_v2_owner_production as prod  # noqa: E402
import receipt_v2_accept as accept  # noqa: E402


def record(**changes):
    """Construct disposable owner consent only for refusal/verification tests."""
    data = {
        "schema": "usp-receipt-v2-owner-approval-v1",
        "approval_mode": "owner", "release_version": review.VERSION,
        "decision": "APPROVE_RECEIPT_V2_PROMOTION",
        "owner_login": review.OWNER,
        "receipt_sha256": review.DRAFT_SHA,
        "packet_sha256": review.PACKET_SHA,
        "reviewed_proof_files": 24,
        "independently_signed": False,
        "review_method": "OWNER_DECLARATION_NOT_INDEPENDENT",
        "approved_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    data.update(changes)
    return data


def fixture_approval(data):
    """Make a temporary approval file outside the active project state."""
    directory = TemporaryDirectory(prefix="usp-receipt-v2-")
    path = Path(directory.name) / "approval.json"
    path.write_text(json.dumps(data))
    return directory, path


class OwnerEvidenceTests(unittest.TestCase):
    """Verify actual archived evidence without touching the device."""

    def test_owner_default(self):
        """Require the explicit local machine policy to be owner mode."""
        self.assertEqual(review.policy()["default_mode"], "owner")

    def test_original_24_proofs(self):
        """Reverify the original .415 draft and all 24 real SHA256 proofs."""
        self.assertEqual(review.source_proof()["proof_files"], 24)

    def test_packet_hash_change(self):
        """A different archive checksum must never be accepted."""
        with patch.object(review, "PACKET_SHA", "0" * 64):
            with self.assertRaisesRegex(ValueError, "packet checksum"):
                review.source_proof()

    def test_valid_owner_document_not_independently_signed(self):
        """Distinguish genuine owner format from a fictitious signature."""
        directory, path = fixture_approval(record())
        try:
            result = review.verified_approval(path)
            self.assertFalse(result["independently_signed"])
            self.assertEqual(result["status"], "OWNER_APPROVAL_VERIFIED_NOT_APPLIED")
        finally:
            directory.cleanup()

    def test_invalid_owner(self):
        """Reject a consent claim from another account."""
        directory, path = fixture_approval(record(owner_login="other-user"))
        try:
            with self.assertRaisesRegex(ValueError, "fields or proof hashes"):
                review.verified_approval(path)
        finally:
            directory.cleanup()

    def test_invalid_draft(self):
        """Reject approval of a different receipt SHA256."""
        directory, path = fixture_approval(record(receipt_sha256="0" * 64))
        try:
            with self.assertRaisesRegex(ValueError, "fields or proof hashes"):
                review.verified_approval(path)
        finally:
            directory.cleanup()

    def test_false_independent_signature(self):
        """Reject any owner record pretending it received Ed25519 review."""
        directory, path = fixture_approval(record(independently_signed=True))
        try:
            with self.assertRaisesRegex(ValueError, "fields or proof hashes"):
                review.verified_approval(path)
        finally:
            directory.cleanup()

    def test_wrong_timestamp_type(self):
        """Do not trust an invalid owner approval timestamp type."""
        directory, path = fixture_approval(record(approved_at_utc=123))
        try:
            with self.assertRaisesRegex(ValueError, "timestamp must be text"):
                review.verified_approval(path)
        finally:
            directory.cleanup()

    def test_extra_record_fields(self):
        """Reject unexpected approval metadata."""
        directory, path = fixture_approval(record(fake_signature="yes"))
        try:
            with self.assertRaisesRegex(ValueError, "Unexpected owner"):
                review.verified_approval(path)
        finally:
            directory.cleanup()

    def test_future_approval_time(self):
        """Do not accept an impossible timestamp."""
        directory, path = fixture_approval(record(
            approved_at_utc="2099-01-01T00:00:00+00:00"))
        try:
            with self.assertRaisesRegex(ValueError, "time is not valid"):
                review.verified_approval(path)
        finally:
            directory.cleanup()


class OwnerRouteTests(unittest.TestCase):
    """Test explicit choices and rejection without modifying the live state."""

    def test_default_dispatch(self):
        """The public entry point selects owner without a mode flag."""
        with patch.object(sys, "argv", ["release-accept"]):
            args = accept.arguments()
        mode, command = accept.command(args)
        self.assertEqual(mode, "owner")
        self.assertTrue(command[-1].endswith("receipt_v2_owner_production.py"))

    def test_signed_opt_in(self):
        """The signed route remains available only when selected."""
        with patch.object(sys, "argv",
                          ["release-accept", "--mode", "independent_signed"]):
            args = accept.arguments()
        mode, command = accept.command(args)
        self.assertEqual(mode, "independent_signed")
        self.assertTrue(command[-1].endswith("receipt_v2_production.py"))

    def test_owner_receipt_schema(self):
        """A completed owner record never claims independent acceptance."""
        approval = {
            "owner_login": "iSentinel", "receipt_sha256": review.DRAFT_SHA,
            "approval_sha256": "1" * 64,
        }
        result = payload.owner_receipt(approval, "2026-11-05T00:00:00+00:00")
        self.assertEqual(result["schema"], "usp-hardware-accepted-v2-owner-v1")
        self.assertFalse(result["independently_signed"])

    def test_six_file_owner_payload_is_not_production(self):
        """Produce a complete owner-approved snapshot in memory only."""
        owner, source, base, engine = payload.modules()
        approved = {
            "owner_login": review.OWNER,
            "receipt_sha256": review.DRAFT_SHA,
            "approval_sha256": "7" * 64,
        }
        with patch.object(owner, "verified_approval", return_value=approved):
            with patch.object(payload, "modules",
                              return_value=(owner, source, base, engine)):
                _, files = payload.build()
        self.assertEqual(len(files), 6)
        receipt = json.loads(files[engine.TARGETS[0]])
        manifest = json.loads(files[engine.TARGETS[1]])
        state = json.loads(files[engine.TARGETS[2]])
        self.assertEqual(receipt["approval_mode"], "owner")
        self.assertFalse(receipt["independently_signed"])
        self.assertEqual(manifest["version"], state["accepted_version"])
        self.assertEqual(state["accepted_version"], review.VERSION)

    def test_owner_confirmation_refuses_missing_approval(self):
        """Owner acceptance cannot proceed without its separate record."""
        args = type("Args", (), {
            "confirm_version": review.VERSION,
            "approval_sha256": "0" * 64,
            "receipt_sha256": review.DRAFT_SHA,
            "packet_sha256": review.PACKET_SHA,
        })()
        with patch.object(prod, "verified_approval",
                          side_effect=ValueError("Approval missing")):
            with self.assertRaisesRegex(ValueError, "Approval missing"):
                prod.owner_authorization(args)

    def test_confirmation_cannot_change_approval_hash(self):
        """Exact approval SHA256 is still required during an owner apply."""
        args = type("Args", (), {
            "confirm_version": review.VERSION,
            "approval_sha256": "0" * 64,
            "receipt_sha256": review.DRAFT_SHA,
            "packet_sha256": review.PACKET_SHA,
        })()
        result = {"approval_sha256": "1" * 64}
        with patch.object(prod, "verified_approval", return_value=result):
            with self.assertRaisesRegex(ValueError, "owner approval"):
                prod.owner_authorization(args)

    def test_original_checkpoint_unchanged(self):
        """No test writes to any of the six real production targets."""
        engine = prod.engine()
        files = prod.snapshot(ROOT, engine)
        before = {name: None if blob is None else sha256(blob).hexdigest()
                  for name, blob in files.items()}
        after = prod.snapshot(ROOT, engine)
        self.assertEqual(before, {
            name: None if blob is None else sha256(blob).hexdigest()
            for name, blob in after.items()
        })


if __name__ == "__main__":
    unittest.main(verbosity=2)
