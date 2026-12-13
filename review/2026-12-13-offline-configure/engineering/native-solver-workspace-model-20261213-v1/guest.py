"""Native solver model and bounded workspace fixture; no configure."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import zipfile

from idf_component_tools.debugger import KCONFIG_CONTEXT, SdkconfigContext
from idf_component_tools.manager import ManifestManager
from idf_component_tools.registry import service_details
from idf_component_tools.registry.multi_storage_client import MultiStorageClient
from idf_component_tools.utils import ProjectRequirements
from idf_component_manager.version_solver.version_solver import VersionSolver

CACHE = Path("/root/.cache/esphome/idf")
MIRROR = CACHE / "component_mirror"
ALLOWED = {"bblanchon/arduinojson":"7.4.3", "espressif/mdns":"1.15.0",
           "lvgl/lvgl":"9.6.0"}
KEYS = ("LV_USE_FREETYPE", "LV_USE_LIBJPEG_TURBO", "LV_USE_LIBPNG",
        "LV_USE_LZ4")
REQUESTS = []


def require(ok, message):
    """Fail explicitly."""
    if not ok:
        raise RuntimeError(message)


class LocalOnly(MultiStorageClient):
    """Use only pinned local storage, even if WebServiceSource sets registry_url."""
    @property
    def registry_storage_client(self):
        return None

    def versions(self, component_name, spec="*"):
        REQUESTS.append(component_name)
        if component_name not in ALLOWED:
            raise ValueError("UNPLANNED_COMPONENT:" + component_name)
        return super().versions(component_name, spec)


def local_client(*args, **kwargs):
    """Reject service fallback regardless of profile settings."""
    return LocalOnly(local_storage_urls=[MIRROR.as_uri()])


def solve(root, enabled=None):
    """Run native solver with explicit modeled Kconfig values."""
    ctx = SdkconfigContext()
    ctx.sdkconfig.update({key: key == enabled for key in KEYS})
    ctx.sdkconfig["LV_USE_LZ4_INTERNAL"] = False
    token = KCONFIG_CONTEXT.set(ctx)
    try:
        manifest = ManifestManager(root / "src", "src").load()
        result = VersionSolver(ProjectRequirements([manifest])).solve()
        require(not ctx.missed_keys, "Missing Kconfig")
        return {d.name: {"version": str(d.version), "source": d.source.type,
                        "hash": d.component_hash} for d in result.dependencies}
    finally:
        KCONFIG_CONTEXT.reset(token)


def workspace(root):
    """Copy checked sources and unpack only checked archive members."""
    shutil.copytree("/review/project", root)
    plan = json.loads(Path("/review/archives.json").read_text())
    count = 0
    for name, row in plan.items():
        path = MIRROR / row["path"]
        require(hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"],
                "Archive pin")
        dest = Path("/work/managed") / name.replace("/", "__")
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                rel = Path(member.filename)
                require(not rel.is_absolute() and ".." not in rel.parts,
                        "Unsafe archive path")
                if member.is_dir():
                    continue
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                count += 1
    require(count == 6830, "Archive count")
    st = os.statvfs("/work")
    require(st.f_blocks * st.f_frsize == 512 * 1024**2, "Workspace quota")
    require(st.f_files == 32768, "Inode quota")
    script = Path("/work/exec-fixture.sh")
    script.write_text("#!/bin/sh\nprintf executable-workspace-ok")
    script.chmod(0o700)
    result = subprocess.run([str(script)], capture_output=True, check=True)
    require(result.stdout == b"executable-workspace-ok", "Exec fixture")
    print("WORKSPACE_PASS " + json.dumps({"archive_files": count,
          "used_bytes": (st.f_blocks-st.f_bfree)*st.f_frsize,
          "used_inodes": st.f_files-st.f_ffree}), flush=True)


def main():
    """Exercise baseline and conditional solver cases."""
    require(os.getpid()==1 and os.geteuid()==65534, "Guest identity")
    require(socket.if_nameindex()==[(1,"lo")], "Network boundary")
    require(os.statvfs("/").f_flag & os.ST_RDONLY, "Root writable")
    root = Path("/work/project")
    workspace(root)
    service_details.get_storage_client = local_client
    result = solve(root)
    print("BASELINE " + json.dumps(result, sort_keys=True), flush=True)
    for n, v in ALLOWED.items():
        require(result[n]["version"] == v, "Version drift")
    require(set(result) == set(ALLOWED)|{"improv/Improv","idf"} or
            set(result) == set(ALLOWED)|{"improv/Improv"}, "Unexpected graph")
    for key in KEYS:
        try:
            solve(root, key)
        except ValueError as exc:
            require(str(exc).startswith("UNPLANNED_COMPONENT:"), "Wrong rejection")
            print("REJECT", key, str(exc), flush=True)
        else:
            raise RuntimeError("Conditional package not rejected: " + key)
    print("NATIVE_SOLVER_MODEL_PASS", flush=True)


if __name__ == "__main__":
    main()
