#!/usr/bin/env python3
"""Test actual Spotify publication methods and track-cache lifetime on the host."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import runpy
import shutil
import subprocess
import tempfile

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    "retry",
    "rate_limit",
    "empty",
    "no_item",
    "refresh",
    "pause",
    "switch",
    "same_album",
    "private",
    "forbidden",
    "logout",
    "reauth",
    "new_session_retry",
    "stale",
    "id_stability",
    "uri",
    "fallback",
)


def method(source, signature):
    """Extract exact production method text, including its admission guards."""
    start = source.index(signature)
    index = source.index("{", start) + 1
    depth = 1
    while depth:
        depth += (source[index] == "{") - (source[index] == "}")
        index += 1
    return source[start:index]


def no_core_dump():
    """Keep failed assertions from creating large core files."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def compiler_arguments(bound, target):
    """Select pinned dependencies and sanitizer flags for this binding."""
    decoder = runpy.run_path(
        str(ROOT / "tests/spotify-artwork-decoder-native.py")
    )
    model = runpy.run_path(
        str(ROOT / "tests/spotify-playback-model-native.py")
    )
    flags = decoder["common_flags"](decoder["lvgl_path"]())
    args = [
        shutil.which("g++") or "g++",
        "-std=c++17",
        *flags,
        "-fno-pie",
        "-no-pie",
        "-pthread",
        "-I",
        str(ROOT / "include"),
        "-I",
        str(ROOT / "tests/spotify_artwork_host"),
        "-isystem",
        str(model["dep"]()),
        str(bound),
        "-o",
        str(target),
    ]
    return args


def compile_case(directory):
    """Compile real publication text with actual Cache and playback headers."""
    source = (
        ROOT / "components/usp_spotify_auth/spotify_auth.cpp"
    ).read_text()
    functions = method(source, "bool SpotifyAuthApi::publish(uint32_t")
    functions += "\n" + method(
        source, "bool SpotifyAuthApi::publish(\n    uint32_t generation, const"
    )
    template = (
        ROOT / "tests/spotify-artwork-retention-host.cpp.in"
    ).read_text()
    bound = directory / "bound.cpp"
    bound.write_text(
        template.replace("/* ACTUAL_PUBLICATION_METHODS */", functions)
    )
    target = directory / "retention"
    args = compiler_arguments(bound, target)
    with (directory / "compile.log").open("x") as output:
        result = subprocess.run(args, stdout=output, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError("Host binding compile failed; inspect compile.log")
    return target, hashlib.sha256(source.encode()).hexdigest()


def run_cases(directory, target):
    """Record each actual execution separately, including assertion failures."""
    results = []
    for name in CASES:
        with (directory / (name + ".log")).open("x") as output:
            result = subprocess.run(
                [str(target), name],
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=15,
                cwd=directory,
                preexec_fn=no_core_dump,
            )
        results.append(dict(case=name, exit_code=result.returncode))
    return results


def execute(directory):
    """Require all behaviors while preserving a useful before-fix report."""
    directory.mkdir(parents=True)
    target, source_sha = compile_case(directory)
    results = run_cases(directory, target)
    failed = [row["case"] for row in results if row["exit_code"] != 0]
    report = dict(
        status="FAIL_CASES" if failed else "PASS",
        cases=results,
        actual_production_publication_sha256=source_sha,
        compile_exit=0,
        provider_io=False,
        physical_device_contact=False,
    )
    (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    logger.info(
        "ARTWORK_RETENTION={} cases={} failed={}",
        report["status"],
        len(results),
        failed,
    )
    return bool(failed)


def main():
    """Build in a new optional evidence directory and never access the panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(
        prefix="usp-artwork-retention-"
    ) as temporary:
        directory = args.output_dir or Path(temporary) / "result"
        if directory.exists():
            parser.error("Choose a new output directory")
        failed = execute(directory)
    raise SystemExit(int(failed))


if __name__ == "__main__":
    main()
