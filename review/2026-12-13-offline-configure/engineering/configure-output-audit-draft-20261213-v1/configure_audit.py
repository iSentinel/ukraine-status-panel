"""Post-configure metadata checks; do not build or publish any artifact."""
import hashlib
import json
import re
import runpy
from pathlib import Path


def require(ok, msg):
    """Fail closed."""
    if not ok:
        raise ValueError(msg)


def digest(path):
    """Hash a bounded regular metadata file."""
    require(path.resolve() == path and path.is_file()
            and path.stat().st_size <= 64 * 1024**2, "Metadata path/bound")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_config(config):
    """Verify board and conditional dependencies after Kconfig evaluation."""
    expected = {"IDF_TARGET": "esp32s3", "ESPTOOLPY_FLASHSIZE": "16MB",
                "SPIRAM_MODE_OCT": True, "SPIRAM_SPEED_80M": True}
    for key, value in expected.items():
        require(config.get(key) == value, "Kconfig mismatch: " + key)
    for key in ("LV_USE_FREETYPE", "LV_USE_LIBJPEG_TURBO",
                "LV_USE_LIBPNG", "LV_USE_LZ4"):
        require(config.get(key) is False, "Conditional Kconfig: " + key)


def check_cache(path, root):
    """Verify exact selected configure parameters."""
    values = {}
    for line in path.read_text().splitlines():
        match = re.match(r"^([^#:][^:]*):[^=]+=(.*)$", line)
        if match:
            require(match[1] not in values, "Duplicate cache entry")
            values[match[1]] = match[2]
    expected = {"PYTHON": "/review/python-dispatch",
                "CMAKE_GENERATOR": "Ninja", "IDF_TARGET": "esp32s3",
                "SDKCONFIG": str(root/"sdkconfig.ukraine-status-panel"),
                "CCACHE_ENABLE": "0", "ESPHOME_SKIP_BOOTLOADER": "0"}
    for key, value in expected.items():
        require(values.get(key) == value, "CMake cache mismatch: " + key)


def check_no_build(root):
    """Reject app build artifacts; distinguish allowed compiler probe products."""
    build = root/"build"
    probes = 0
    for path in build.rglob("*"):
        require(not path.is_symlink(), "Unexpected build symlink")
        if not path.is_file() or path.suffix.lower() not in (
                ".elf", ".bin", ".a", ".o", ".obj", ".map", ".gch"):
            continue
        rel = path.relative_to(build)
        allowed = (len(rel.parts) >= 2 and rel.parts[0] == "CMakeFiles"
                   and (rel.parts[1] == "CMakeScratch" or
                        re.fullmatch(r"3\.30\.2", rel.parts[1])))
        require(allowed, "Non-probe build artifact")
        probes += 1
    return probes


def verify(root, review):
    """Validate the private workspace before it is discarded."""
    build = root/"build"
    contract = json.loads((review/"contract.json").read_text())
    files = ["dependencies.lock", "build/CMakeCache.txt", "build/build.ninja",
             "build/config/sdkconfig.json", "build/project_description.json"]
    hashes = {name: digest(root/name) for name in files}
    pins = json.loads((review/"service-pins.json").read_text())
    runpy.run_path(str(review/"audit.py"))["verify"](
        root/"dependencies.lock", pins, root, contract["expected_manifest_hash"])
    check_config(json.loads((build/"config/sdkconfig.json").read_text()))
    check_cache(build/"CMakeCache.txt", root)
    desc = json.loads((build/"project_description.json").read_text())
    require(desc.get("target")=="esp32s3" and
            desc.get("project_name")=="ukraine-status-panel", "Project identity")
    return {"status":"PASS", "metadata_sha256":hashes,
            "probe_artifacts":check_no_build(root)}
