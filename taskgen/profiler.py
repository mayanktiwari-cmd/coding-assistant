"""Stage 1 - repository profiler.

Pins the base commit (full 40-char SHA), checks the working tree is clean,
detects language / test runner / version, and runs the existing test suite
to prove the starting point is green.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any, Dict

from taskgen.util import RUN_TESTS, TempTree, git, run_verifier


class ProfileError(RuntimeError):
    pass


class RepoProfiler:
    def __init__(self, repo: Path, python: str):
        self.repo = repo.resolve()
        self.python = python

    def profile(self, run_baseline: bool = True) -> Dict[str, Any]:
        commit = self._base_commit()
        language = self._detect_language()
        profile: Dict[str, Any] = {
            "repo_path": str(self.repo),
            "base_commit": commit,
            "short_commit": commit[:12],
            "tag": self._tag(),
            "repo_url": self._remote_url(),
            "repo_name": self._repo_name(),
            "language": language,
            "framework": self._detect_framework(language),
            "version": self._detect_version(),
            "dirty_files": self._dirty_files(),
        }
        if profile["dirty_files"]:
            raise ProfileError(
                "Working tree has local modifications; tasks must start from an "
                f"unmodified commit: {profile['dirty_files'][:5]}"
            )
        if run_baseline:
            profile["baseline"] = self.run_baseline()
            if profile["baseline"]["failed"]:
                raise ProfileError(
                    f"Baseline test suite is not green at {commit[:12]}: "
                    f"{profile['baseline']['failed_tests'][:5]}"
                )
        return profile

    # -- git -------------------------------------------------------------------

    def _base_commit(self) -> str:
        res = git(["rev-parse", "HEAD"], self.repo)
        sha = res.stdout.strip()
        if res.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ProfileError(
                f"{self.repo} is not a git checkout; clone the starting repository "
                "and check out the chosen commit first."
            )
        return sha

    def _tag(self) -> str:
        res = git(["describe", "--tags", "--exact-match", "HEAD"], self.repo)
        return res.stdout.strip() if res.returncode == 0 else ""

    def _remote_url(self) -> str:
        res = git(["remote", "get-url", "origin"], self.repo)
        url = res.stdout.strip()
        return url or "https://github.com/pallets/click.git"

    def _repo_name(self) -> str:
        m = re.search(r"github\.com[:/]([^/]+/[^/.]+)", self._remote_url())
        return m.group(1) if m else self.repo.name

    def _dirty_files(self) -> list:
        res = git(["status", "--porcelain", "--untracked-files=no"], self.repo)
        return [line[3:] for line in res.stdout.splitlines() if line.strip()]

    # -- detection -------------------------------------------------------------

    def _detect_language(self) -> str:
        if (self.repo / "pyproject.toml").exists() or (self.repo / "setup.py").exists():
            return "python"
        if (self.repo / "package.json").exists():
            return "typescript"
        if (self.repo / "CMakeLists.txt").exists():
            return "cpp"
        return "unknown"

    def _detect_framework(self, language: str) -> str:
        if language == "python":
            text = (self.repo / "pyproject.toml").read_text(errors="ignore") \
                if (self.repo / "pyproject.toml").exists() else ""
            return "pytest" if "pytest" in text or (self.repo / "tests").is_dir() else "unittest"
        return {"typescript": "vitest", "cpp": "ctest"}.get(language, "unknown")

    def _detect_version(self) -> str:
        pyproject = self.repo / "pyproject.toml"
        if pyproject.exists():
            m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(), re.M)
            if m:
                return m.group(1)
        return ""

    # -- baseline --------------------------------------------------------------

    def run_baseline(self) -> Dict[str, Any]:
        """Run the full existing suite in a scratch copy and record outcomes."""
        with tempfile.TemporaryDirectory(prefix="taskgen-baseline-") as td, \
                TempTree(self.repo, "baseline") as tree:
            tests_dir = Path(td)
            (tests_dir / "run_tests.py").write_text(RUN_TESTS.read_text())
            (tests_dir / "fail_to_pass.json").write_text("[]")
            (tests_dir / "pass_to_pass.json").write_text("[]")
            result = run_verifier(self.python, tree.path, tests_dir)
        outcomes = result.get("outcomes", {})
        counts: Dict[str, int] = {}
        for o in outcomes.values():
            counts[o] = counts.get(o, 0) + 1
        failed = sorted(k for k, v in outcomes.items() if v in ("failed", "error"))
        return {
            "command": "pytest -q tests  (via tests/run_tests.py)",
            "total": len(outcomes),
            "passed": counts.get("passed", 0),
            "skipped": counts.get("skipped", 0),
            "failed": len(failed),
            "failed_tests": failed,
            "outcomes": outcomes,
            "error": result.get("error"),
        }


def save_profile(profile: Dict[str, Any], path: Path) -> None:
    slim = {k: v for k, v in profile.items() if k != "baseline"}
    slim["repo_path"] = Path(profile["repo_path"]).name  # no absolute local paths in outputs
    if "baseline" in profile:
        slim["baseline"] = {k: v for k, v in profile["baseline"].items() if k != "outcomes"}
    path.write_text(json.dumps(slim, indent=2))
