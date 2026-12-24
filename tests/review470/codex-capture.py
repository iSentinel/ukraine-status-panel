#!/usr/bin/env python3
"""Exercise the local stdio protocol using a deliberately isolated fake CLI."""
import argparse
import asyncio
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT / "scripts/ai-quota470-codex-capture.py"))
FAKE = '''#!/usr/bin/env python3
import json, sys, time
assert sys.argv[1:] == ["app-server","--listen","stdio://"]
def read():
    return json.loads(sys.stdin.readline())
def send(data):
    print(json.dumps(data), flush=True)
init=read()
assert init["method"]=="initialize" and init["id"]==1
send({"id":1,"result":{}})
assert read()=={"method":"initialized"}
assert read()=={"id":2,"method":"account/rateLimits/read"}
mode=MODE
window={"usedPercent":25,"windowDurationMins":300,"resetsAt":int(time.time())+900}
result={"rateLimitsByLimitId":{"codex":{"primary":window,"secondary":None}}}
if mode=="ok":
    send({"method":"account/rateLimits/updated","params":{}})
    send({"id":2,"result":result})
elif mode=="error": send({"id":2,"error":{"message":"PRIVATE_ERROR"}})
elif mode=="wrong": send({"id":9,"result":result})
elif mode=="callback": send({"method":"account/chatgptAuthTokens/refresh","id":9})
elif mode=="duplicate": print('{"id":2,"id":2,"result":{}}',flush=True)
elif mode=="nan": print('{"id":2,"result":{"x":NaN}}',flush=True)
elif mode=="oversize": print("x"*140000,flush=True)
elif mode=="flood":
    for _ in range(64): send({"method":"event"})
elif mode=="timeout": time.sleep(10)
elif mode=="missing": send({"id":2,"result":{}})
elif mode=="pool": send({"id":2,"result":{"rateLimitsByLimitId":{"other":{"primary":window}}}})
'''


def fixture(directory, mode):
    """Create a private executable with one deterministic outcome."""
    path = directory / (mode + ".py")
    path.write_text(FAKE.replace("MODE", repr(mode)))
    path.chmod(0o700)
    return path


async def cases(directory):
    """Verify exact protocol, projection, timeout and rejection behavior."""
    rows = await API["capture"](fixture(directory,"ok"), "codex", 3)
    assert len(rows)==1 and rows[0]["remaining_percent"]==75
    assert rows[0]["window_minutes"]==300 and rows[0]["provider_index"]==0
    modes = ("error","wrong","callback","duplicate","nan","oversize",
             "flood","timeout","missing","pool","eof")
    for mode in modes:
        try:
            await API["capture"](fixture(directory,mode),"codex",1)
        except (ValueError, RuntimeError, OSError, asyncio.TimeoutError):
            pass
        else:
            raise AssertionError(mode)
    return len(modes)


def cli(directory):
    """Verify explicit opt-in, exclusive output and private permissions."""
    exe = fixture(directory,"ok")
    path = directory/"quota.json"
    cmd = [sys.executable,str(ROOT/"scripts/ai-quota470-codex-capture.py"),
           "--codex",str(exe),"--pool","codex","--output",str(path)]
    def run(args):
        return subprocess.run(args,capture_output=True,timeout=10)
    assert run(cmd).returncode!=0 and not path.exists()
    assert run(cmd+["--read-provider"]).returncode==0
    assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text())[0]["remaining_percent"]==75
    assert run(cmd+["--read-provider"]).returncode!=0


def main():
    """No real CLI, provider, credentials, or panel access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory() as tmp:
        d=Path(tmp)
        count=asyncio.run(cases(d))
        cli(d)
    logger.info("CODEX_CAPTURE_NATIVE=PASS rpc_negative={} cli_negative=2 positive=2",count)


if __name__ == "__main__":
    main()
