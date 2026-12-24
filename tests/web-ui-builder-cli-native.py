"""Qualify Web UI build/check CLI using isolated local synthetic files."""

from pathlib import Path
import importlib.util
import os
from unittest.mock import patch
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "scripts/build-web-ui.py"
FIXTURE = "globalThis.__uspSynthetic = 1 + 2;\n"


SPEC = importlib.util.spec_from_file_location("web_builder", BUILDER)
MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)


class CaptureTests(unittest.TestCase):
    """Exercise bounded capture with local synthetic child processes."""

    def run_child(self, code: str, timeout: float = 5) -> bytes:
        """Run a Python child instead of the trusted Node executable."""
        return MODEL.capture_minifier(
            [sys.executable, "-c", code], b"input", timeout)

    def test_input_and_stderr(self) -> None:
        """Input arrives intact and stderr never enters output."""
        self.assertEqual(self.run_child(
            "import sys; sys.stderr.write('CANARY'); "
            "sys.stdout.buffer.write(sys.stdin.buffer.read())"), b"input")

    def test_output_limit(self) -> None:
        """Overflow fails while output is still being produced."""
        with self.assertRaises(ValueError):
            self.run_child("import sys; sys.stdout.buffer.write(b'x' * 1100000)")

    def test_timeout(self) -> None:
        """A child that does not finish is terminated."""
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_child("import time; time.sleep(30)", timeout=0.2)

    def test_exact_output_limit(self) -> None:
        """Accept exact cap and reject a single additional byte."""
        limit = MODEL.MAX_ASSET_BYTES
        for size in (limit, limit + 1):
            with self.subTest(size=size):
                code = f"import sys; sys.stdout.buffer.write(b'x' * {size})"
                if size == limit:
                    self.assertEqual(len(self.run_child(code)), limit)
                else:
                    with self.assertRaises(ValueError):
                        self.run_child(code)

    def test_eof_before_exit(self) -> None:
        """A closed stdout pipe is not proof of child completion."""
        code = "import os,time; os.close(1); time.sleep(30)"
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_child(code, timeout=0.2)

    def test_invalid_capture_bounds(self) -> None:
        """Reject oversized input and invalid timeout before spawning."""
        command = [sys.executable, "-c", "raise SystemExit(99)"]
        for data, timeout in ((b"", 1), (b"x" * (MODEL.MAX_ASSET_BYTES + 1), 1),
                              (b"x", 0), (b"x", 46)):
            with self.subTest(size=len(data), timeout=timeout):
                with self.assertRaises(ValueError):
                    MODEL.capture_minifier(command, data, timeout)

    def test_nonzero(self) -> None:
        """A nonzero exit never publishes partial output."""
        with self.assertRaises(ValueError):
            self.run_child("print('partial'); raise SystemExit(1)")


class PublicationTests(unittest.TestCase):
    """Verify local resource publication without using production paths."""

    def setUp(self) -> None:
        """Create an isolated source and target for every test."""
        folder = TemporaryDirectory(prefix="usp-publication-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "source.js"
        self.output = self.root / "runtime.js"
        self.source.write_text("source")
        self.output.write_text("old")
        self.output.chmod(0o640)

    def test_replace_and_create(self) -> None:
        """Replace existing mode-preserving output and create private output."""
        MODEL.publish_asset(self.output, self.source, "new",
                            MODEL.output_state(self.output))
        self.assertEqual(self.output.read_text(), "new")
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o640)
        self.output.unlink()
        MODEL.publish_asset(self.output, self.source, "fresh", None)
        self.assertEqual(self.output.read_text(), "fresh")
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)

    def test_special_outputs(self) -> None:
        """Reject symlink, FIFO and hard-link targets without touching source."""
        self.output.unlink()
        self.output.symlink_to(self.source)
        with self.assertRaises(ValueError):
            MODEL.output_state(self.output)
        self.output.unlink()
        os.mkfifo(self.output)
        with self.assertRaises(ValueError):
            MODEL.output_state(self.output)
        self.output.unlink()
        os.link(self.source, self.output)
        with self.assertRaises(ValueError):
            MODEL.output_state(self.output)
        self.assertEqual(self.source.read_text(), "source")

    def test_same_source(self) -> None:
        """Never publish over the source file itself."""
        with self.assertRaises(ValueError):
            MODEL.publish_asset(self.source, self.source, "new",
                                MODEL.output_state(self.source))
        self.assertEqual(self.source.read_text(), "source")

    def test_changed_target(self) -> None:
        """Refuse a target changed since the pre-generation snapshot."""
        prior = MODEL.output_state(self.output)
        self.output.write_text("concurrent")
        with self.assertRaises(ValueError):
            MODEL.publish_asset(self.output, self.source, "new", prior)
        self.assertEqual(self.output.read_text(), "concurrent")
        self.assertEqual(list(self.root.glob(".usp-web-ui-*")), [])

    def test_replace_failure(self) -> None:
        """A failed rename preserves existing output and removes staging."""
        prior = MODEL.output_state(self.output)
        with patch.object(MODEL.os, "replace", side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                MODEL.publish_asset(self.output, self.source, "new", prior)
        self.assertEqual(self.output.read_text(), "old")
        self.assertEqual(list(self.root.glob(".usp-web-ui-*")), [])


    def test_file_sync_failure(self) -> None:
        """A pre-publication sync failure preserves the original output."""
        prior = MODEL.output_state(self.output)
        with patch.object(MODEL.os, "fsync", side_effect=OSError("fixture")):
            with self.assertRaises(OSError) as caught:
                MODEL.publish_asset(self.output, self.source, "new", prior)
        self.assertNotIsInstance(caught.exception, MODEL.PublicationUncertain)
        self.assertEqual(self.output.read_text(), "old")
        self.assertEqual(list(self.root.glob(".usp-web-ui-*")), [])

    def test_directory_sync_failure(self) -> None:
        """An unsuccessful final sync reports uncertainty, never rollback."""
        for existing in (True, False):
            with self.subTest(existing=existing):
                if not existing:
                    self.output.unlink()
                prior = MODEL.output_state(self.output)
                with patch.object(MODEL, "sync_directory",
                                  side_effect=OSError("fixture")):
                    with self.assertRaises(MODEL.PublicationUncertain):
                        MODEL.publish_asset(self.output, self.source, "new", prior)
                self.assertEqual(self.output.read_text(), "new")
                self.assertEqual(list(self.root.glob(".usp-web-ui-*")), [])


class Tests(unittest.TestCase):
    """Exercise real local Terser without changing embedded assets."""

    def setUp(self) -> None:
        """Prepare a temporary source and deliberately stale output."""
        folder = TemporaryDirectory(prefix="usp-builder-cli-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "source.js"
        self.output = self.root / "runtime.js"
        self.source.write_text(FIXTURE, encoding="utf-8")
        self.output.write_text("stale", encoding="utf-8")

    def invoke(self, check: bool = True) -> subprocess.CompletedProcess:
        """Run the existing CLI with a finite timeout and local files."""
        command = [sys.executable, str(BUILDER), "--source", str(self.source),
                   "--output", str(self.output)]
        if check:
            command.append("--check")
        return subprocess.run(command, capture_output=True, text=True,
                              timeout=60, check=False)

    def reject(self) -> None:
        """Require failure and preserve the existing output or its absence."""
        before = self.output.read_bytes() if self.output.exists() else None
        result = self.invoke()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("WEB_UI_BUILD=PASS", result.stdout)
        self.assertNotIn("PRIVATE_SYNTHETIC_CANARY", result.stdout + result.stderr)
        after = self.output.read_bytes() if self.output.exists() else None
        self.assertEqual(before, after)

    def test_missing_source(self) -> None:
        """Missing source must not produce or replace output."""
        self.source.unlink()
        self.reject()

    def test_stale_output(self) -> None:
        """Check mode must not regenerate a stale asset."""
        self.reject()

    def test_missing_output(self) -> None:
        """Check mode must not create missing output."""
        self.output.unlink()
        self.reject()

    def test_symlink_source(self) -> None:
        """Reject a final-component symbolic link."""
        target = self.root / "actual.js"
        self.source.rename(target)
        self.source.symlink_to(target)
        self.reject()

    def test_malformed_js(self) -> None:
        """Reject invalid syntax without printing source text."""
        self.source.write_text("const PRIVATE_SYNTHETIC_CANARY = ;")
        self.reject()

    def test_scratch_build_check(self) -> None:
        """Generate only in scratch and verify deterministic check mode."""
        result = self.invoke(check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        before = self.output.read_bytes()
        self.assertNotEqual(before, b"stale")
        self.assertEqual(self.source.read_text(), FIXTURE)
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("WEB_UI_BUILD=PASS", result.stdout)
        self.assertEqual(self.output.read_bytes(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
