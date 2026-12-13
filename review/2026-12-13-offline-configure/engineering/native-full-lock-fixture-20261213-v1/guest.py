"""Serialize a complete modeled native lock without configuring the project."""
import json
import os
import runpy
import shutil
import socket
from pathlib import Path

from idf_component_tools.debugger import KCONFIG_CONTEXT, SdkconfigContext
from idf_component_tools.manager import ManifestManager
from idf_component_tools.utils import ProjectRequirements
from idf_component_tools.lock.manager import LockManager
from idf_component_manager.version_solver.version_solver import VersionSolver


def require(ok, message):
    """Fail explicitly."""
    if not ok:
        raise RuntimeError(message)


def solve(root):
    """Use the native solver, pinned local mirror and explicit Kconfig model."""
    shutil.copytree("/review/project", root)
    ctx = SdkconfigContext()
    ctx.sdkconfig.update({key: False for key in (
        "LV_USE_FREETYPE", "LV_USE_LIBJPEG_TURBO", "LV_USE_LIBPNG",
        "LV_USE_LZ4", "LV_USE_LZ4_INTERNAL")})
    token = KCONFIG_CONTEXT.set(ctx)
    try:
        req = ProjectRequirements([ManifestManager(root/"src", "src").load()])
        solution = VersionSolver(req).solve()
        require(not ctx.missed_keys, "Missing Kconfig")
        lock = root/"dependencies.lock"
        manager = LockManager(lock)
        require(manager.dump(solution), "First dump")
        raw = lock.read_bytes()
        require(not manager.dump(manager.load()), "Non-idempotent dump")
        require(raw == lock.read_bytes(), "Lock bytes drift")
        import yaml
        doc = yaml.safe_load(raw)
        require(doc["manifest_hash"] == req.manifest_hash, "Native manifest hash")
        print("LOCK_JSON "+json.dumps(doc,sort_keys=True),flush=True)
        auditor = runpy.run_path("/review/audit.py")
        pins = json.loads(Path("/review/service-pins.json").read_text())
        try:
            auditor["verify"](lock,pins,root,req.manifest_hash)
        except ValueError as exc:
            print("MODEL_AUDIT_MISMATCH "+str(exc),flush=True)
        else:
            print("MODEL_AUDIT_PASS",flush=True)
        return doc
    finally:
        KCONFIG_CONTEXT.reset(token)


def main():
    """Check deterministic lock schema in two disposable locations."""
    require(os.getpid()==1 and os.geteuid()==65534,"Identity")
    require(socket.if_nameindex()==[(1,"lo")],"Network")
    require(os.statvfs("/").f_flag & os.ST_RDONLY,"Root")
    runpy.run_path("/review/dispatcher.py")["policy"]()
    first = solve(Path("/work/project"))
    second = solve(Path("/work/relocated"))
    require(first["manifest_hash"]==second["manifest_hash"],"Location-dependent manifest")
    for row in (first,second):
        row["dependencies"]["improv/Improv"]["source"]["path"]="LOCAL"
    require(first==second,"Nonportable lock fields")
    print("NATIVE_LOCK_SERIALIZATION_PASS",flush=True)


if __name__=="__main__":
    main()
