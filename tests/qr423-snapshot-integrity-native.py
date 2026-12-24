"""Qualify strict offline QR423 snapshot parsing and continuity."""

from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent


def load(name: str) -> ModuleType:
    """Import an offline module without executing its CLI."""
    spec = spec_from_file_location(name, ROOT / (name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODEL = load("qr423-postpower-evidence")
CROSS = load("qr423-cross-session-continuity")
FIXTURE = load("qr423-postpower-evidence-native")


class Tests(unittest.TestCase):
    """Keep all negative cases explicitly synthetic."""

    def setUp(self) -> None:
        """Create an isolated file and a valid synthetic trace."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "trace.jsonl"
        self.rows = FIXTURE.fixture()

    def test_types(self) -> None:
        """Reject booleans, fractional counts and negative inventories."""
        for index, key, value in ((0, "services_invoked", False),
                                  (0, "service_definitions_ignored", -1),
                                  (-1, "api_service_calls", 0.0),
                                  (-1, "samples", 13.0)):
            rows = FIXTURE.fixture()
            rows[index][key] = value
            with self.assertRaises(ValueError):
                MODEL.validate(rows)

    def test_uptime(self) -> None:
        """Constant uptime cannot represent a valid minute-long session."""
        for row in self.rows[1:-1]:
            row["values"]["Uptime"] = 1234
        with self.assertRaises(ValueError):
            MODEL.validate(self.rows)

    def test_precision(self) -> None:
        """Do not claim continuity beyond exact float32 integer range."""
        for row in self.rows[1:-1]:
            row["values"]["RGB Late Frame Confirmations"] = 2**24
        with self.assertRaises(ValueError):
            MODEL.validate(self.rows)

    def test_json(self) -> None:
        """Both entrypoints reject duplicate keys and ignored overflow."""
        for raw in (b'{"kind":"meta","kind":"sample"}\n',
                    b'{"extra":1e999}\n', b'{"extra":NaN}\n'):
            self.path.write_bytes(raw)
            for model in (MODEL, CROSS):
                with self.assertRaises(ValueError):
                    model.parse_capture(self.path)
        raw = ("\n".join(map(json.dumps, self.rows)) + "\n").encode()
        self.path.write_bytes(raw)
        self.assertEqual(CROSS.parse_capture(self.path), (raw, self.rows))

    def test_bounds(self) -> None:
        """Reject special files, symlinks and oversized captures."""
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            MODEL.read_snapshot(self.path)
        self.path.unlink()
        self.path.write_bytes(b"12345")
        alias = self.path.with_name("alias")
        alias.symlink_to(self.path)
        with self.assertRaises(ValueError):
            MODEL.read_snapshot(alias)
        with patch.object(MODEL, "MAX_BYTES", 4):
            with self.assertRaises(ValueError):
                MODEL.read_snapshot(self.path)

    def test_mutation(self) -> None:
        """Reject simulated metadata change on an open file."""
        self.path.write_bytes(b"sample")
        before = self.path.stat()
        after = SimpleNamespace(st_size=before.st_size,
                                st_mode=before.st_mode,
                                st_mtime_ns=before.st_mtime_ns + 1,
                                st_ctime_ns=before.st_ctime_ns)
        with patch.object(os, "fstat", side_effect=(before, after)):
            with self.assertRaises(ValueError):
                MODEL.read_snapshot(self.path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
