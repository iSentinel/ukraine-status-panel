"""Offline Improv resolution with a closed library and managed graph."""
import hashlib
import json
import shutil
from pathlib import Path

from esphome.core import CORE
from esphome.platformio import library as lib
from platformio.package.manager._registry import PackageManagerRegistryMixin

META = "cfdca511d9cf1494c404093b7bdb979a102e7e78ff28a5faa97036cdeebb3867"
URL = "https://dl.registry.platformio.org/download/improv/library/Improv/1.2.7/Improv-1.2.7.tar.gz"
EXPECTED = {"bblanchon/arduinojson":"7.4.3", "lvgl/lvgl":"9.6.0",
            "espressif/mdns":"1.15.0"}
SALT = "cab1e2fd"
CACHE = "27d6bb9d"


def require(ok, message):
    """Reject graph or byte drift."""
    if not ok:
        raise ValueError(message)


def check_graph(libraries, managed, components, ignored):
    """Accept only the modeled current public-profile graph."""
    require([x.as_tuple for x in libraries] ==
            [("improv/Improv", "1.2.7", None)], "Unexpected library graph")
    require(set(managed) == set(EXPECTED) and set(components) == set(EXPECTED),
            "Managed names")
    require(all(components[n].get("ref") == v and
                not components[n].get("repo") and not components[n].get("path")
                for n, v in EXPECTED.items()), "Managed versions/source")
    require(not ignored, "Unexpected lib_ignore")
    salt = hashlib.sha256(",".join(sorted(n.split("/")[-1].lower()
                          for n in managed)).encode()).hexdigest()[:8]
    require(salt == SALT, "Cache salt")
    return salt


def registry_data():
    """Load only retained, pinned registry version metadata."""
    raw = Path("/review/registry.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == META, "Registry digest")
    data = json.loads(raw)
    require(data["owner"]["username"] == "improv" and data["name"] == "Improv",
            "Registry package")
    data["versions"] = [v for v in data["versions"] if v["name"] == "1.2.7"]
    require(len(data["versions"]) == 1, "Version count")
    return data


def install_registry():
    """Preserve native semver selection but forbid any other package."""
    data = registry_data()

    class OfflineRegistry(PackageManagerRegistryMixin):
        def fetch_registry_package(self, spec):
            require((spec.owner or "").lower() == "improv" and
                    spec.name.lower() == "improv", "Unexpected package")
            return data

        @staticmethod
        def is_system_compatible(value, custom_system=None):
            return True

    lib._make_registry_client = OfflineRegistry


def stage_cache(source, pins):
    """Stage only exact verified upstream source bytes at native cache path."""
    path = lib.URLSource(URL, 12023)._cache_dir("improv/Improv", SALT, "idf")
    require(path.parent.parent.name == CACHE and not path.exists(), "Cache state")
    require({str(p.relative_to(source)) for p in source.rglob("*") if p.is_file()}
            == set(pins), "Source closure")
    for name, digest in pins.items():
        rel = Path(name)
        require(not rel.is_absolute() and ".." not in rel.parts, "Source path")
        src = source / rel
        require(src.resolve() == src and src.is_file(), "Source file")
        raw = src.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest, "Source digest")
        dst = path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
    (path / ".esphome_extracted").touch()
    return path


def install_download_guard(path):
    """Allow only the complete staged cache, never download or force refresh."""
    original = lib.URLSource.download

    def offline(self, suffix, force=False, salt="", namespace="", **kwargs):
        require(self.url == URL and not force and
                self._cache_dir(suffix, salt, namespace) == path and
                (path / ".esphome_extracted").is_file(), "Offline cache miss")
        return original(self, suffix, force, salt, namespace, **kwargs)

    def forbidden(*args, **kwargs):
        raise ValueError("Unplanned download")

    lib.URLSource.download = offline
    lib.download_and_extract = forbidden
    lib.GitSource.download = forbidden
    lib.LocalSource.download = forbidden


def install(pins):
    """Guard the actual ESP32 conversion boundary, not a static guess alone."""
    from esphome.components import esp32

    original = esp32.generate_idf_components
    install_registry()
    path = stage_cache(Path("/review/cache/improv"), pins)
    install_download_guard(path)

    def guarded(libraries, managed=None, provides=None):
        require(provides is None, "Unexpected framework provider")
        check_graph(libraries, managed or set(), CORE.data["esp32"]["components"],
                    lib.lib_ignore_set())
        print("OFFLINE_GRAPH_PASS salt=" + SALT, flush=True)
        result = original(libraries, managed=managed, provides=provides)
        require(len(result) == 1 and result[0].version == "1.2.7" and
                result[0].path == path, "Converted graph")
        return result

    esp32.generate_idf_components = guarded
    return path
