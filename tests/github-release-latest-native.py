#!/usr/bin/env python3
"""Validate future GitHub Release Latest policy with a fake gh executable."""

import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger
import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/release.yml"


def release_command():
    """Read the actual release step and verify preceding acceptance gates."""
    workflow = yaml.safe_load(WORKFLOW.read_text())
    release = workflow["jobs"]["release"]
    assert release["needs"] == "validation"
    assert workflow["concurrency"]["cancel-in-progress"] is False
    steps = release["steps"]
    acceptance = [step["run"] for step in steps if
                  step.get("name") == "Build release assets"][0]
    assert "--require-hardware-validated" in acceptance
    assert any(step.get("id") == "accepted_factory" for step in steps)
    publishing = steps[-1]
    assert publishing["name"] == "Create GitHub Release"
    assert "github.token" in publishing["env"]["GH_TOKEN"]
    assert "--verify-tag" in publishing["run"]
    return publishing["run"]


def simulate(script, tag, should_publish, expected_flag):
    """Run the publish shell using a mocked gh without GitHub access."""
    with TemporaryDirectory(prefix="usp-release-latest-") as temp:
        root = Path(temp)
        (root / "dist").mkdir()
        (root / "dist" / "sample.tar.gz").write_bytes(b"fake")
        gh = root / "gh"
        gh.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$GH_LOG\"\n")
        gh.chmod(0o700)
        env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}",
                   GH_TOKEN="test-only", RELEASE_TAG=tag,
                   GH_LOG=str(root / "arguments.txt"))
        result = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", script], cwd=root,
            env=env, capture_output=True, text=True, timeout=20)
        assert (result.returncode == 0) == should_publish
        output = root / "arguments.txt"
        assert output.exists() == should_publish
        if not should_publish:
            return
        args = output.read_text().splitlines()
        assert args[:3] == ["release", "create", tag]
        assert "--verify-tag" in args and "--generate-notes" in args
        assert expected_flag in args
        assert ("--latest" in args) != ("--latest=false" in args)
        assert ("--prerelease" in args) == (expected_flag == "--latest=false")


def main():
    """Test stable, development, release-candidate and invalid tags."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    script = release_command()
    simulate(script, "v0.115.416", True, "--latest")
    simulate(script, "v0.115.416-dev", True, "--latest=false")
    simulate(script, "v0.115.416-rc.2", True, "--latest=false")
    simulate(script, "v0.115.416-qa", False, "")
    simulate(script, "v0.115.416;touch pwned", False, "")
    logger.info("GITHUB_RELEASE_LATEST_NATIVE=PASS cases=5 no_real_release")


if __name__ == "__main__":
    main()
