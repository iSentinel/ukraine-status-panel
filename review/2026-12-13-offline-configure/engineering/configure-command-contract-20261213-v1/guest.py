"""Qualify the configure command boundary on a compiler-free fixture."""
import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

CACHE = Path("/root/.cache/esphome/idf")
IDF = CACHE / "frameworks/5.5.6"


def require(ok, message):
    """Reject unexpected results."""
    if not ok:
        raise RuntimeError(message)


def main():
    """Test native Python requirements and CMake dispatcher cache selection."""
    require(os.getpid()==1 and os.geteuid()==65534,"Identity")
    require(socket.if_nameindex()==[(1,"lo")],"Network")
    require(os.statvfs("/").f_flag & os.ST_RDONLY,"Root")
    contract = json.loads(Path("/review/contract.json").read_text())
    env = contract["environment"]
    tools = Path(env["IDF_TOOLS_PATH"])
    tools.mkdir()
    shutil.copyfile("/review/espidf.constraints.v5.5.txt",
                    tools/"espidf.constraints.v5.5.txt")
    check = subprocess.run(["/review/python-dispatch",str(IDF/"tools/idf_tools.py"),
                            "check-python-dependencies"],env=env,
                           capture_output=True,text=True,timeout=35)
    print("PYTHON_DEPENDENCY_CHECK",check.returncode,check.stdout[-1800:],
          check.stderr[-1800:],flush=True)
    root = Path("/work/project")
    (root/"main").mkdir(parents=True)
    (root/"build").mkdir()
    (root/"main/CMakeLists.txt").write_text("idf_component_register()\n")
    (root/"main/idf_component.yml").write_text("dependencies:\n  bblanchon/arduinojson: 7.4.3\n")
    (root/"build/local.yml").write_text('components:\n  - name: "main"\n    path: "/work/project/main"\n')
    (root/"build/requirements.cmake").write_text("".join(
        '__component_set_property(___idf_'+n+' __COMPONENT_SOURCE "'+s+'")\n'
        '__component_set_property(___idf_'+n+' REQUIRES "")\n'
        '__component_set_property(___idf_'+n+' PRIV_REQUIRES "")\n'
        for n,s in (("main","project_components"),("bblanchon__arduinojson","project_managed_components"))))
    shutil.copyfile("/review/CMakeLists.fixture.txt",root/"CMakeLists.txt")
    q = subprocess.run(contract["argv"],env=env,capture_output=True,text=True,timeout=60)
    print("CMAKE_FIXTURE",q.returncode,q.stdout[-2500:],q.stderr[-1800:],flush=True)
    require(q.returncode==0 and q.stdout.count("OFFLINE_DISPATCH_ACTIVE")==2,"CMake fixture")
    cache = (root/"build/CMakeCache.txt").read_text()
    require("PYTHON:UNINITIALIZED=/review/python-dispatch" in cache,"Python cache")
    require("CMAKE_C_COMPILER:" not in cache and "CMAKE_CXX_COMPILER:" not in cache,"Compiler")
    require((root/"build/build.ninja").is_file(),"Ninja graph")
    require('MANAGED_PRIV_REQUIRES "bblanchon__arduinojson"' in
            (root/"build/requirements.cmake").read_text(),"Injection")
    print("COMPILER_FREE_CONFIGURE_CONTRACT_PASS",flush=True)
    require(check.returncode==0,"Native dependency check")


if __name__=="__main__":
    main()
