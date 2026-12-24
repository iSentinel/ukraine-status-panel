#!/usr/bin/env python3
"""Check private Spotify page generation and unavailable-worker admission."""

import argparse
import ast
import importlib.util
from pathlib import Path
import tempfile
from types import ModuleType
from unittest.mock import patch

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def require(ok: bool, label: str) -> None:
    """Fail explicitly even when Python assertions are disabled."""
    if not ok:
        raise AssertionError(label)


def corrupt_gzip(module: ModuleType, source: Path, channel: Path) -> None:
    """Reject valid gzip containing incorrect source bytes."""
    with patch.object(module, "gzip_bytes",
                      return_value=module.gzip_bytes(b"wrong content")):
        try:
            module.generated(source, channel)
        except ValueError as exc:
            require(str(exc) == "Spotify asset gzip round-trip mismatch",
                    "wrong error for gzip mismatch")
        else:
            raise AssertionError("Incorrect gzip content accepted")


def generator_checks() -> None:
    """Exercise deterministic compression, content round-trip and budget failure."""
    script = ROOT / "scripts/build-spotify-auth-assets.py"
    spec = importlib.util.spec_from_file_location("spotify_assets", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = ROOT / "firmware/webui/spotify-auth"
    channel = ROOT / "firmware/webui/usp-spotify-auth-return.js"
    first, sizes = module.generated(source, channel)
    require(module.generated(source, channel)[0] == first, 'line 24')
    require(first == (ROOT / 'components/usp_spotify_auth/assets.h').read_text(), 'line 25')
    require(sum((item['gzip'] for item in sizes.values())) <= module.BUDGET, 'line 26')
    with tempfile.TemporaryDirectory(prefix="usp-spotify-assets-") as folder:
        destination = Path(folder)
        for filename in module.FILES:
            if filename != "return.js":
                (destination / filename).write_bytes(
                    (source / filename).read_bytes()
                )
        (destination / "page.css").unlink()
        try:
            module.generated(destination, channel)
            raise AssertionError("Missing asset accepted")
        except FileNotFoundError:
            pass
    corrupt_gzip(module, source, channel)
    module.BUDGET = 1
    try:
        module.generated(source, channel)
        raise AssertionError("Oversized assets accepted")
    except ValueError:
        pass


def source_checks() -> None:
    """Keep language on the main task and sign-in disabled until a worker exists."""
    source = (
        ROOT / "components/usp_spotify_auth/spotify_auth.cpp"
    ).read_text()
    header = (ROOT / "components/usp_spotify_auth/spotify_auth.h").read_text()
    schema = (ROOT / "components/usp_spotify_auth/__init__.py").read_text()
    page = (ROOT / "firmware/webui/spotify-auth/page.js").read_text()
    relay = (ROOT / "web-installer/spotify-callback/relay.js").read_text()
    require('std::atomic<bool> exchange_available_{false}' in header, 'line 57')
    require('std::atomic<uint8_t> cached_language_' in header, 'line 58')
    require('this->cached_language_.store' in source, 'line 59')
    require('exchange_unavailable' in source, 'line 60')
    require('set_exchange_available' not in schema, 'line 61')
    require('cg.process_lambda' in schema, 'line 62')
    require('EventSource' not in page and 'localStorage' not in page, 'line 63')
    require('sessionStorage' not in page and 'set_exchange_available' not in page, 'line 64')
    require("frame-ancestors 'none'" in source and 'Content-Encoding' in source, 'line 67')
    require('beginResponse(200, type, data, size)' in source, 'line 68')
    require('manualButton.addEventListener' in relay, 'line 69')
    require('location.href="/usp/spotify/auth/"' in (ROOT / 'firmware/webui/usp-web-ui.src.js').read_text(), 'line 70')
    for name in ("scripts/build-spotify-auth-assets.py", __file__):
        tree = ast.parse((ROOT / name).read_text())
        for function in ast.walk(tree):
            if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                require(function.end_lineno - function.lineno + 1 <= 40, function.name)


def main() -> None:
    """Run deterministic checks without device contact or account credentials."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    generator_checks()
    source_checks()
    logger.info(
        "SPOTIFY_AUTH_PAGE_STATIC=PASS deterministic assets private unavailable"
    )


if __name__ == "__main__":
    main()
