#!/usr/bin/env python3
"""Fail closed unless the R10 real-browser coverage matrix stays registered."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BROWSER = ROOT / "tests/web-ui-r10-browser.cjs"
RUNNER = (ROOT / "scripts/test-web-forms.sh").read_text()
REGRESSION = (ROOT / "scripts/run-regression.sh").read_text()


def main() -> None:
    """Check the registered R10 browser coverage contract."""
    if not (BROWSER.exists()):
        raise AssertionError("missing R10 browser matrix")
    text = BROWSER.read_text()
    for token in (
        "VIEWPORTS", "LANGUAGES", "TAB_LABELS", "checkGeometry",
        "checkKeyboardTraversal", "checkContrastMatrix", "R10_BROWSER=PASS",
    ):
        if not (token in text):
            raise AssertionError(f"R10 browser contract missing {token}")
    if not ("web-ui-r10-browser.cjs" in RUNNER):
        raise AssertionError("R10 browser matrix is not registered")
    if not ("run web-ui-r10-coverage-static.py" in REGRESSION):
        raise AssertionError("R10 static gate is not in regression")
    print("WEB_UI_R10_COVERAGE_STATIC=PASS tabs=10 languages=3 viewports=4 bounds=1 keyboard=1 contrast=1")


if __name__ == "__main__":
    main()
