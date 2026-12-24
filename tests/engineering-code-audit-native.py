#!/usr/bin/env python3
"""Regression tests for exact source-only engineering debt accounting."""

import argparse
import base64
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
MODEL = runpy.run_path(str(ROOT / "scripts/engineering-code-audit.py"))


class AuditTests(unittest.TestCase):
    """Exercise real AST analysis and exact baseline deltas."""

    def test_source_only(self) -> None:
        """A dangerous top-level statement must never execute."""
        with TemporaryDirectory() as name:
            root = Path(name)
            subprocess.run(["git", "init", "-q", str(root)], check=True,
                           timeout=10)
            (root / "example.py").write_text(
                'raise RuntimeError("Do not execute")\n'
                'class Public:\n'
                '    def __init__(self, value):\n'
                '        self.value = value\n'
                'def _long():\n' + '    pass\n' * 41)
            report = MODEL["audit"](root)
            self.assertEqual(report["source_count"], 1)
            self.assertFalse(report["errors"])
            rules = [x["rule"] for x in report["findings"]]
            self.assertEqual(rules.count("DOC"), 2)
            self.assertEqual(rules.count("ANN"), 2)
            self.assertEqual(rules.count("LEN"), 1)

    def test_exact_debt(self) -> None:
        """A new finding cannot be offset by resolving another finding."""
        item = {"path": "x.py", "symbol": "f", "rule": "ANN",
                "detail": "missing return annotation", "line": 3}
        other = {**item, "symbol": "g"}
        identity = {k: item[k] for k in MODEL["KEYS"]}
        baseline = {"schema": MODEL["SCHEMA"], "reviewed": False,
                    "scope": "fixture", "missing_paths": [],
                    "findings": [identity, identity]}
        report = {"findings": [{**item, "line": 19}, other]}
        delta = MODEL["compare"](report, baseline)
        self.assertEqual(delta["new"][0]["symbol"], "g")
        self.assertEqual(delta["resolved"][0]["count"], 1)
        self.assertFalse(delta["baseline_reviewed"])

    def test_missing_paths_delta(self) -> None:
        """Tracked source disappearance cannot be hidden by finding counts."""
        baseline = {"schema": MODEL["SCHEMA"], "reviewed": False,
                    "scope": "fixture", "findings": [], "missing_paths": ["old.py"]}
        report = {"findings": [], "missing_paths": ["new.py"]}
        delta = MODEL["compare"](report, baseline)
        self.assertEqual(delta["new_missing"], ["new.py"])
        self.assertEqual(delta["restored_paths"], ["old.py"])

    def test_baseline_malformed(self) -> None:
        """Reject unknown keys, wrong types, bad paths and rule/detail pairs."""
        valid = {"schema": MODEL["SCHEMA"], "reviewed": False,
                 "scope": "fixture", "missing_paths": [], "findings": []}
        row = {"path": "a.py", "symbol": "A.f", "rule": "ANN",
               "detail": "missing parameter annotation: arg"}
        MODEL["validate_baseline"]({**valid, "findings": [row, row]})
        bad = [{**valid, "reviewed": 1}, {**valid, "scope": ""},
               {**valid, "extra": True}, {**valid, "findings": {}},
               {**valid, "missing_paths": ["a.py", "a.py"]},
               {**valid, "missing_paths": ["../a.py"]},
               {**valid, "missing_paths": ["a/./b.py"]}]
        for change in ({"path": "/a.py"}, {"symbol": "A..f"},
                       {"rule": "OTHER"}, {"detail": "unknown"},
                       {"line": 1}, {"detail": None}):
            bad.append({**valid, "findings": [{**row, **change}]})
        for candidate in bad:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                MODEL["validate_baseline"](candidate)

    def test_baseline_json(self) -> None:
        """Reject duplicate keys and nonstandard numbers during parsing."""
        with TemporaryDirectory() as name:
            path = Path(name) / "baseline.json"
            for raw in ('{"reviewed":false,"reviewed":true}',
                        '{"findings":NaN}', '[]'):
                path.write_text(raw)
                with self.assertRaises(ValueError):
                    MODEL["load_baseline"](path)

    def test_valid_and_syntax_error(self) -> None:
        """Fully typed code is clean and invalid syntax stays explicit."""
        with TemporaryDirectory() as name:
            root = Path(name)
            subprocess.run(["git", "init", "-q", str(root)], check=True,
                           timeout=10)
            (root / "valid.py").write_text(
                'def f(x: int) -> int:\n    """Identity."""\n    return x\n')
            (root / "bad.py").write_text("def (")
            report = MODEL["audit"](root)
            self.assertFalse(report["findings"])
            self.assertEqual(report["errors"],
                             [{"path": "bad.py", "kind": "SyntaxError"}])

    def test_symlink(self) -> None:
        """Reject a source alias rather than following its target."""
        with TemporaryDirectory() as name:
            root = Path(name)
            subprocess.run(["git", "init", "-q", str(root)], check=True,
                           timeout=10)
            (root / "target").write_text("pass")
            (root / "alias.py").symlink_to(root / "target")
            with self.assertRaises(ValueError):
                MODEL["audit"](root)

    def test_public_credential_audit(self) -> None:
        """Synthetic literals and decoded bytes fail without exposing values."""
        with TemporaryDirectory() as name:
            root = Path(name)
            secret = root / "synthetic.yaml"
            artifact = root / "candidate.bin"
            literal = "SYNTHETIC_ONLY_42"
            payload = bytes(range(16))
            encoded = base64.b64encode(payload).decode()
            secret.write_text(f"test_literal: {literal}\ntest_encoded: {encoded}\n")
            command = [sys.executable, str(ROOT / "scripts/audit-public-build.py"),
                       "--private-secrets", str(secret), str(artifact)]
            for data, code in ((b"clean", 0), (literal.encode(), 1), (payload, 1)):
                artifact.write_bytes(data)
                result = subprocess.run(command, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, code)
                self.assertNotIn(literal.encode(), result.stdout + result.stderr)
                self.assertNotIn(encoded.encode(), result.stdout + result.stderr)

    def test_public_audit_invalid_inputs(self) -> None:
        """Reject unsafe files and malformed YAML without echoing canaries."""
        with TemporaryDirectory() as name:
            root = Path(name)
            secret = root / "synthetic.yaml"
            artifact = root / "candidate.bin"
            artifact.write_bytes(b"clean")
            command = [sys.executable, str(ROOT / "scripts/audit-public-build.py"),
                       "--private-secrets", str(secret), str(artifact)]
            cases = ("a: CANARY_42\na: OTHER\n",
                     "a: [CANARY_42]\n", "a: &x CANARY_42\nb: *x\n",
                     "[CANARY_42]", "a: [CANARY_42", "{}", "a: x",
                     "a: " + "X" * 65536)
            for raw in cases:
                secret.write_text(raw)
                result = subprocess.run(command, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn(b"CANARY_42", result.stdout + result.stderr)
            secret.write_text("a: CANARY_42\n")
            artifact.unlink()
            artifact.symlink_to(secret)
            result = subprocess.run(command, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            artifact.unlink()
            artifact.touch()
            result = subprocess.run(command, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            with artifact.open("wb") as stream:
                stream.truncate(32 * 1024 * 1024 + 1)
            result = subprocess.run(command, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)

    def test_public_audit_resource_bounds(self) -> None:
        """Reject FIFO, secret symlink, excessive count and aggregate bytes."""
        with TemporaryDirectory() as name:
            root = Path(name)
            secret = root / "synthetic.yaml"
            artifact = root / "candidate.bin"
            secret.write_text("a: CANARY_42\n")
            artifact.write_bytes(b"clean")
            command = [sys.executable, str(ROOT / "scripts/audit-public-build.py"),
                       "--private-secrets", str(secret)]
            for paths in ([str(artifact)] * 33,):
                result = subprocess.run(command + paths, capture_output=True,
                                        timeout=10)
                self.assertEqual(result.returncode, 2)
            fifo = root / "pipe"
            os.mkfifo(fifo)
            result = subprocess.run(command + [str(fifo)], capture_output=True,
                                    timeout=10)
            self.assertEqual(result.returncode, 2)
            link = root / "alias.yaml"
            link.symlink_to(secret)
            result = subprocess.run(command[:3] + [str(link), str(artifact)],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            with artifact.open("wb") as stream:
                stream.truncate(32 * 1024 * 1024)
            result = subprocess.run(command + [str(artifact)] * 5,
                                    capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"CANARY_42", result.stdout + result.stderr)

    def test_fullscreen_geometry(self) -> None:
        """Check offset masks, opaque outline and dimension rejection."""
        from contextlib import redirect_stdout
        from io import StringIO

        from PIL import Image

        main = runpy.run_path(str(ROOT / "scripts/generate-fullscreen-fast-assets.py"))["main"]
        with TemporaryDirectory() as name:
            root = Path(name)
            (root / "masks").mkdir()
            outline = Image.new("L", (4, 3), 0)
            outline.putpixel((2, 1), 255)
            outline.save(root / "outline.png")
            mask = Image.new("L", (2, 2), 255)
            mask.save(root / "masks/region-aa.png")
            view = {"outline": "outline.png", "width": 4, "height": 3,
                    "mask_dir": "masks", "regions": {"AA": {
                        "width": 2, "height": 2, "x": 1, "y": 1}}}
            geometry = root / "geometry.json"
            geometry.write_text(json.dumps({"views": {"fullscreen": view}}))
            output = root / "out"
            main.__globals__.update(ROOT=root, SOURCE=root,
                                    GEOMETRY=geometry, OUTPUT=output)
            with redirect_stdout(StringIO()):
                main()
            with Image.open(output / "base-rgb565.png") as base:
                self.assertEqual(base.getpixel((2, 1)), (145, 168, 178))
                self.assertEqual(base.getpixel((0, 0)), (7, 17, 31))
            with Image.open(output / "masks-binary/region-aa.png") as result:
                self.assertEqual(list(result.tobytes()), [255, 0, 255, 255])
            metadata = json.loads((output / "metadata.json").read_text())
            self.assertEqual(metadata["outline_pixels_removed_from_regions"], 1)
            self.assertEqual(metadata["region_count"], 1)
            view["width"] = 5
            geometry.write_text(json.dumps({"views": {"fullscreen": view}}))
            with self.assertRaises(RuntimeError):
                main()

    def test_tiled_outline(self) -> None:
        """Check sparse tiles, coordinates, binary pixels and reconstruction."""
        from contextlib import redirect_stdout
        from io import StringIO

        from PIL import Image

        script = ROOT / "scripts/generate-fullscreen-tiled-outline-assets.py"
        main = runpy.run_path(str(script))["main"]
        with TemporaryDirectory() as name:
            root = Path(name)
            outline = Image.new("L", (20, 12), 0)
            outline.putpixel((1, 1), 23)
            outline.putpixel((2, 1), 255)
            outline.putpixel((19, 11), 1)
            outline.save(root / "outline.png")
            view = {"outline": "outline.png", "width": 20, "height": 12}
            geometry = root / "geometry.json"
            geometry.write_text(json.dumps({"views": {"fullscreen": view}}))
            output = root / "out"
            tiles = output / "outline-tiles"
            main.__globals__.update(ROOT=root, SOURCE=root, GEOMETRY=geometry,
                                    OUTPUT=output, TILES=tiles)
            with redirect_stdout(StringIO()):
                main()
            metadata = json.loads((output / "metadata.json").read_text())
            records = metadata["tiles"]
            self.assertEqual(metadata["reconstruction_diff_pixels"], 0)
            self.assertEqual(metadata["tile_count"], 3)
            self.assertEqual(metadata["raw_crop_pixels"], 3)
            self.assertEqual([(r["x"], r["y"]) for r in records],
                             [(1, 1), (2, 1), (19, 11)])
            with Image.open(tiles / records[0]["file"]) as tile:
                self.assertEqual(tile.getpixel((0, 0)), 255)
            Image.new("L", (1, 1), 0).save(tiles / records[0]["file"])
            with self.assertRaises(RuntimeError):
                main.__globals__["_verify_reconstruction"](outline, records)

    def test_tiled_publish_no_overwrite(self) -> None:
        """Verify exclusive output and refuse drift without removing files."""
        script = ROOT / "scripts/generate-fullscreen-tiled-outline-assets.py"
        publish = runpy.run_path(str(script))["_publish"]
        with TemporaryDirectory() as name:
            root = Path(name)
            stage = root / "stage"
            (stage / "outline-tiles").mkdir(parents=True)
            (stage / "outline-tiles/tile.png").write_bytes(b"tile")
            (stage / "metadata.json").write_bytes(b"{}")
            output = root / "output"
            with self.assertRaises(ValueError):
                publish(stage, output, True)
            self.assertFalse(output.exists())
            publish(stage, output, False)
            publish(stage, output, True)
            original = (output / "metadata.json").stat().st_mtime_ns
            publish(stage, output, False)
            self.assertEqual((output / "metadata.json").stat().st_mtime_ns,
                             original)
            extra = output / "keep.txt"
            extra.write_bytes(b"preserve")
            with self.assertRaises(ValueError):
                publish(stage, output, False)
            self.assertEqual(extra.read_bytes(), b"preserve")
            extra.unlink()
            tile = output / "outline-tiles/tile.png"
            tile.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                publish(stage, output, False)
            self.assertEqual(tile.read_bytes(), b"changed")
            alias = root / "alias"
            alias.symlink_to(output, target_is_directory=True)
            with self.assertRaises(ValueError):
                publish(stage, alias, False)

    def test_fast_publish_no_overwrite(self) -> None:
        """Reject changed or unsafe resources without replacing existing data."""
        script = ROOT / "scripts/generate-fullscreen-fast-assets.py"
        publish = runpy.run_path(str(script))["_publish"]
        with TemporaryDirectory() as name:
            root = Path(name)
            stage = root / "stage"
            (stage / "masks-binary").mkdir(parents=True)
            (stage / "masks-binary/region-aa.png").write_bytes(b"mask")
            (stage / "base-rgb565.png").write_bytes(b"base")
            (stage / "metadata.json").write_bytes(b"{}")
            output = root / "output"
            with self.assertRaises(ValueError):
                publish(stage, output, True)
            self.assertFalse(output.exists())
            publish(stage, output, False)
            timestamp = (output / "metadata.json").stat().st_mtime_ns
            publish(stage, output, False)
            publish(stage, output, True)
            self.assertEqual((output / "metadata.json").stat().st_mtime_ns,
                             timestamp)
            base = output / "base-rgb565.png"
            base.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                publish(stage, output, False)
            self.assertEqual(base.read_bytes(), b"changed")
            base.unlink()
            os.mkfifo(base)
            with self.assertRaises(ValueError):
                publish(stage, output, False)
            base.unlink()
            base.symlink_to(stage / "base-rgb565.png")
            with self.assertRaises(OSError):
                publish(stage, output, False)
            self.assertTrue(base.is_symlink())

    def test_fullscreen_cache_contract(self) -> None:
        """Check the shared Run type and reconstruct synthetic visible spans."""
        from PIL import Image

        script = ROOT / "scripts/generate-fullscreen-cache-assets.py"
        model = runpy.run_path(str(script))
        canvas = Image.new("L", (4, 2), 0)
        canvas.putdata([1, 1, 0, 26, 1, 0, 26, 26])
        groups = model["spans"](canvas)
        self.assertEqual(groups[1], [(0, 2), (4, 1)])
        self.assertEqual(groups[26], [(3, 1), (6, 2)])
        self.assertFalse(groups[0])
        content, count = model["header"](canvas, groups)
        self.assertEqual(count, 4)
        self.assertIn('#include "usp_map_render_primitives.h"', content)
        self.assertIn("using Run = usp_map_render_primitives::Run;", content)
        self.assertNotIn("struct Run", content)
        result = subprocess.run(
            [sys.executable, str(script), "--check"], cwd=ROOT,
            capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, "Generated cache header drift")

    def test_cache_header_publication(self) -> None:
        """Publish only a complete header and preserve conflicting files."""
        from unittest.mock import patch

        script = ROOT / "scripts/generate-fullscreen-cache-assets.py"
        publish = runpy.run_path(str(script))["_publish_header"]
        with TemporaryDirectory() as name:
            root = Path(name)
            target = root / "runs.h"
            with self.assertRaises(ValueError):
                publish(target, "content", True)
            self.assertFalse(target.exists())
            with patch("os.link", side_effect=OSError("fixture failure")):
                with self.assertRaises(OSError):
                    publish(target, "content", False)
            self.assertFalse(target.exists())
            publish(target, "content", False)
            self.assertEqual(target.read_bytes(), b"content")
            timestamp = target.stat().st_mtime_ns
            publish(target, "content", False)
            publish(target, "content", True)
            self.assertEqual(target.stat().st_mtime_ns, timestamp)
            with self.assertRaises(ValueError):
                publish(target, "different", False)
            self.assertEqual(target.read_bytes(), b"content")
            alias = root / "alias.h"
            alias.symlink_to(target)
            with self.assertRaises(OSError):
                publish(alias, "content", False)
            self.assertTrue(alias.is_symlink())

    def test_interrupted_tree_publication(self) -> None:
        """Retain an interrupted tree, refuse reuse and allow a fresh output."""
        from unittest.mock import patch

        from map_asset_publication import publish_tree, tree_inventory

        with TemporaryDirectory() as name:
            root = Path(name)
            stage = root / "stage"
            (stage / "tiles").mkdir(parents=True)
            (stage / "tiles/a.png").write_bytes(b"tile")
            (stage / "metadata.json").write_bytes(b"{}")
            output = root / "interrupted"
            args = ("tiles", ("metadata.json",), 3)
            with patch("map_asset_publication.os.fsync",
                       side_effect=OSError("fixture failure")):
                with self.assertRaises(OSError):
                    publish_tree(stage, output, False, *args)
            self.assertTrue(output.is_dir())
            self.assertFalse((output / "metadata.json").exists())
            partial = (output / "tiles/a.png").read_bytes()
            for check in (True, False):
                with self.assertRaises(ValueError):
                    publish_tree(stage, output, check, *args)
            self.assertEqual((output / "tiles/a.png").read_bytes(), partial)
            fresh = root / "fresh"
            publish_tree(stage, fresh, False, *args)
            self.assertEqual(tree_inventory(stage, *args),
                             tree_inventory(fresh, *args))
            publish_tree(stage, fresh, True, *args)

    def test_concurrent_publication(self) -> None:
        """Conflicting simultaneous publishers cannot mix or replace data."""
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from map_asset_publication import publish_header, publish_tree

        with TemporaryDirectory() as name:
            root = Path(name)
            for label in ("a", "b"):
                stage = root / label
                (stage / "tiles").mkdir(parents=True)
                for relative in ("tiles/tile.png", "metadata.json"):
                    (stage / relative).write_text(label)
            for kind in ("tree", "header"):
                for attempt in range(12):
                    target = root / f"{kind}-{attempt}"
                    barrier = Barrier(2)

                    def worker(label: str) -> str | None:
                        """Start together and report only completed publication."""
                        barrier.wait(timeout=5)
                        try:
                            if kind == "tree":
                                publish_tree(root / label, target, False,
                                             "tiles", ("metadata.json",), 2)
                            else:
                                publish_header(target, label, False)
                        except (OSError, ValueError):
                            return None
                        return label

                    with ThreadPoolExecutor(max_workers=2) as pool:
                        winners = [x for x in pool.map(worker, ("a", "b"))
                                   if x is not None]
                    self.assertEqual(len(winners), 1)
                    paths = [target / "tiles/tile.png", target / "metadata.json"] if kind == "tree" else [target]
                    for path in paths:
                        self.assertEqual(path.read_text(), winners[0])

    def test_publication_resource_bounds(self) -> None:
        """Reject excess file count, aggregate bytes and invalid layout."""
        from unittest.mock import patch

        from map_asset_publication import tree_inventory

        with TemporaryDirectory() as name:
            root = Path(name)
            (root / "tiles").mkdir()
            (root / "metadata.json").write_bytes(b"{}")
            (root / "tiles/a.png").write_bytes(b"1234")
            args = ("tiles", ("metadata.json",), 2)
            self.assertEqual(len(tree_inventory(root, *args)), 2)
            with patch("map_asset_publication.TREE_LIMIT", 5):
                with self.assertRaises(ValueError):
                    tree_inventory(root, *args)
            with self.assertRaises(ValueError):
                tree_inventory(root, "tiles", ("../metadata.json",), 2)
            (root / "tiles/b.png").write_bytes(b"extra")
            with self.assertRaises(ValueError):
                tree_inventory(root, *args)
            (root / "unrelated").mkdir()
            with self.assertRaises(ValueError):
                tree_inventory(root, "tiles", ("metadata.json",), 3)

    def test_dashboard_cache_contract(self) -> None:
        """Require reproducibility and a shared Run type for dashboard data."""
        script = ROOT / "scripts/generate-dashboard-map-runs.py"
        result = subprocess.run([sys.executable, str(script), "--check"],
                                cwd=ROOT, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, "Dashboard header drift")
        with TemporaryDirectory() as name:
            target = Path(name) / "dashboard.h"
            result = subprocess.run(
                [sys.executable, str(script), "--output", str(target)],
                cwd=ROOT, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(target.read_bytes(),
                             (ROOT / "include/usp_dashboard_map_runs.h").read_bytes())
            self.assertIn("using Run = usp_map_render_primitives::Run;",
                          target.read_text())

    def test_manifest_equivalence(self) -> None:
        """The docstring remediation leaves generated manifest unchanged."""
        with TemporaryDirectory() as name:
            root = Path(name)
            yaml = root / "input.yaml"
            output = root / "manifest.json"
            yaml.write_text('substitutions:\n  firmware_version: "1.2.3"\n')
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/generate-web-manifest.py"),
                 str(yaml), str(output)], capture_output=True, check=True,
                timeout=10)
            self.assertEqual(result.stdout.decode().strip(), str(output))
            self.assertEqual(json.loads(output.read_text()), {
                "name": "Ukraine Status Panel", "version": "1.2.3",
                "new_install_prompt_erase": True,
                "new_install_improv_wait_time": 30, "builds": [{
                    "chipFamily": "ESP32-S3", "parts": [{
                        "path": "firmware.factory.bin", "offset": 0}]}]})


def main() -> int:
    """Run the small isolated suite with standard unittest semantics."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(AuditTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() and result.testsRun == 21 else 1


if __name__ == "__main__":
    raise SystemExit(main())
