#!/usr/bin/env python3
"""Negative mutations of QR426 private production profile separation."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger

SCRIPT = Path(__file__).with_name("qr426-production-projection-static.py")


def validator():
    """Load source-specific production projection check without device I/O."""
    spec = spec_from_file_location("qr426_prod_validation", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mutate(source, output, wrapper):
    """Inject changed versions, exposed actions and wrong profile references."""
    yield source.replace("usp_qa_dashboard_alert_cache_dump", "usp_qa_other", 1), output, wrapper
    yield source.replace("  actions:\n", "  services:\n", 1), output, wrapper
    yield source.replace("  encryption:\n", "  encryption_disabled:\n", 1), output, wrapper
    yield source, output.replace("api:\n", "api:\n  actions:\n    - action: unsafe\n      then: []\n", 1), wrapper
    yield source, output.replace("api:\n", "api:\n  reboot_timeout: 20s\n", 1), wrapper
    yield source, output.replace("!secret api_encryption_key", "legacy_plain_key", 1), wrapper
    yield source, output.replace("# Generated ordinary private profile", "# Untrusted profile", 1), wrapper
    yield source, output, wrapper.replace('"0.115.426-dev"', '"0.115.415-dev"', 1)
    yield source, output, wrapper.replace("production-source-0.115.426-dev", "source-0.115.426-dev", 1)
    yield source, output, wrapper.replace("usp-map-localize-prod-0-115-426", "usp-map-localize-0-115-425", 1)


def main():
    """Require ten unsafe projection mutations to be rejected."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = validator()
    source, output, wrapper = module.check_files()
    rejected = 0
    for candidate in mutate(source, output, wrapper):
        assert candidate != (source, output, wrapper)
        try:
            module.check(*candidate)
        except (AssertionError, ValueError, KeyError):
            rejected += 1
        else:
            raise AssertionError("Unsafe QR426 production projection accepted")
    assert rejected == 10
    logger.info("QR426_PRODUCTION_PROJECTION_NEGATIVE=PASS cases={}", rejected)


if __name__ == "__main__":
    main()
