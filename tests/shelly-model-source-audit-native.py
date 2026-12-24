#!/usr/bin/env python3
"""Offline contracts for Shelly source coverage audit."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


def load_module():
    """Import the checker without inspecting any live device."""
    path = Path(__file__).with_name("shelly-model-source-audit.py")
    spec = spec_from_file_location("shelly_model_audit", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_model_gap(module):
    """Require explicit non-acceptance for unimplemented triphase APIs."""
    source = '"/rpc/EM1.GetStatus?id="'
    report = module.audit_source(source)
    assert report["status"] == "CURRENT_SOURCE_EM1_ONLY"
    assert not report["em_get_status_found"]
    assert report["pro3em_triphase_acceptance"] == "NOT_PERFORMED"
    future = source + '"/rpc/EM.GetStatus?id="'
    report = module.audit_source(future)
    assert report["status"] == "REVIEW_REQUIRED"
    assert report["em_get_status_found"]
    assert not report["triphase_voltage_field_support_found"]


def main():
    """Verify the audit cannot mistake endpoint presence for acceptance."""
    module = load_module()
    check_model_gap(module)
    logger.info("SHELLY_MODEL_SOURCE_AUDIT_NATIVE=PASS nonacceptance")


if __name__ == "__main__":
    main()
