import json,os,runpy,shutil
from pathlib import Path
from esphome.core import CORE, Library
from esphome.config import read_config
from esphome.components.esp32 import add_idf_component
from esphome.__main__ import write_cpp
import yaml

def require(ok,msg):
    if not ok:raise RuntimeError(msg)

def reject(fn):
    try:fn()
    except ValueError:return
    raise RuntimeError("Expected graph rejection")

def main():
    require(os.getpid()==1 and os.geteuid()==65534 and os.statvfs("/").f_flag & os.ST_RDONLY,"boundary")
    CORE.config_path=Path("/review/synthetic.yaml")
    cfg=read_config({},skip_external_update=True)
    require(cfg is not None,"config")
    CORE.config=cfg
    h=runpy.run_path("/review/resolver.py")
    expected=h["EXPECTED"]
    for n,v in expected.items():add_idf_component(name=n,ref=v)
    graph=CORE.data["esp32"]["components"]
    libs=[Library("improv/Improv","1.2.7")]
    check=h["check_graph"]
    require(check(libs,set(expected),graph,set())==h["SALT"],"model")
    reject(lambda:check([],set(expected),graph,set()))
    reject(lambda:check(libs+[Library("other/other","1.0")],set(expected),graph,set()))
    reject(lambda:check([Library("improv/Improv","1.2.6")],set(expected),graph,set()))
    reject(lambda:check(libs,set(),graph,set()))
    reject(lambda:check(libs,set(expected),graph,{"improv"}))
    bad={**graph,"lvgl/lvgl":{**graph["lvgl/lvgl"],"ref":"9.5.0"}}
    reject(lambda:check(libs,set(expected),bad,set()))
    bad={**graph,"lvgl/lvgl":{**graph["lvgl/lvgl"],"path":"/unexpected"}}
    reject(lambda:check(libs,set(expected),bad,set()))
    path=h["install"](json.loads(Path("/review/source-pins.json").read_text()))
    require(write_cpp(cfg)==0,"generation")
    build=Path("/run/build")
    manifest=build/"src/idf_component.yml"
    doc=yaml.safe_load(manifest.read_text())
    deps=doc["dependencies"]
    require(deps["improv/Improv"]["override_path"]==str(path),"original path")
    require(all(deps.get(n)=={"version":v} for n,v in expected.items()),"managed output")
    vendor=build/"vendor/Improv";vendor.mkdir(parents=True)
    for name in ("library.json","src/improv.cpp","src/improv.h","LICENSE","README.md","CMakeLists.txt","idf_component.yml"):
        dst=vendor/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path/name,dst)
    if (path/"sbom.yml").is_file():shutil.copyfile(path/"sbom.yml",vendor/"sbom.yml")
    deps["improv/Improv"]["override_path"]="../vendor/Improv"
    manifest.write_text(yaml.safe_dump(doc,sort_keys=False))
    require((manifest.parent/deps["improv/Improv"]["override_path"]).resolve()==vendor,"relative path")
    print("GUARDED_GRAPH_SYNTHETIC_PASS negative=7",flush=True)
if __name__=="__main__":main()
