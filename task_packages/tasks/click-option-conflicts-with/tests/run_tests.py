#!/usr/bin/env python3
"""TaskForge verifier: runs feature + regression tests and computes the reward.

Shipped inside every task package as tests/run_tests.py. Harbor runs it from
tests/test.sh inside the task container; the TaskForge validator runs the very
same script locally, so local gates and Harbor grade identically.

Reward (Innodata Track 1 rules):
  * any pass_to_pass (regression) test failing or missing -> 0.0
  * otherwise -> share of fail_to_pass (feature) tests that pass
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
from pathlib import Path


class _Collector:
    """Minimal pytest plugin: records one outcome per test node id."""

    def __init__(self, shuffle_seed=None):
        self.outcomes = {}
        self.shuffle_seed = shuffle_seed

    def pytest_collection_modifyitems(self, session, config, items):
        if self.shuffle_seed is not None:
            random.Random(self.shuffle_seed).shuffle(items)

    def pytest_runtest_logreport(self, report):
        nodeid = report.nodeid
        if report.when == "call" or report.outcome != "passed":
            if report.failed:
                outcome = "failed"
            elif report.skipped:
                outcome = "skipped"
            else:
                outcome = "passed"
            prev = self.outcomes.get(nodeid)
            # failures in setup/teardown win over a passing call
            if prev != "failed":
                self.outcomes[nodeid] = outcome

    def pytest_collectreport(self, report):
        if report.failed:
            self.outcomes[report.nodeid or "<collection>"] = "error"


def install_tests(repo: Path, tests_dir: Path) -> list:
    """Copy hidden test modules into the repository's tests/ folder."""
    installed = []
    src = tests_dir / "files"
    if src.is_dir():
        for f in sorted(src.rglob("*.py")):
            rel = f.relative_to(src)
            dest = repo / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dest)
            installed.append(str(rel))
    return installed


def compute_reward(outcomes: dict, f2p: list, p2p: list) -> dict:
    p2p_failed = [t for t in p2p if outcomes.get(t, "missing") not in ("passed", "skipped")]
    f2p_passed = [t for t in f2p if outcomes.get(t) == "passed"]
    if p2p_failed:
        reward = 0.0
    elif not f2p:
        reward = 1.0
    else:
        reward = len(f2p_passed) / len(f2p)
    return {
        "reward": round(reward, 4),
        "f2p_total": len(f2p),
        "f2p_passed": len(f2p_passed),
        "f2p_failed": sorted(set(f2p) - set(f2p_passed)),
        "p2p_total": len(p2p),
        "p2p_failed": p2p_failed,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.environ.get("TASK_REPO", "/repo"))
    ap.add_argument("--tests-dir", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--out", help="write per-test outcomes + reward JSON here")
    ap.add_argument("--reward-file", help="write the float reward here")
    ap.add_argument("--only", choices=["all", "f2p", "f2p+new"], default="all",
                    help="restrict which tests are run (all = full suite)")
    ap.add_argument("--shuffle-seed", type=int, default=None)
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve()
    tests_dir = Path(args.tests_dir).resolve()
    f2p = json.loads((tests_dir / "fail_to_pass.json").read_text())
    p2p = json.loads((tests_dir / "pass_to_pass.json").read_text())

    install_tests(repo, tests_dir)

    os.chdir(repo)
    if (repo / "src").is_dir():
        src = str(repo / "src")
        sys.path.insert(0, src)
        # subprocess-based tests (e.g. test_imports) must see the same code
        os.environ["PYTHONPATH"] = os.pathsep.join(
            p for p in (src, os.environ.get("PYTHONPATH", "")) if p)

    import pytest  # imported late so sys.path points at the repo under test

    if args.only == "f2p":
        targets = sorted({t.split("::")[0] for t in f2p})
    elif args.only == "f2p+new":
        new_files = {t.split("::")[0] for t in p2p if "/test_regression_" in t}
        targets = sorted({t.split("::")[0] for t in f2p} | new_files)
    else:
        targets = ["tests"]

    collector = _Collector(args.shuffle_seed)
    try:
        exit_code = pytest.main(
            ["-q", "--tb=short", "-p", "no:cacheprovider", "-p", "no:randomly", *targets],
            plugins=[collector],
        )
    except Exception as exc:  # pragma: no cover - environment crash
        print(f"[run_tests] pytest crashed: {exc!r}", file=sys.stderr)
        exit_code = -1

    if args.only != "all":
        # Only the selected subset ran; regression set is judged on that subset.
        p2p = [t for t in p2p if t.split("::")[0] in targets]

    result = compute_reward(collector.outcomes, f2p, p2p)
    result["pytest_exit_code"] = int(exit_code)
    result["outcomes"] = collector.outcomes

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True))
    if args.reward_file:
        Path(args.reward_file).parent.mkdir(parents=True, exist_ok=True)
        Path(args.reward_file).write_text(f"{result['reward']}\n")

    print(
        f"[run_tests] reward={result['reward']} "
        f"feature={result['f2p_passed']}/{result['f2p_total']} "
        f"regression_failures={len(result['p2p_failed'])}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
