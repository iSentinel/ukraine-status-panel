"""Private Python dispatcher for native Component Manager subprocesses."""
import os
import runpy
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

PYTHON = "/root/.cache/esphome/idf/penvs/5.5.6/bin/python"
MIRROR = Path("/root/.cache/esphome/idf/component_mirror")
MODULE = "idf_component_manager.prepare_components"
ALLOWED = {"bblanchon/arduinojson", "espressif/mdns", "lvgl/lvgl"}


def policy():
    """Permit only selected packages and local mirror file requests."""
    import requests
    from idf_component_tools.registry import service_details
    from idf_component_tools.registry.multi_storage_client import MultiStorageClient

    class LocalOnly(MultiStorageClient):
        @property
        def registry_storage_client(self):
            return None

        def versions(self, component_name, spec="*"):
            if component_name.lower() not in ALLOWED:
                raise ValueError("UNPLANNED_COMPONENT:" + component_name)
            return super().versions(component_name, spec)

        def component(self, component_name, version=None):
            if component_name.lower() not in ALLOWED:
                raise ValueError("UNPLANNED_COMPONENT:" + component_name)
            return super().component(component_name, version)

    def client(*args, **kwargs):
        return LocalOnly(local_storage_urls=[MIRROR.as_uri()])

    original = requests.Session.request

    def request(self, method, url, *args, **kwargs):
        value = urlsplit(url)
        path = Path(unquote(value.path)).resolve()
        if (value.scheme != "file" or value.netloc or
                not path.is_relative_to(MIRROR)):
            raise ValueError("OFFLINE_URL_REJECTED")
        kwargs["allow_redirects"] = False
        return original(self, method, url, *args, **kwargs)

    requests.Session.request = request
    service_details.get_storage_client = client
    from idf_component_manager import core
    core.get_storage_client = client


def main():
    """Install policy before executing the exact module; pass other calls through."""
    args = sys.argv[1:]
    if args[:2] != ["-m", MODULE]:
        os.execv(PYTHON, [PYTHON, *args])
    policy()
    print("OFFLINE_DISPATCH_ACTIVE", flush=True)
    sys.argv = [MODULE, *args[2:]]
    runpy.run_module(MODULE, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
