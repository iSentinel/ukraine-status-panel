#!/usr/bin/env python3
"""Fail-closed exact QR426 production API projection contract."""

import argparse
import importlib.util
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/ukraine-status-panel-map-localize-cache-source-0.115.426-dev.yaml"
PROD = ROOT / "firmware/ukraine-status-panel-map-localize-cache-production-source-0.115.426-dev.yaml"
WRAPPER = ROOT / "firmware/ukraine-status-panel-map-localize-cache-production-0.115.426-dev.yaml"
OUT = ROOT / "artifacts/0.115.426-dev-map-localize-cache-20261114/production-profile-qualification"
GENER = ROOT / "scripts/generate-private-production.py"
SOURCE_SHA = "87023a3e8d9f39ddadd84de7f5737249bdd8678ba2fd620435a92594d4ca5aa6"


def generator():
    """Import only the project's existing audited generator."""
    spec = importlib.util.spec_from_file_location("qr426_production_generator", GENER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    """Hash a local regular file, not linked source bytes."""
    assert path.is_file() and not path.is_symlink()
    return sha256(path.read_bytes()).hexdigest()


def check(source, output, wrapper):
    """Require exact zero-action projection from engineering QR426."""
    module = generator()
    names = module.action_names(source)
    assert len(names) == len(set(names)) == 93
    assert "usp_qa_dashboard_alert_cache_dump" in names
    assert sum(name.startswith("usp_qa_") for name in names) == 73
    assert sum(not name.startswith("usp_qa_") for name in names) == 20
    assert output == module.generate(source)
    assert not module.action_names(output)
    assert output.count("api:\n") == 1
    assert "  encryption:\n    key: !secret api_encryption_key" in output
    expected_version = PROD.name.split("production-source-", 1)[1].removesuffix(".yaml")
    assert f'  firmware_version: "{expected_version}"' in wrapper
    assert "ukraine-status-panel-map-localize-cache-production-source-0.115.426-dev.yaml" in wrapper
    assert "build/usp-map-localize-prod-0-115-426" in wrapper
    return True


def check_files():
    """Validate current version and stored provenance, not stale .415."""
    source = SOURCE.read_text(encoding="utf-8")
    production = PROD.read_text(encoding="utf-8")
    wrapper = WRAPPER.read_text(encoding="utf-8")
    assert digest(SOURCE) == SOURCE_SHA
    assert check(source, production, wrapper)
    report = json.loads((OUT / "source-only-projection.json").read_text())
    assert report["status"] == "PASS_EXACT_426_PROJECTION_SOURCE_ONLY"
    assert report["parent_source_sha256"] == digest(SOURCE)
    assert report["generated_source_sha256"] == digest(PROD)
    assert report["wrapper_sha256"] == digest(WRAPPER)
    assert report["qa_actions"] == 73
    assert report["other_actions"] == 20
    assert report["ordinary_actions"] == 0
    assert report["flashed"] is False
    return source, production, wrapper


def main():
    """Run the source-only zero-action production contract."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_files()
    logger.info("QR426_PRODUCTION_PROJECTION_STATIC=PASS source426 "
                "QA73 operational20 ordinary0 noOTA=1")


if __name__ == "__main__":
    main()
