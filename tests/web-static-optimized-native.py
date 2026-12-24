"""Prove Web UI static checks reject broken local fixtures under Python -O."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
INPUTS = (
    "firmware/webui/usp-web-ui.src.js",
    "firmware/webui/usp-web-ui.js",
    "firmware/webui/usp-web-ui.css",
    "tools/web-ui/build.cjs",
    "scripts/run-regression.sh",
    "scripts/test-web-forms.sh",
    "tests/web-ui-r10-browser.cjs",
    "tests/web-layout-browser.cjs",
    "tests/web-viewport-static.py",
    "tests/web-layout-static.py",
    "tests/web-ui-r10-coverage-static.py",
)


class Tests(unittest.TestCase):
    """Run source-only checks inside a disposable copy of local assets."""

    def setUp(self) -> None:
        """Copy only the explicit fixture inventory, not device settings."""
        folder = TemporaryDirectory(prefix="usp-web-static-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in INPUTS:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)

    def invoke(self, script: str, optimized: bool) -> subprocess.CompletedProcess:
        """Execute one bounded offline fixture check."""
        command = [sys.executable]
        if optimized:
            command.append("-O")
        return subprocess.run(
            [*command, str(self.root / "tests" / script)],
            cwd=self.root, capture_output=True, text=True, timeout=10,
            check=False)

    def verify_mutation(self, script: str, name: str, token: str) -> None:
        """Confirm baseline PASS and rejection after a required token is removed."""
        for optimized in (False, True):
            result = self.invoke(script, optimized)
            self.assertEqual(result.returncode, 0, result.stderr)
        path = self.root / name
        text = path.read_text()
        self.assertIn(token, text)
        path.write_text(text.replace(token, "SYNTHETIC_REMOVED_TOKEN"))
        for optimized in (False, True):
            result = self.invoke(script, optimized)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("=PASS", result.stdout)
            self.assertIn("AssertionError", result.stderr)

    def test_viewport(self) -> None:
        """Missing mobile viewport declaration must fail."""
        self.verify_mutation("web-viewport-static.py",
                             "firmware/webui/usp-web-ui.src.js",
                             'viewport.content="width=device-width"')

    def test_layout(self) -> None:
        """Missing card containment coverage must fail."""
        self.verify_mutation("web-layout-static.py",
                             "tests/web-layout-browser.cjs",
                             "card content overflow")

    def test_r10(self) -> None:
        """Missing keyboard audit registration must fail."""
        self.verify_mutation("web-ui-r10-coverage-static.py",
                             "tests/web-ui-r10-browser.cjs",
                             "checkKeyboardTraversal")


if __name__ == "__main__":
    unittest.main(verbosity=2)
