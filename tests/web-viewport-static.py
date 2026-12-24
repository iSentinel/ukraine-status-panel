#!/usr/bin/env python3
"""Keep the mobile viewport contract and module-aware minification permanent."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    """Verify the viewport and DOM text construction source contract."""
    source = (ROOT / "firmware/webui/usp-web-ui.src.js").read_text()
    build = (ROOT / "tools/web-ui/build.cjs").read_text()
    runtime = ROOT / "firmware/webui/usp-web-ui.js"
    required = ('const viewport=node("meta")', 'viewport.name="viewport"',
                'viewport.content="width=device-width"',
                'document.head.append(viewport)')
    if any(token not in source for token in required):
        raise AssertionError("Missing viewport source contract")
    if "innerHTML" in source or "insertAdjacentHTML" in source:
        raise AssertionError("Unexpected HTML construction")
    if "module: true" not in build:
        raise AssertionError("Missing module-aware minification")
    print(f"WEB_VIEWPORT_STATIC=PASS runtime={runtime.stat().st_size} module=1")


if __name__ == "__main__":
    main()
