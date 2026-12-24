#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FACTORY="${1:?usage: $0 <firmware.factory.bin> [output-dir]}"
OUT="${2:-$ROOT/releases}"
tmp="$(mktemp -d)"
publish_tmp=""
trap 'rm -rf "$tmp"; if [[ -n "$publish_tmp" ]]; then rm -rf "$publish_tmp"; fi' EXIT
bundle="$tmp/staged"
mkdir "$bundle"
# Stage bounded regular files at fixed names before deriving any release path.
version="$(PYTHONPATH="$ROOT/scripts" python3 - "$ROOT" "$FACTORY" "$bundle" <<'PY_STAGE'
import os
from pathlib import Path
import stat
import sys
from public_release_contract import MAX_FACTORY_BYTES, public_yaml_version

def stage(source, target, limit):
    """Copy a bounded regular file from a stable open descriptor."""
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            raise ValueError("Invalid staging input")
        total = 0
        with target.open("xb") as output:
            while chunk := os.read(fd, min(1024 * 1024, limit - total + 1)):
                total += len(chunk)
                if total > limit:
                    raise ValueError("Staging input exceeds limit")
                output.write(chunk)
        after = os.fstat(fd)
        if (total != before.st_size or after.st_size != before.st_size
                or after.st_mtime_ns != before.st_mtime_ns
                or after.st_ctime_ns != before.st_ctime_ns):
            raise ValueError("Staging input changed")
    finally:
        os.close(fd)

root, factory, bundle = map(Path, sys.argv[1:])
try:
    for name, limit in (("index.html", 2**21), ("README.md", 2**21),
                        ("manifest.json", 65536), ("release-status.json", 65536)):
        stage(root / "web-installer" / name, bundle / name, limit)
    name = "ukraine-status-panel-public-first-flash.yaml"
    stage(root / "firmware" / name, bundle / name, 2**21)
    stage(factory, bundle / "firmware.factory.bin", MAX_FACTORY_BYTES)
    print(public_yaml_version(bundle / name))
except (OSError, ValueError, RecursionError):
    sys.exit("Invalid or unreadable release staging input")
PY_STAGE
)"
# Check the exact staged bytes and metadata before any output directory.
python3 "$ROOT/scripts/validate-web-manifest.py" --require-hardware-validated \
  --site-dir "$bundle" --public-config "$bundle/ukraine-status-panel-public-first-flash.yaml" \
  --factory-image "$bundle/firmware.factory.bin"
named="$tmp/ukraine-status-panel-$version-public-first-flash"
mv -- "$bundle" "$named"
bundle="$named"
mkdir -p -- "$OUT"
(
  cd "$bundle"
  sha256sum firmware.factory.bin manifest.json release-status.json index.html \
    ukraine-status-panel-public-first-flash.yaml README.md > SHA256SUMS
)
archive_name="ukraine-status-panel-$version-public-first-flash.tar.gz"
archive="$OUT/$archive_name"
# Stage the complete archive and checksum on the destination filesystem.
publish_tmp="$(mktemp -d -- "$OUT/.usp-publish.XXXXXXXX")"
tar --sort=name --mtime='UTC 2020-01-01' --owner=0 --group=0 --numeric-owner \
  -C "$tmp" -czf "$publish_tmp/$archive_name" "$(basename "$bundle")"
(
  cd "$publish_tmp"
  sha256sum "$archive_name" > "$archive_name.sha256"
)
# Publish complete files only, without replacing an existing release.
python3 "$ROOT/scripts/public_bundle_publish.py" "$publish_tmp" "$OUT" "$archive_name"
printf 'Created %s\n' "$archive"
