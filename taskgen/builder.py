"""Stages 3-5 + 7 - spec writer, reference implementer, test writer, packager.

Produces one Harbor 0.25 task directory per feature:

    <task>/
      instruction.md            only file the evaluated agent sees
      task.toml                 metadata incl. 40-char base_commit
      environment/Dockerfile    repo at base commit + deps + pytest
      solution/solve.sh         applies solution.patch (oracle agent)
      solution/solution.patch
      tests/test.sh             Harbor verifier entry point -> reward.txt
      tests/run_tests.py        reward computation (shared with local gates)
      tests/fail_to_pass.json   feature tests (SWE-bench style)
      tests/pass_to_pass.json   existing + new regression tests
      tests/files/tests/*.py    hidden test modules copied into the repo
"""

from __future__ import annotations

import difflib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from taskgen import __version__
from taskgen.models import FeatureSpec
from taskgen.util import RUN_TESTS, TempTree, apply_edits, run_verifier

PYTEST_VERSION = "8.3.4"


# --- reference implementer ---------------------------------------------------------

def build_patch(repo: Path, edits) -> str:
    """Apply anchor edits to a scratch copy and emit a git-applicable diff."""
    with TempTree(repo, "impl") as tree:
        apply_edits(tree.path, edits)
        chunks: List[str] = []
        for rel in sorted({e.file for e in edits}):
            before = (repo / rel).read_text().splitlines(keepends=True)
            after = (tree.path / rel).read_text().splitlines(keepends=True)
            if before == after:
                continue
            chunks.append(f"diff --git a/{rel} b/{rel}\n")
            chunks.extend(difflib.unified_diff(before, after, f"a/{rel}", f"b/{rel}", n=3))
        return "".join(chunks)


# --- test writer ------------------------------------------------------------------

def stage_tests_dir(dest: Path, spec: FeatureSpec, f2p: List[str], p2p: List[str]) -> None:
    files = dest / "files"
    (files / "tests").mkdir(parents=True, exist_ok=True)
    (files / spec.feature_test_file).write_text(spec.feature_tests.lstrip())
    (files / spec.regression_test_file).write_text(spec.regression_tests.lstrip())
    shutil.copyfile(RUN_TESTS, dest / "run_tests.py")
    (dest / "fail_to_pass.json").write_text(json.dumps(f2p, indent=2) + "\n")
    (dest / "pass_to_pass.json").write_text(json.dumps(p2p, indent=2) + "\n")


def compute_test_lists(repo: Path, spec: FeatureSpec, python: str) -> Tuple[List[str], List[str], Dict[str, Any]]:
    """Run the full suite on the base commit with the new tests installed.

    fail_to_pass = every test in the feature module (must all fail on base;
    gate 1 re-checks). pass_to_pass = every other test that passes on base,
    i.e. the existing suite plus the new regression module.
    """
    with tempfile.TemporaryDirectory(prefix="taskgen-lists-") as td, \
            TempTree(repo, "lists") as tree:
        stage_tests_dir(Path(td), spec, [], [])
        result = run_verifier(python, tree.path, Path(td))
    outcomes: Dict[str, str] = result.get("outcomes", {})
    feature_prefix = spec.feature_test_file + "::"
    f2p = sorted(k for k in outcomes if k.startswith(feature_prefix))
    p2p = sorted(k for k, v in outcomes.items() if v == "passed" and not k.startswith(feature_prefix))
    errors = sorted(k for k, v in outcomes.items() if v == "error")
    return f2p, p2p, {"collection_errors": errors, "error": result.get("error")}


# --- spec writer ------------------------------------------------------------------

def write_instruction(spec: FeatureSpec, profile: Dict[str, Any]) -> str:
    lines = [
        f"# {spec.title}",
        "",
        f"You are working in a checkout of `{profile['repo_name']}` "
        f"(version {profile.get('version') or 'unknown'}) located at `/repo`, at commit "
        f"`{profile['base_commit']}`. Implement the feature described below in the "
        "library source code.",
        "",
        "## Background",
        "",
        spec.summary,
        "",
        "## Public interface",
        "",
        spec.interface,
        "",
        "## Requirements",
        "",
    ]
    for r in spec.requirements:
        lines.append(f"- **{r.rid}.** {r.text}")
    lines += ["", "## Out of scope", ""]
    lines += [f"- {o}" for o in spec.out_of_scope]
    lines += [
        "",
        "## Constraints",
        "",
        "- All existing behaviour not mentioned above must stay the same; the existing test "
        "suite must keep passing.",
        "- Do not modify or delete existing tests. Your change will be checked with "
        "additional hidden tests that exercise the requirements above.",
        "- Use only the Python standard library and the project's existing dependencies.",
        "",
    ]
    return "\n".join(lines)


# --- packager ---------------------------------------------------------------------

def _toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_task_toml(spec: FeatureSpec, profile: Dict[str, Any], seed: int,
                    counts: Dict[str, int]) -> str:
    kw = ", ".join(_toml_str(k) for k in ["click", "python", "feature-development", spec.kind])
    return f"""schema_version = "1.4"
artifacts = []

[task]
name = {_toml_str("taskforge/click-" + spec.slug)}
version = "1.0.0"
description = {_toml_str(spec.title)}
authors = [{{ name = "TaskForge (taskgen {__version__})" }}]
keywords = [{kw}]

[metadata]
base_commit = {_toml_str(profile["base_commit"])}
base_tag = {_toml_str(profile.get("tag", ""))}
repo = {_toml_str(profile["repo_name"])}
repo_url = {_toml_str(profile["repo_url"])}
license = "BSD-3-Clause"
language = {_toml_str(profile["language"])}
test_runner = {_toml_str(profile["framework"])}
category = "feature-development"
feature_slug = {_toml_str(spec.slug)}
feature_kind = {_toml_str(spec.kind)}
difficulty = {_toml_str(spec.difficulty)}
source = {_toml_str(spec.source)}
generator = {_toml_str("taskgen " + __version__)}
seed = {seed}
fail_to_pass_count = {counts["f2p"]}
pass_to_pass_count = {counts["p2p"]}

[verifier]
timeout_sec = 900.0
environment_mode = "shared"

[agent]
timeout_sec = 3600.0

[environment]
build_timeout_sec = 900.0
cpus = 2
memory_mb = 4096
storage_mb = 10240
"""


def write_dockerfile(profile: Dict[str, Any]) -> str:
    return f"""FROM python:3.13-slim

RUN apt-get update \\
    && apt-get install -y --no-install-recommends git ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

# Repository pinned at the task's base commit ({profile.get('tag') or profile['short_commit']}).
RUN git clone {profile['repo_url']} /repo \\
    && cd /repo \\
    && git checkout --quiet {profile['base_commit']} \\
    && git config user.email "taskforge@example.invalid" \\
    && git config user.name "TaskForge"

WORKDIR /repo
RUN pip install --no-cache-dir -e . "pytest=={PYTEST_VERSION}"
"""


SOLVE_SH = """#!/bin/bash
# Oracle: apply the reference implementation to the repository.
set -euo pipefail
cd /repo
git apply --whitespace=nowarn /solution/solution.patch
echo "reference solution applied"
"""

TEST_SH = """#!/bin/bash
# Harbor verifier: install hidden tests, run feature + regression suites,
# write the reward to /logs/verifier/reward.txt.
#   any pass_to_pass failure -> 0.0, else share of passing fail_to_pass tests.
mkdir -p /logs/verifier
cd /repo
python /tests/run_tests.py \\
    --repo /repo \\
    --tests-dir /tests \\
    --out /logs/verifier/results.json \\
    --reward-file /logs/verifier/reward.txt
"""


def write_package(task_dir: Path, spec: FeatureSpec, profile: Dict[str, Any], patch: str,
                  f2p: List[str], p2p: List[str], seed: int) -> Path:
    if task_dir.exists():
        shutil.rmtree(task_dir)
    (task_dir / "environment").mkdir(parents=True)
    (task_dir / "solution").mkdir()
    (task_dir / "tests").mkdir()

    (task_dir / "instruction.md").write_text(write_instruction(spec, profile))
    (task_dir / "task.toml").write_text(
        write_task_toml(spec, profile, seed, {"f2p": len(f2p), "p2p": len(p2p)}))
    (task_dir / "environment" / "Dockerfile").write_text(write_dockerfile(profile))
    (task_dir / "solution" / "solution.patch").write_text(patch)
    for name, body in (("solution/solve.sh", SOLVE_SH), ("tests/test.sh", TEST_SH)):
        p = task_dir / name
        p.write_text(body)
        p.chmod(0o755)
    stage_tests_dir(task_dir / "tests", spec, f2p, p2p)
    return task_dir
