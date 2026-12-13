"""Draft guest for a single configure-only attempt, not a firmware build."""
import json
import os
import runpy
import shutil
import socket
import subprocess
from pathlib import Path


def require(ok, message):
    """Fail closed."""
    if not ok:
        raise ValueError(message)


def main():
    """Execute the exact configure command, then audit ephemeral metadata."""
    require(os.getpid()==1 and os.geteuid()==65534, "Identity")
    require(socket.if_nameindex()==[(1,"lo")], "Network")
    require(os.statvfs("/").f_flag & os.ST_RDONLY, "Root")
    review = Path("/review")
    root = Path("/work/project")
    contract = json.loads((review/"contract.json").read_text())
    env = contract["environment"]
    tools = Path(env["IDF_TOOLS_PATH"])
    tools.mkdir()
    shutil.copyfile(review/"espidf.constraints.v5.5.txt",
                    tools/"espidf.constraints.v5.5.txt")
    shutil.copytree(review/"project", root)
    require(not (root/"build").exists(), "Existing build")
    # Parent journal enforces bounded capture and a monotonic timeout.
    result = subprocess.run(contract["argv"], env=env, cwd=root)
    require(result.returncode==0, "Configure failed")
    report = runpy.run_path(str(review/"configure_audit.py"))["verify"](root,review)
    st = os.statvfs("/work")
    report["workspace_used_bytes"] = (st.f_blocks-st.f_bfree)*st.f_frsize
    report["workspace_used_inodes"] = st.f_files-st.f_ffree
    print("CONFIGURE_AUDIT_JSON "+json.dumps(report,sort_keys=True),flush=True)


if __name__ == "__main__":
    main()
