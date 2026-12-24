#!/usr/bin/env python3
"""Verify offline collector pipeline with a fake CLI and redacted status."""
import argparse
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT/"scripts/ai-quota470-collector.py"))
FAKE = runpy.run_path(str(ROOT/"tests/review470/codex-capture.py"))
KEY = bytes(range(1,33))
PUBLISHER = "PRIVATE_PUBLISHER"


def inputs():
    """A single explicitly enrolled Codex window."""
    binding = {"provider_index":0,"window_index":0,"account":"PRIVATE_ACCOUNT",
               "pool":"codex","source":"codex.app-server","window_minutes":300}
    config = {"schema":1,"publishers":{PUBLISHER:[binding]}}
    return config, API["API"]["registry"](config)[PUBLISHER]


def reject(operation):
    """Require a rejected request, not a silent acceptance."""
    try:
        operation()
    except (ValueError, OSError):
        return 1
    raise AssertionError("Unexpected approval")


def status_cases(config,bindings,packet,now):
    """Verify stale/tampered/missing status and secret redaction."""
    status = API["status"]
    valid = status(config,PUBLISHER,bindings,KEY,packet,now)
    assert valid["windows"][0]["remaining_percent"]==75
    assert valid["panel_delivery"]=="not_checked"
    assert valid["provider_authentication"]=="not_checked"
    assert valid["packet_state"]=="verified"
    assert valid["valid_until"]==packet["payload"]["issued_at"]+120
    assert valid["generated_at"]==now
    encoded=json.dumps(valid)
    for private in (PUBLISHER,"PRIVATE_ACCOUNT",KEY.hex(),packet["hmac"],"codex"):
        assert private not in encoded
    altered=deepcopy(packet); altered["hmac"]="0"*64
    cases=[(None,now,"missing"),(altered,now,"invalid_or_expired"),
           (packet,now+121,"invalid_or_expired")]
    for item,t,wanted in cases:
        result=status(config,PUBLISHER,bindings,KEY,item,t)
        assert result["packet_state"]==wanted
        assert result["valid_until"] is None
        assert "remaining_percent" not in result["windows"][0]
    return len(cases)


async def collect_case(directory,config,bindings):
    """Run one fake provider read and seal only numeric windows."""
    args=SimpleNamespace(pool="codex",codex=FAKE["fixture"](directory,"ok"),
                         timeout=3,output=directory/"signed.json",publisher=PUBLISHER)
    assert await API["collect"](args,config,bindings,KEY)==1
    assert args.output.stat().st_mode & 0o777==0o600
    packet=json.loads(args.output.read_text())
    assert API["API"]["verify"](config,packet,KEY,int(time.time()))[0]["remaining_percent"]==75
    return packet


def main():
    """No actual provider or ESP32 calls, no deployment."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    config,bindings=inputs()
    with TemporaryDirectory() as tmp:
        directory=Path(tmp)
        packet=asyncio.run(collect_case(directory,config,bindings))
        count=status_cases(config,bindings,packet,int(time.time()))
        count+=reject(lambda:API["codex_binding"](bindings,"wrong"))
        altered=deepcopy(bindings);altered[(0,0)]["source"]="claude.status-line"
        count+=reject(lambda:API["codex_binding"](altered,"codex"))
        count+=reject(lambda:API["private_output"](directory/"signed.json",{}))
        loose=directory/"loose";loose.mkdir();loose.chmod(0o755)
        count+=reject(lambda:API["private_output"](loose/"out.json",{}))
        count+=reject(lambda:API["private_output"](directory/"missing"/"out.json",{}))
    logger.info("AI_COLLECTOR_NATIVE=PASS positive=2 negative={}",count)


if __name__=="__main__":
    main()
