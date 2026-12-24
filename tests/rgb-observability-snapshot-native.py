"""Check snapshot-bound cadence reports with synthetic inputs."""

from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent


def load(name: str) -> object:
    """Import one offline utility without executing its CLI."""
    spec = spec_from_file_location(name, ROOT / (name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODEL = load("lcd-rgb-transition-observability")
FIXTURE = load("lcd-rgb-transition-observability-native")


class Tests(unittest.TestCase):
    """Verify exact byte binding and exclusive report publication."""

    def setUp(self) -> None:
        """Create an isolated YAML and synthetic telemetry trace."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.trace = self.root / "synthetic.jsonl"
        self.yaml = self.root / "synthetic.yaml"
        FIXTURE.write_trace(self.trace, [0, 1, 0])
        self.yaml.write_text('sensor:\n  - platform: template\n'
                             '    name: "LCD Logical Page Index"\n'
                             '    update_interval: 10s\n')

    def test_snapshot_binding(self) -> None:
        """Replacing original paths after reads cannot change the digests."""
        trace_raw = self.trace.read_bytes()
        yaml_raw = self.yaml.read_bytes()
        original = MODEL.source_snapshot

        def replace(path: Path) -> bytes:
            """Simulate replacements after both inputs have been captured."""
            raw = original(path)
            self.trace.write_bytes(b"changed")
            self.yaml.write_bytes(b"changed")
            return raw

        with patch.object(MODEL, "source_snapshot", side_effect=replace):
            result = MODEL.inspect_trace(self.trace, self.yaml, FIXTURE.VERSION)
        self.assertEqual(result["source_yaml_sha256"], sha256(yaml_raw).hexdigest())
        self.assertEqual(result["trace_sha256"], sha256(trace_raw).hexdigest())
        self.assertEqual(result["minimum_manual_page_dwell_seconds"], 20)
        self.assertFalse(result["human_visual_acceptance"])

    def test_source_bounds(self) -> None:
        """Reject unsafe or oversized YAML before decoding."""
        link = self.root / "linked"
        link.symlink_to(self.yaml)
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        huge = self.root / "huge"
        huge.write_bytes(b"x" * 1000001)
        for path in (link, fifo, huge):
            with self.assertRaises(ValueError):
                MODEL.source_period(path)

    def test_private_output(self) -> None:
        """Ensure private exclusive report creation."""
        path = self.root / "report.json"
        prior = os.umask(0o022)
        try:
            MODEL.publish_report(path, {"synthetic": True})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            original = path.read_bytes()
            with self.assertRaises(FileExistsError):
                MODEL.publish_report(path, {})
            self.assertEqual(path.read_bytes(), original)
        finally:
            os.umask(prior)


if __name__ == "__main__":
    unittest.main(verbosity=2)
