#!/usr/bin/env python3
"""Generate ESP Web Tools manifest from the public first-flash YAML version."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


from public_release_contract import public_yaml_version


def main() -> None:
    """Generate the public Web Tools manifest for the selected YAML."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("yaml", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    manifest = {
        "name": "Ukraine Status Panel",
        "version": public_yaml_version(args.yaml),
        "new_install_prompt_erase": True,
        "new_install_improv_wait_time": 30,
        "builds": [
            {
                "chipFamily": "ESP32-S3",
                "parts": [{"path": "firmware.factory.bin", "offset": 0}],
            }
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError):
        raise SystemExit("Invalid or unreadable public manifest input") from None
