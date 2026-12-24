#!/usr/bin/env python3
"""Inventory page on-load callbacks and redraw triggers without touching LCD."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

from loguru import logger

SOURCE = Path(
    "firmware/ukraine-status-panel-map-exit-probe-source-0.115.427-dev.yaml"
)
PAGES = (
    "page_home", "page_weather", "page_map",
    "page_map_full", "page_weather_full",
)
PAGE_PATTERN = re.compile(r"^      - id: (page_[a-z_]+)$")
SCRIPT_PATTERN = re.compile(r"^  - id: ([a-zA-Z0-9_]+)$")
INLINE = re.compile(r"^\s*- script\.execute:\s+([A-Za-z_][A-Za-z0-9_]*)$")
DETAILED = re.compile(r"^\s*id:\s+([A-Za-z_][A-Za-z0-9_]*)$")


def sections(lines: list[str], pattern: re.Pattern[str]) -> dict[str, tuple[int, int]]:
    """Map unique YAML block anchors to source line ranges."""
    found = [(n, m.group(1)) for n, text in enumerate(lines)
             if (m := pattern.match(text))]
    if len({name for _, name in found}) != len(found):
        raise AssertionError("Duplicate block anchor")
    result = {}
    for index, (start, name) in enumerate(found):
        end = found[index + 1][0] if index + 1 < len(found) else len(lines)
        result[name] = (start, end)
    return result


def on_load(block: list[str]) -> list[str]:
    """Extract only the on_load body before widgets begin."""
    start = next((n for n, line in enumerate(block)
                  if line == "        on_load:"), None)
    if start is None:
        raise AssertionError("Missing on_load boundary")
    end = next((n for n in range(start + 1, len(block))
                if block[n] == "        widgets:"), None)
    if end is None:
        raise AssertionError("Missing widgets boundary")
    return block[start + 1:end]


def callbacks(lines: list[str]) -> list[str]:
    """Identify script.execute aliases in direct and multiline YAML syntax."""
    targets = []
    for n, line in enumerate(lines):
        inline = INLINE.match(line)
        if inline:
            targets.append(inline.group(1))
        if line.strip() != "- script.execute:":
            continue
        if n + 1 < len(lines) and (match := DETAILED.match(lines[n + 1])):
            targets.append(match.group(1))
    return targets


def source_scripts(lines: list[str]) -> dict[str, list[str]]:
    """Index script section by exact indentation to avoid UI false positives."""
    positions = sections(lines, SCRIPT_PATTERN)
    return {name: lines[start:end] for name, (start, end) in positions.items()}


def inspect_page(lines: list[str], name: str, bounds: tuple[int, int],
                 scripts: dict[str, list[str]]) -> dict:
    """Describe on-load calls and direct costly-update indicators."""
    first, last = bounds
    body = on_load(lines[first:last])
    calls = callbacks(body)
    indicators = {}
    for action in calls:
        script = scripts.get(action, [])
        indicators[action] = {
            "script_found": bool(script),
            "lvgl_actions": sum("lvgl." in item for item in script),
            "direct_lv_obj_calls": sum("lv_obj_" in item for item in script),
            "repeat_blocks": sum("- repeat:" in item for item in script),
            "delay_actions": sum("- delay:" in item for item in script),
            "page_visibility_guard": any(
                "lvgl.page.is_showing:" in item for item in script),
        }
    return {
        "id": name,
        "line": first + 1,
        "on_load_scripts": calls,
        "conditional_on_load": any("- if:" in item for item in body),
        "script_indicators": indicators,
        "heuristic_not_timing_proof": True,
    }


MAX_SOURCE_BYTES = 20 * 1024 * 1024


def read_snapshot(path: Path) -> bytes:
    """Read a bounded regular file and reject detected concurrent changes."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Source must be a readable local regular file") from exc
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_SOURCE_BYTES:
            raise ValueError("Unsafe or oversized source")
        raw = stream.read(MAX_SOURCE_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > MAX_SOURCE_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Source changed during inspection")
    return raw


def assess(source: Path) -> dict:
    """Produce a deterministic source-only page-load work inventory."""
    raw = read_snapshot(source)
    lines = raw.decode("utf-8").splitlines()
    pages = sections(lines, PAGE_PATTERN)
    scripts = source_scripts(lines)
    if not all(name in pages for name in PAGES):
        raise AssertionError("Missing required page")
    page_data = {
        name: inspect_page(lines, name, pages[name], scripts)
        for name in PAGES
    }
    return {
        "status": "SOURCE_ONLY_PAGE_LOAD_WORK_AUDIT",
        "source_sha256": sha256(raw).hexdigest(),
        "source": str(source),
        "pages": page_data,
        "detected_page_count": len(page_data),
        "notes": (
            "Counts reflect text in script blocks, including conditional "
            "branches and callbacks not necessarily executed. No timing "
            "or screen invalidation frequency is inferred."
        ),
        "root_cause": "NOT_PROVEN",
        "optical_fix_verified": False,
        "production_release": "NO_GO",
        "device_calls": 0, "ota_attempts": 0, "uart_opens": 0,
    }


def save(path: Path, report: dict) -> None:
    """Persist numeric inventory exclusively, preserving other artifacts."""
    raw = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as output:
        output.write(raw)
        output.flush()
        os.fsync(output.fileno())


def main() -> None:
    """Expose CLI to inspect source or save a private JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = assess(args.source)
    if args.output:
        save(args.output, result)
    for name, page in result["pages"].items():
        logger.info("PAGE={} on_load={} visibility={} conditional={}", name,
                    page["on_load_scripts"],
                    [k for k, v in page["script_indicators"].items()
                     if v["page_visibility_guard"]],
                    page["conditional_on_load"])
    logger.info("QR427_PAGE_LOAD_SOURCE_AUDIT=PASS pages={} optical=OPEN",
                result["detected_page_count"])


if __name__ == "__main__":
    main()
