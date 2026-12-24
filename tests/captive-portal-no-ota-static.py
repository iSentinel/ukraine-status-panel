#!/usr/bin/env python3
"""Execute the captive portal loader and validate Wi-Fi-only embedded assets."""

import argparse
import ast
from collections.abc import Callable
import gzip
import os
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def actual_loader(path: Path, esp32: bool) -> list[str]:
    """Execute the real loader with only the platform flag supplied."""
    tree = ast.parse((path / "__init__.py").read_text())
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "AUTO_LOAD"
    )
    module = ast.Module(body=[function], type_ignores=[])
    namespace = {"CORE": SimpleNamespace(is_esp32=esp32)}
    exec(
        compile(ast.fix_missing_locations(module), str(path), "exec"),
        namespace,
    )
    return namespace["AUTO_LOAD"]()


def assets_module() -> ModuleType:
    """Load the real semantic asset checker without contacting a device."""
    path = ROOT / "scripts/build-portal-assets.py"
    spec = importlib.util.spec_from_file_location("portal_assets", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_dependencies(path: Path) -> None:
    """Require Wi-Fi provisioning dependencies without upload autoload."""
    for esp32 in (True, False):
        dependencies = actual_loader(path, esp32)
        if (type(dependencies) is not list
                or any(type(item) is not str for item in dependencies)):
            raise AssertionError("Invalid captive portal loader result")
        if ("ota.web_server" in dependencies
                or "web_server_base" not in dependencies
                or ("socket" in dependencies) != esp32):
            raise AssertionError("Invalid captive portal dependencies")


def check_component(path: Path) -> None:
    """Check the real loader and bounded resource equality under Python -O."""
    check_dependencies(path)
    assets = assets_module()
    data = assets.read_snapshot(path / "portal.html", assets.MAX_HTML_BYTES)
    header = assets.read_snapshot(path / "captive_index.h", assets.MAX_HEADER_BYTES)
    assets.validate_html(data.decode("utf-8"))
    assets.verify_assets(data, header.decode("utf-8"), assets.node_binary(None))


def reject(action: Callable[[], object]) -> None:
    """Require explicit input rejection even under optimized Python."""
    try:
        action()
    except (AssertionError, ValueError):
        return
    raise AssertionError("Broken synthetic portal accepted")


def asset_negatives(assets: ModuleType) -> None:
    """Check synthetic invalid HTML and both compressed array contracts."""
    node = assets.node_binary(None)
    html = b'<form action="/wifisave"><input id=ssid name=psk type=password>config.json</form>'
    good = assets.generate(html, node)
    assets.validate_html(html.decode())
    assets.verify_assets(html, good, node)
    reject(lambda: assets.validate_html(html.decode() + "/update"))
    reject(lambda: assets.validate_html(html.decode() + "type=file"))
    reject(lambda: assets.payloads(good + assets.array("INDEX_GZ", b"x")))
    reject(lambda: assets.payloads(good.replace("0x", "invalid", 1)))
    reject(lambda: assets.payloads(assets.array("INDEX_GZ", b"x")))
    wrong_gzip = assets.array("INDEX_GZ", gzip.compress(html + b"x"))
    wrong_br = assets.array("INDEX_BR", assets.brotli(html + b"x", node))
    reject(lambda: assets.verify_assets(
        html, wrong_gzip + assets.array("INDEX_BR", assets.brotli(html, node)), node))
    reject(lambda: assets.verify_assets(
        html, assets.array("INDEX_GZ", gzip.compress(html)) + wrong_br, node))
    with TemporaryDirectory() as folder:
        path = Path(folder) / "synthetic"
        path.write_bytes(b"12345")
        reject(lambda: assets.read_snapshot(path, 4))
        link = path.with_name("link")
        link.symlink_to(path)
        reject(lambda: assets.read_snapshot(link, 5))
        fifo = path.with_name("fifo")
        os.mkfifo(fifo)
        reject(lambda: assets.read_snapshot(fifo, 5))
    logger.info("CAPTIVE_PORTAL_ASSET_NEGATIVES=PASS cases=10")


def loader_negatives() -> None:
    """Reject invalid synthetic loader contracts in both Python modes."""
    cases = (
        "return ['web_server_base', 'ota.web_server'] + (['socket'] if CORE.is_esp32 else [])",
        "return ['socket'] if CORE.is_esp32 else []",
        "return ['web_server_base']",
        "return ['web_server_base', 'socket']",
        "return 'web_server_base'",
        "return ['web_server_base', 1]",
    )
    with TemporaryDirectory(prefix="usp-portal-loader-") as folder:
        path = Path(folder)
        source = path / "__init__.py"
        source.write_text("def AUTO_LOAD():\n    return ['web_server_base']"
                          " + (['socket'] if CORE.is_esp32 else [])\n")
        check_dependencies(path)
        for case in cases:
            source.write_text("def AUTO_LOAD():\n    " + case + "\n")
            reject(lambda: check_dependencies(path))
    logger.info("CAPTIVE_PORTAL_LOADER_NEGATIVES=PASS cases=6")


def main() -> None:
    """Support a before-fail check of the actual bundled upstream component."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--component", type=Path, default=ROOT / "components/captive_portal"
    )
    args = parser.parse_args()
    check_component(args.component)
    asset_negatives(assets_module())
    loader_negatives()
    logger.info(
        "CAPTIVE_PORTAL_NO_OTA=PASS actual loader WiFi-only gzip/Brotli"
    )


if __name__ == "__main__":
    main()
