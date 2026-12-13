#!/usr/bin/env python3
"""Private configure-only controller; draft plan never permits a real run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import stat
import sys
import tempfile

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
HERE = Path(__file__).resolve().parent
BASE = ROOT/"artifacts"
LOCK = ROOT/".work-state/production-build.lock"
SCOPE = "ONE_PUBLIC476_V2_PRIVATE_OFFLINE_CONFIGURE_V1_ONLY"
PREFIX = "public-first-flash-476-"


def require(ok, message):
    """Fail closed under normal and optimized Python."""
    if not ok:
        raise ValueError(message)


def unique(pairs):
    """Reject duplicate JSON fields."""
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def load(path):
    """Read private metadata without accepting duplicate fields."""
    require(path.resolve()==path and path.is_file()
            and path.stat().st_size<=32*1024**2, "Metadata path")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def sha(path):
    """Read a canonical regular file and calculate SHA256."""
    require(path.resolve()==path and path.is_file(), "Input path")
    fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode),"Regular input")
        result = hashlib.file_digest(stream,"sha256").hexdigest()
        after = os.fstat(stream.fileno())
    require((before.st_size,before.st_mtime_ns,before.st_ctime_ns)==
            (after.st_size,after.st_mtime_ns,after.st_ctime_ns),"Input drift")
    return result


def artifact(name):
    """Locate a pinned private stage."""
    require(Path(name).name==name,"Artifact path")
    return BASE/(PREFIX+name)


def load_plan(pin, runner_pin):
    """Require independent plan and controller identities."""
    require(sha(HERE/"plan.json")==pin and
            sha(HERE/"controller.py")==runner_pin,"External pins")
    plan = load(HERE/"plan.json")
    require(plan["scope"]==SCOPE and plan["attempt_budget"]==1
            and plan["status"] in ("DRAFT_NOT_ADMITTED","PENDING_OWNER_APPROVAL"),
            "Plan scope")
    for name, digest in plan["bundle"].items():
        require(Path(name).name==name and sha(HERE/name)==digest,"Bundle drift")
    for name, digest in plan["pins"].items():
        rel = Path(name)
        require(not rel.is_absolute() and ".." not in rel.parts,"Pin path")
        require(sha(ROOT/rel)==digest,"Pinned input drift")
    return plan


def inputs(plan, full=False):
    """Verify all staged source/host files and optionally all SDK roots."""
    inventory = artifact(plan["sdk"])
    projection = artifact(plan["projection"])
    host = load(artifact(plan["host"])/"receipt.json")["host_files"]
    sources = load(projection/"receipt.json")["files"]
    values = tuple(v for _,v in runpy.run_path(
        str(ROOT/"scripts/audit-public-build.py"))["secret_needles"](
            Path("/root/config/secrets.yaml")))
    require(bool(values),"Private scan unavailable")
    for name, row in sources.items():
        path = projection/"tree"/name
        require(sha(path)==row["sha256"] and
                not any(v in path.read_bytes() for v in values),"Projection drift")
    for row in host.values():
        require(sha(Path(row["source"]))==row["sha256"],"Host drift")
    if full:
        fn = runpy.run_path(str(inventory/"inventory.py"))
        for name, root in fn["ROOTS"].items():
            require(fn["inventory"](root)==load(inventory/(name+".json"))["rows"],
                    "SDK drift: "+name)
    require(shutil.disk_usage(ROOT).free>=6*1024**3,"Disk floor")
    return values


def stage(jail, plan):
    """Create only reviewed files and mount targets; no project secrets."""
    inventory = artifact(plan["sdk"])
    for name in load(inventory/"receipt.json")["roots"]:
        root = load(inventory/(name+".json"))["root"]
        (jail/root.lstrip("/")).mkdir(parents=True,mode=0o755)
    for name in ("usr","work","review","dev","proc"):
        (jail/name).mkdir(mode=0o755)
    for name in ("bin","sbin","lib","lib64"):
        (jail/name).symlink_to(os.readlink("/"+name))
    host = load(artifact(plan["host"])/"receipt.json")["host_files"]
    for name,row in host.items():
        copy(Path(row["source"]),jail/name.lstrip("/"),row["sha256"],row["mode"])
    projection = artifact(plan["projection"])
    for name,row in load(projection/"receipt.json")["files"].items():
        copy(projection/"tree"/name,jail/"review/project"/name,row["sha256"],0o644)
    for name in ("urandom","null"):
        (jail/"dev"/name).touch()
    for name in plan["guest_files"]:
        target = "guest.py" if name=="actual_guest.py" else name
        copy(HERE/name,jail/"review"/target,plan["bundle"][name],
             0o755 if name=="python-dispatch" else 0o644)


def copy(src, dst, digest, mode):
    """Copy and verify exact bytes."""
    require(sha(src)==digest and not dst.exists(),"Stage input")
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dst)
    dst.chmod(mode)
    require(sha(dst)==digest,"Stage drift")


def approved(plan, pin, runner_pin):
    """Reject draft status and require a separate exact authorization."""
    require(plan["status"]=="PENDING_OWNER_APPROVAL","Draft run disabled")
    path = HERE/"OWNER_APPROVAL.json"
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid()
            and stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==1,"Approval mode")
    require(load(path)=={"schema":"usp476-configure-approval-v1","scope":SCOPE,
                        "plan_sha256":pin,"runner_sha256":runner_pin,
                        "attempt_budget":1},"Approval identity")


def run(plan, pin, runner_pin):
    """One admitted attempt, using existing durable journal primitives."""
    approved(plan,pin,runner_pin)
    values = inputs(plan,full=True)
    sys.path.insert(0,str(ROOT/"scripts"))
    import codegen478_runner as runner
    import entrypoint_recovery_io as io
    attempt = HERE/"attempt"
    attempt.mkdir(mode=0o700)
    io.sync_dir(HERE)
    with tempfile.TemporaryDirectory(prefix="usp476-actual-configure-") as temp:
        jail = Path(temp)/"jail"
        jail.mkdir(mode=0o755)
        stage(jail,plan)
        command = ("/usr/bin/python3","-I","-B",str(HERE/"parent_guard.py"),
                   str(os.getpid()),str(HERE/"launch.sh"),str(jail))
        def preflight():
            load_plan(pin,runner_pin)
            approved(plan,pin,runner_pin)
            require(inputs(plan)==values,"Private values drift")
        journal = runner.Attempt(attempt,LOCK,pin)
        status = journal.run(command,{"PATH":"/usr/bin:/bin","LC_ALL":"C"},
                             preflight,plan["timeout_seconds"],plan["log_bytes"])
    require(status=="EXIT_OK","Configure failed; no retry")
    require(inputs(plan,full=True)==values,"Postflight drift")
    raw = (attempt/"raw.log").read_bytes()
    require(not any(v in raw for v in values),"Private log match")
    rows = [json.loads(line.removeprefix("CONFIGURE_AUDIT_JSON ")) for line in raw.decode().splitlines()
            if line.startswith("CONFIGURE_AUDIT_JSON ")]
    require(len(rows)==1 and rows[0]["status"]=="PASS","Missing audit")
    io.publish(attempt/"AUDIT_RESULT",None,
               ((json.dumps(rows[0],sort_keys=True)+"\n").encode(),0o600))
    logger.info("CONFIGURE_ONLY_AUDIT_PASS")


def main():
    """Check-only by default; draft execution is explicitly denied."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-sha256",required=True)
    parser.add_argument("--runner-sha256",required=True)
    parser.add_argument("--run",action="store_true")
    args = parser.parse_args()
    try:
        plan = load_plan(args.plan_sha256,args.runner_sha256)
        if args.run:
            run(plan,args.plan_sha256,args.runner_sha256)
        else:
            inputs(plan)
            logger.info("CONFIGURE_DRAFT_CHECK_PASS")
    except (ValueError,OSError,KeyError,TypeError) as exc:
        logger.error("Configure admission blocked: {}",type(exc).__name__)
        return 2
    return 0


if __name__=="__main__":
    raise SystemExit(main())
