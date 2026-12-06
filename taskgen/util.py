"""Shell, filesystem and edit helpers."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from taskgen.models import Edit

ASSETS = Path(__file__).resolve().parent / "assets"
RUN_TESTS = ASSETS / "run_tests.py"

_IGNORE = shutil.ignore_patterns(
    ".git", "__pycache__", "*.pyc", ".pytest_cache", ".tox", "*.egg-info", "build", "dist"
)


class EditError(RuntimeError):
    pass


def run(cmd: List[str], cwd: Optional[Path] = None, timeout: int = 900,
        env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
        check=False, timeout=timeout, env=env,
    )


def git(args: List[str], cwd: Path) -> subprocess.CompletedProcess:
    return run(["git", *args], cwd=cwd)


def apply_edits(root: Path, edits: Iterable[Edit]) -> None:
    """Apply anchor edits; each anchor must occur exactly once."""
    for e in edits:
        path = root / e.file
        if not path.exists():
            raise EditError(f"{e.file}: file not found")
        text = path.read_text()
        count = text.count(e.find)
        if count != 1:
            snippet = e.find.strip().splitlines()[0][:70] if e.find.strip() else "<empty>"
            raise EditError(f"{e.file}: anchor found {count}x (need 1): {snippet!r}")
        path.write_text(text.replace(e.find, e.replace, 1))


def anchor_count(root: Path, edit: Edit) -> int:
    path = root / edit.file
    if not path.exists():
        return -1
    return path.read_text().count(edit.find)


class TempTree:
    """A throw-away copy of the base repository (without .git)."""

    def __init__(self, base: Path, label: str = "tree"):
        self._tmp = tempfile.TemporaryDirectory(prefix=f"taskgen-{label}-")
        self.path = Path(self._tmp.name) / "repo"
        shutil.copytree(base, self.path, ignore=_IGNORE)

    def apply_patch(self, patch_file: Path) -> None:
        res = run(["git", "apply", "--whitespace=nowarn", str(patch_file)], cwd=self.path)
        if res.returncode != 0:
            raise EditError(f"git apply failed: {res.stderr.strip()}")

    def cleanup(self) -> None:
        self._tmp.cleanup()

    def __enter__(self) -> "TempTree":
        return self

    def __exit__(self, *exc) -> None:
        self.cleanup()


def run_verifier(python: str, repo: Path, tests_dir: Path, only: str = "all",
                 shuffle_seed: Optional[int] = None, timeout: int = 900) -> dict:
    """Run the package's own run_tests.py against ``repo`` and return its JSON."""
    with tempfile.TemporaryDirectory(prefix="taskgen-out-") as out:
        out_file = Path(out) / "result.json"
        cmd = [python, str(tests_dir / "run_tests.py"), "--repo", str(repo),
               "--tests-dir", str(tests_dir), "--out", str(out_file), "--only", only]
        if shuffle_seed is not None:
            cmd += ["--shuffle-seed", str(shuffle_seed)]
        res = run(cmd, timeout=timeout)
        if not out_file.exists():
            return {"reward": None, "error": (res.stdout[-1500:] + res.stderr[-1500:]),
                    "outcomes": {}, "f2p_failed": [], "p2p_failed": [],
                    "f2p_passed": 0, "f2p_total": 0, "p2p_total": 0}
        data = json.loads(out_file.read_text())
        data["stdout_tail"] = res.stdout[-1500:]
        return data


def default_python() -> str:
    return sys.executable
