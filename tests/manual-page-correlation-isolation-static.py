#!/usr/bin/env python3
"""Guard manual LCD markers and correlation against any device API actions."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    "tests/manual-page-marker.py",
    "tests/manual-page-correlation.py",
)
BANNED = (
    "import aioesphomeapi", "from aioesphomeapi",
    "execute_service(", "client.connect(", "ESPHomeOTA",
    "urllib.request", "requests.get(", "requests.post(",
    "subprocess.run(", "os.system(", "socket.connect(",
)


def main():
    """Check both human-only tools cannot directly contact the panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    for name in SOURCES:
        path = ROOT / name
        text = path.read_text()
        for token in BANNED:
            if token in text:
                raise AssertionError(f"Unsafe {token} in {name}")
        if "os.O_EXCL" not in text:
            raise AssertionError(f"Missing exclusive evidence file in {name}")
    logger.info("MANUAL_PAGE_SOURCE_ISOLATION=PASS sources={} "
                "real_owner_markers_created=0", len(SOURCES))


if __name__ == "__main__":
    main()
