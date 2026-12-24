#!/usr/bin/env python3
"""Require flash-safe Spotify task ownership and bounded secret workspaces."""
import argparse
from collections.abc import Callable
from pathlib import Path
import shutil
import tempfile

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def require(ok: bool, label: str) -> None:
    """Keep static contracts enabled in optimized Python."""
    if not ok:
        raise AssertionError(label)


def check_task(component: Path) -> None:
    """Require internal stack allocation while keeping large buffers external."""
    source = (component / "spotify_auth.cpp").read_text()
    header = (component / "spotify_auth.h").read_text()
    start = source.index("bool SpotifyAuthApi::start_worker_()")
    end = source.index("\nnamespace {", start)
    task = source[start:end]
    require(
        'MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT' in task,
        'contract at original line 18',
    )
    require('MALLOC_CAP_SPIRAM' not in task, 'contract at original line 19')
    require(
        'RAMUniquePtr<usp_spotify_session::Workspace>' in header,
        'contract at original line 20',
    )
    require(
        'ExternalRAMAllocator<usp_spotify_session::Workspace>' in source,
        'contract at original line 21',
    )
    require(
        'this->session_vault_.set_workspace(' in source,
        'contract at original line 22',
    )
    require(
        'RAMUniquePtr<usp_spotify_stage4_binding::ReadWorkspace>' in header,
        'contract at original line 23',
    )
    require('ReadWorkspace>::ALLOC_EXTERNAL' in source, 'contract at original line 24')
    require('usp_spotify_queue::parse_into(' in source, 'contract at original line 25')
    check_queue(source)


def check_queue(source: str) -> None:
    """Keep queue parsing in its bounded workspace."""
    queue_read = source.split("void SpotifyAuthApi::poll_queue_(", 1)[1]
    queue_read = queue_read.split(
        "void SpotifyAuthApi::poll_stage4_reads_", 1
    )[0]
    require('lock.unlock()' not in queue_read, 'contract at original line 30')
    require('Queue queue{}' not in queue_read, 'contract at original line 31')


def check_storage(component: Path) -> None:
    """Prevent shared preference queue calls, erasure and unguarded flash calls."""
    source = (component / "session_vault_idf.h").read_text()
    for token in (
        "SESSION_NAMESPACE",
        '"usp_spotify"',
        '"session_v1"',
        '"local_key_v1"',
        "nvs_open(",
        "nvs_get_blob(",
        "nvs_set_blob(",
        "nvs_commit(",
        "esp_ptr_internal(&marker)",
        "can_access_()",
    ):
        require(token in source, token)
    for token in (
        "global_preferences",
        "make_preference",
        "nvs_flash_erase",
        "nvs_erase_all",
        "esp_efuse_write_key",
    ):
        require(token not in source, token)
    check_workspace(component)


def check_workspace(component: Path) -> None:
    """Require bounded vault and session workspaces."""
    vault = (component / "session_vault.h").read_text()
    require(
        'WorkspaceUse' in vault and 'Workspace *workspace_' in vault,
        'contract at original line 59',
    )
    for token in (
        "Plaintext next",
        "Record tombstone",
        "Record record{};\n    ",
        "Session next",
    ):
        require(token not in vault, 'contract at original line 66')
    engine = (component / "token_worker_engine.h").read_text()
    require(
        'Session restore_session_' in engine and 'Session session;' not in engine,
        'contract at original line 68',
    )


def reject_mutation(component: Path, name: str, old: str,
                    new: str, checker: Callable[[Path], None]) -> None:
    """Check that a deliberately broken copy fails the static contract."""
    with tempfile.TemporaryDirectory(prefix="usp-eng02-flash-mutation-") as tmp:
        target = Path(tmp) / "component"
        target.mkdir()
        for filename in (
            "spotify_auth.cpp", "spotify_auth.h", "session_vault_idf.h",
            "session_vault.h", "token_worker_engine.h",
        ):
            shutil.copyfile(component / filename, target / filename)
        path = target / name
        raw = path.read_text()
        if old not in raw:
            raise ValueError("Missing mutation anchor")
        path.write_text(raw.replace(old, new))
        try:
            checker(target)
        except AssertionError:
            logger.info("MUTATION_REJECTED {}", name)
        else:
            raise AssertionError("Broken contract accepted")


def mutation_checks(component: Path) -> None:
    """Exercise five negative cases without modifying production sources."""
    reject_mutation(
        component, "spotify_auth.cpp",
        "MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT",
        "MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT", check_task,
    )
    reject_mutation(
        component, "spotify_auth.h",
        "RAMUniquePtr<usp_spotify_session::Workspace>",
        "usp_spotify_session::Workspace", check_task,
    )
    reject_mutation(
        component, "session_vault_idf.h",
        "nvs_commit(", "nvs_flash_erase(", check_storage,
    )
    reject_mutation(
        component, "session_vault.h",
        "WorkspaceUse", "MissingScope", check_storage,
    )
    reject_mutation(
        component, "token_worker_engine.h",
        "Session restore_session_", "Session session;", check_storage,
    )


def main() -> None:
    """Static contracts supplement native and actual ESP32 stack measurements."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    component = ROOT / "components/usp_spotify_auth"
    check_task(component)
    check_storage(component)
    mutation_checks(component)
    logger.info(
        "SPOTIFY_FLASH_STACK_STATIC=PASS internal_task PSRAM_data private_NVS no_erase"
    )


if __name__ == "__main__":
    main()
