"""Native prepare and injection fixture for public and private requirements."""
import os
import socket
import subprocess
from pathlib import Path
import yaml

def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def check_fixture(kind):
    root = Path("/work") / kind
    (root/"main").mkdir(parents=True)
    (root/"build").mkdir()
    (root/"main/CMakeLists.txt").write_text("idf_component_register()\n")
    extra = "    require: public\n" if kind == "public" else ""
    (root/"main/idf_component.yml").write_text("dependencies:\n  bblanchon/arduinojson:\n    version: 7.4.3\n"+extra)
    (root/"build/local.yml").write_text('components:\n  - name: "main"\n    path: "'+str(root/"main")+'"\n')
    req = root/"build/requirements.cmake"
    req.write_text("".join('__component_set_property(___idf_'+n+' __COMPONENT_SOURCE "'+s+'")\n__component_set_property(___idf_'+n+' REQUIRES "")\n__component_set_property(___idf_'+n+' PRIV_REQUIRES "")\n' for n,s in [("main","project_components"),("bblanchon__arduinojson","project_managed_components")]))
    q = subprocess.run(["/root/.cache/esphome/idf/tools/cmake/3.30.2/bin/cmake","-DROOT="+str(root),"-P","/review/inject.cmake"],capture_output=True,text=True,timeout=60)
    print("CMAKE",kind,q.returncode,q.stdout[-1500:],q.stderr[-1500:],flush=True)
    require(q.returncode==0 and q.stdout.count("OFFLINE_DISPATCH_ACTIVE")==2,"Dispatch")
    text = req.read_text()
    prop = "REQUIRES" if kind=="public" else "PRIV_REQUIRES"
    other = "PRIV_REQUIRES" if kind=="public" else "REQUIRES"
    require('__component_set_property(___idf_main '+prop+' "bblanchon__arduinojson")' in text,"Requirement")
    require('__component_set_property(___idf_main MANAGED_'+prop+' "bblanchon__arduinojson")' in text,"Managed requirement")
    require('__component_set_property(___idf_main '+other+' "")' in text,"Other scope")
    lock = yaml.safe_load((root/"dependencies.lock").read_text())
    dep = lock["dependencies"]["bblanchon/arduinojson"]
    require(dep["version"]=="7.4.3" and dep["component_hash"]=="5e6aff2bc5bc988b36c8e90c01e637495ee895ad3af93911860c21ec6da79b6a","Lock")
    require(not (root/"build/components_with_manifests_list.temp").exists(),"Consumed list")
    print("INJECT_REQUIREMENTS_PASS",kind,flush=True)

def main():
    require(os.getpid()==1 and os.geteuid()==65534,"Identity")
    require(socket.if_nameindex()==[(1,"lo")],"Network")
    check_fixture("private")
    check_fixture("public")
    print("INJECT_REQUIREMENTS_BOTH_PASS",flush=True)

if __name__=="__main__":
    main()
