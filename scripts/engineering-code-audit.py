#!/usr/bin/env python3
"""Audit Python source without importing or executing inspected modules."""

import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
from typing import Any

from loguru import logger

LIMIT = 2 * 1024 * 1024
MAX_FILES = 10000
KEYS = ("path", "symbol", "rule", "detail")
SCHEMA = "usp-python-audit-v1"
MAX_FINDINGS = 200000
BASELINE_FIELDS = {"schema", "reviewed", "scope", "missing_paths", "findings"}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
CLASSES = (ast.ClassDef,)


def _read(path: Path, limit: int = LIMIT) -> bytes:
    """Read a bounded regular file and reject changing observations."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("Unsafe or oversized input file")
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > limit
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Input changed during inspection")
    return raw


def _paths(root: Path) -> tuple[list[str], list[str]]:
    """Inventory current tracked and nonignored untracked Python paths."""
    command = ["git", "ls-files", "-co", "--exclude-standard", "-z"]
    result = subprocess.run(command, cwd=root, check=True,
                            capture_output=True, timeout=30)
    names = sorted({os.fsdecode(x) for x in result.stdout.split(b"\0")
                    if x.endswith(b".py")})
    if len(names) > MAX_FILES:
        raise ValueError("Source inventory exceeds reviewed bound")
    present, missing = [], []
    for name in names:
        path = root / name
        if not path.exists() and not path.is_symlink():
            missing.append(name)
        elif path.resolve() != path.absolute() or path.is_symlink():
            raise ValueError("Symlink in source inventory")
        else:
            present.append(name)
    return present, missing


def _finding(path: str, symbol: str, node: ast.AST,
             rule: str, detail: str) -> dict[str, Any]:
    """Use stable identity with a separate display location."""
    return {"path": path, "symbol": symbol, "line": node.lineno,
            "rule": rule, "detail": detail}


def _parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    """Include positional, keyword-only, variadic and constructor inputs."""
    args = node.args
    result = args.posonlyargs + args.args + args.kwonlyargs
    return result + [x for x in (args.vararg, args.kwarg) if x is not None]


def _inspect(node: ast.AST, path: str, symbol: str,
             public: bool) -> list[dict[str, Any]]:
    """Check the agreed docstring, annotation and physical-line rules."""
    findings = []
    def add(rule: str, detail: str) -> None:
        findings.append(_finding(path, symbol, node, rule, detail))
    if public and not ast.get_docstring(node):
        add("DOC", "missing public docstring")
    if isinstance(node, FUNCTIONS):
        if node.end_lineno - node.lineno + 1 > 40:
            add("LEN", "function exceeds 40 physical lines")
        if public:
            for arg in _parameters(node):
                if arg.arg not in ("self", "cls") and arg.annotation is None:
                    add("ANN", "missing parameter annotation: " + arg.arg)
            if node.returns is None:
                add("ANN", "missing return annotation")
    return findings


def _walk(node: ast.AST, path: str, parents: tuple[str, ...] = (),
          public_parent: bool = True) -> list[dict[str, Any]]:
    """Keep nested qualified names and include public constructors."""
    findings = []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, FUNCTIONS + CLASSES):
            qualified = parents + (child.name,)
            public = public_parent and (
                not child.name.startswith("_") or child.name == "__init__")
            findings.extend(_inspect(child, path, ".".join(qualified), public))
            findings.extend(_walk(child, path, qualified, public))
        else:
            findings.extend(_walk(child, path, parents, public_parent))
    return findings


def audit(root: Path) -> dict[str, Any]:
    """Return exact source inventory, findings and parse failures."""
    present, missing = _paths(root)
    inventory, findings, errors = [], [], []
    for name in present:
        try:
            raw = _read(root / name)
            inventory.append({"path": name, "bytes": len(raw),
                              "sha256": sha256(raw).hexdigest()})
            findings.extend(_walk(ast.parse(raw, filename=name), name))
        except (SyntaxError, OSError, ValueError, RecursionError) as error:
            errors.append({"path": name, "kind": type(error).__name__})
    return {"schema": SCHEMA, "source_count": len(present),
            "inventory": inventory, "missing_paths": missing,
            "findings": findings, "errors": errors}


def _identity(rows: list[dict[str, Any]]) -> Counter[tuple[str, ...]]:
    """Preserve multiplicity; never use line or total as identity."""
    return Counter(tuple(row[key] for key in KEYS) for row in rows)


def _delta(counter: Counter[tuple[str, ...]]) -> list[dict[str, Any]]:
    """Serialize multiset differences deterministically."""
    return [{**dict(zip(KEYS, key)), "count": count}
            for key, count in sorted(counter.items())]


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate JSON keys before interpreting the baseline."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate baseline JSON key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    """Reject nonstandard JSON constants."""
    raise ValueError("Nonstandard JSON constant")


def _valid_path(value: Any) -> bool:
    """Require a canonical relative Python path within the audit scope."""
    if not isinstance(value, str) or not value or len(value) > 4096:
        return False
    path = PurePosixPath(value)
    return (not path.is_absolute() and str(path) == value
            and ".." not in path.parts and path.suffix == ".py"
            and all(ord(char) >= 32 and ord(char) != 127 for char in value)
            and chr(92) not in value)


def _valid_finding(row: Any) -> bool:
    """Validate exact identity fields and the currently supported rule set."""
    if type(row) is not dict or set(row) != set(KEYS):
        return False
    if any(type(row[key]) is not str or not row[key] for key in KEYS):
        return False
    if not _valid_path(row["path"]) or len(row["symbol"]) > 4096:
        return False
    if not all(part.isidentifier() for part in row["symbol"].split(".")):
        return False
    rule, detail = row["rule"], row["detail"]
    if rule == "DOC":
        return detail == "missing public docstring"
    if rule == "LEN":
        return detail == "function exceeds 40 physical lines"
    prefix = "missing parameter annotation: "
    return rule == "ANN" and (detail == "missing return annotation"
           or (detail.startswith(prefix) and detail[len(prefix):].isidentifier()))


def validate_baseline(value: Any) -> None:
    """Fail closed on invalid schema, paths, rules or missing inventory."""
    if type(value) is not dict or set(value) != BASELINE_FIELDS:
        raise ValueError("Invalid baseline fields")
    if (value["schema"] != SCHEMA or type(value["reviewed"]) is not bool
            or type(value["scope"]) is not str
            or not 0 < len(value["scope"].strip()) <= 1024):
        raise ValueError("Incompatible baseline schema")
    findings, missing = value["findings"], value["missing_paths"]
    if (type(findings) is not list or len(findings) > MAX_FINDINGS
            or not all(_valid_finding(row) for row in findings)):
        raise ValueError("Invalid baseline findings")
    if (type(missing) is not list or len(missing) > MAX_FILES
            or not all(_valid_path(path) for path in missing)
            or len(missing) != len(set(missing))):
        raise ValueError("Invalid missing-path inventory")
    # Duplicate finding identities are valid and retain exact multiplicity.


def load_baseline(path: Path) -> dict[str, Any]:
    """Read strict bounded JSON and validate before comparison."""
    value = json.loads(_read(path, 32 * LIMIT), object_pairs_hook=_unique,
                       parse_constant=_reject_constant)
    validate_baseline(value)
    return value


def compare(report: dict[str, Any],
            baseline: dict[str, Any]) -> dict[str, Any]:
    """Reject additions and require removal of resolved debt entries."""
    validate_baseline(baseline)
    current = _identity(report["findings"])
    expected = _identity(baseline["findings"])
    missing = set(report.get("missing_paths", []))
    prior_missing = set(baseline.get("missing_paths", []))
    return {"new_missing": sorted(missing - prior_missing),
            "restored_paths": sorted(prior_missing - missing),
            "new": _delta(current - expected),
            "resolved": _delta(expected - current),
            "baseline_reviewed": baseline.get("reviewed") is True}


def main() -> int:
    """Exit 0 clean/reviewed match, 1 debt or delta, 2 invalid evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.root.resolve())
        report["reviewed"] = False
        if args.baseline:
            report["delta"] = compare(report, load_baseline(args.baseline))
        delta = report.get("delta", {})
        code = 2 if report["errors"] else int(bool(
            (report["findings"] or report["missing_paths"])
            and not delta.get("baseline_reviewed")
            or delta.get("new") or delta.get("resolved")
            or delta.get("new_missing") or delta.get("restored_paths")
            or report["missing_paths"] and not args.baseline))
        report["exit_code"] = code
        with args.output.open("x") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
        logger.info("ENGINEERING_AUDIT={} files={} findings={} errors={}",
                    "PASS" if code == 0 else "REVIEW",
                    report["source_count"], len(report["findings"]),
                    len(report["errors"]))
        return code
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        logger.error("ENGINEERING_AUDIT=INVALID_INPUT_OR_EXECUTION")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
