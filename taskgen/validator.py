"""Stage 6 - validator: 7 gates, each backed by real test executions.

Every gate runs the package's own tests/run_tests.py (the exact script Harbor
runs in Docker) against a fresh scratch copy of the base repository.

  1 feature_tests_fail_on_base   nop simulation: every F2P test fails, reward 0.0
  2 feature_tests_pass_with_patch oracle simulation: reference patch -> reward 1.0
  3 regression_existing_tests_pass all P2P tests pass before *and* after the patch
  4 mutation_kill_rate           broken variants of the solution are detected
  5 flakiness_5_runs             5 shuffled-order runs give identical results
  6 spec_to_test_traceability    every requirement is tested, every test cites
                                 a requirement, the spec does not leak the patch
  7 over_specification_second_solution an independent implementation also passes
"""

from __future__ import annotations

import ast
import re
import time
from pathlib import Path
from typing import Any, Dict, List

from taskgen.models import FeatureSpec, GateResult, ValidationReport
from taskgen.util import EditError, TempTree, apply_edits, run_verifier

FLAKY_RUNS = 5


class Validator:
    def __init__(self, repo: Path, profile: Dict[str, Any], python: str,
                 min_kill_rate: float = 0.8, log=print):
        self.repo = repo
        self.profile = profile
        self.python = python
        self.min_kill_rate = min_kill_rate
        self.log = log

    # ------------------------------------------------------------------------------

    def validate(self, package_id: str, spec: FeatureSpec, task_dir: Path) -> ValidationReport:
        started = time.time()
        tests_dir = task_dir / "tests"
        patch = task_dir / "solution" / "solution.patch"
        report = ValidationReport(package_id, self.profile["base_commit"], self.profile["repo_name"])

        base = self._run_tree(tests_dir)
        self.log("    gate 1  feature tests fail on base (nop)")
        report.gates.append(self._gate_fail_on_base(base))

        patched = self._run_tree(tests_dir, patch=patch)
        self.log("    gate 2  feature tests pass with reference patch (oracle)")
        report.gates.append(self._gate_pass_with_patch(patched))

        self.log("    gate 3  regression suite before/after")
        report.gates.append(self._gate_regression(base, patched))

        self.log(f"    gate 4  mutation testing ({len(spec.mutants)} mutants)")
        g4 = self._gate_mutation(spec, tests_dir, patch)
        report.gates.append(g4)
        report.mutation_kill_rate = g4.evidence.get("kill_rate", 0.0)

        self.log(f"    gate 5  flakiness ({FLAKY_RUNS} shuffled runs)")
        report.gates.append(self._gate_flakiness(tests_dir, patch))

        self.log("    gate 6  spec-to-test traceability + leakage")
        report.gates.append(self._gate_traceability(spec, task_dir))

        self.log("    gate 7  independent second solution (over-specification)")
        report.gates.append(self._gate_second_solution(spec, tests_dir))

        report.overall = "pass" if all(g.status == "pass" for g in report.gates) else "fail"
        report.duration_sec = time.time() - started
        return report

    # -- helpers ---------------------------------------------------------------------

    def _run_tree(self, tests_dir: Path, patch: Path = None, edits=None, only: str = "all",
                  shuffle_seed: int = None) -> Dict[str, Any]:
        with TempTree(self.repo, "gate") as tree:
            try:
                if patch is not None:
                    tree.apply_patch(patch)
                if edits:
                    apply_edits(tree.path, edits)
            except EditError as exc:
                return {"reward": None, "error": str(exc), "outcomes": {}, "f2p_failed": [],
                        "p2p_failed": [], "f2p_passed": 0, "f2p_total": 0, "p2p_total": 0}
            return run_verifier(self.python, tree.path, tests_dir, only=only,
                                shuffle_seed=shuffle_seed)

    @staticmethod
    def _summary(res: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "reward": res.get("reward"),
            "feature_passed": f"{res.get('f2p_passed', 0)}/{res.get('f2p_total', 0)}",
            "regression_failures": res.get("p2p_failed", [])[:20],
            "error": res.get("error"),
        }

    # -- gates -----------------------------------------------------------------------

    def _gate_fail_on_base(self, base: Dict[str, Any]) -> GateResult:
        outcomes = base.get("outcomes", {})
        f2p_total = base.get("f2p_total", 0)
        passing_on_base = [t for t, o in outcomes.items()
                           if o == "passed" and "/test_feature_" in t]
        ok = (base.get("reward") == 0.0 and f2p_total > 0 and not passing_on_base
              and base.get("f2p_passed", 1) == 0)
        ev = self._summary(base)
        ev.update(expected_reward=0.0, f2p_total=f2p_total,
                  feature_tests_passing_on_base=passing_on_base)
        return GateResult("feature_tests_fail_on_base", "pass" if ok else "fail", ev)

    def _gate_pass_with_patch(self, patched: Dict[str, Any]) -> GateResult:
        ok = patched.get("reward") == 1.0
        ev = self._summary(patched)
        ev.update(expected_reward=1.0, failing_feature_tests=patched.get("f2p_failed", []))
        return GateResult("feature_tests_pass_with_patch", "pass" if ok else "fail", ev)

    def _gate_regression(self, base: Dict[str, Any], patched: Dict[str, Any]) -> GateResult:
        before = base.get("p2p_failed", [])
        after = patched.get("p2p_failed", [])
        ok = base.get("reward") is not None and patched.get("reward") is not None \
            and not before and not after and base.get("p2p_total", 0) > 0
        return GateResult("regression_existing_tests_pass", "pass" if ok else "fail", {
            "pass_to_pass_total": base.get("p2p_total", 0),
            "failing_before_patch": before[:20],
            "failing_after_patch": after[:20],
            "baseline_suite": {k: self.profile.get("baseline", {}).get(k)
                               for k in ("total", "passed", "skipped", "failed")},
        })

    def _gate_mutation(self, spec: FeatureSpec, tests_dir: Path, patch: Path) -> GateResult:
        results: List[Dict[str, Any]] = []
        for m in spec.mutants:
            res = self._run_tree(tests_dir, patch=patch, edits=m.edits, only="f2p+new")
            if res.get("reward") is None and "anchor" in str(res.get("error", "")):
                status = "invalid"
            elif res.get("reward") is None:
                status = "killed"  # mutant broke import/collection
            else:
                status = "survived" if res["reward"] == 1.0 else "killed"
            killers = res.get("f2p_failed", [])[:5] + res.get("p2p_failed", [])[:5]
            results.append({"mutant": m.name, "description": m.description,
                            "status": status, "killed_by": killers,
                            "error": res.get("error") if status == "invalid" else None})
        valid = [r for r in results if r["status"] != "invalid"]
        killed = [r for r in valid if r["status"] == "killed"]
        rate = round(len(killed) / len(valid), 3) if valid else 0.0
        ok = bool(valid) and rate >= self.min_kill_rate and len(valid) == len(results)
        return GateResult("mutation_kill_rate", "pass" if ok else "fail", {
            "kill_rate": rate, "threshold": self.min_kill_rate,
            "mutants_injected": len(valid), "mutants_killed": len(killed),
            "invalid_mutants": len(results) - len(valid), "mutants": results,
        })

    def _gate_flakiness(self, tests_dir: Path, patch: Path) -> GateResult:
        runs, signatures = [], set()
        for seed in range(1, FLAKY_RUNS + 1):
            res = self._run_tree(tests_dir, patch=patch, only="f2p+new", shuffle_seed=seed)
            sig = tuple(sorted(res.get("outcomes", {}).items()))
            signatures.add(sig)
            runs.append({"shuffle_seed": seed, "reward": res.get("reward"),
                         "tests": len(res.get("outcomes", {}))})
        ok = len(signatures) == 1 and all(r["reward"] == 1.0 for r in runs)
        return GateResult("flakiness_5_runs", "pass" if ok else "fail", {
            "runs": FLAKY_RUNS, "distinct_outcome_sets": len(signatures),
            "flaky": 0 if len(signatures) == 1 else len(signatures) - 1, "details": runs,
        })

    def _gate_traceability(self, spec: FeatureSpec, task_dir: Path) -> GateResult:
        req_ids = [r.rid for r in spec.requirements]
        coverage: Dict[str, List[str]] = {rid: [] for rid in req_ids}
        untraced, unknown = [], []
        try:
            tree = ast.parse(spec.feature_tests)
        except SyntaxError as exc:
            return GateResult("spec_to_test_traceability", "fail", {"error": str(exc)})
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                doc = ast.get_docstring(node) or ""
                m = re.search(r"Covers:\s*([R0-9 ,]+)", doc)
                cited = re.findall(r"R\d+", m.group(1)) if m else []
                if not cited:
                    untraced.append(node.name)
                for rid in cited:
                    if rid in coverage:
                        coverage[rid].append(node.name)
                    else:
                        unknown.append(f"{node.name}->{rid}")
        uncovered = [rid for rid, tests in coverage.items() if not tests]

        # Leakage: no non-trivial added line of the reference patch may appear
        # verbatim in the instruction, and hidden test names must not appear.
        instruction = (task_dir / "instruction.md").read_text()
        patch = (task_dir / "solution" / "solution.patch").read_text()
        leaked = []
        for line in patch.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                code = line[1:].strip()
                if len(code) >= 30 and code in instruction:
                    leaked.append(code)
        mentions_tests = [n for n in ("test_feature_", "test_regression_", "fail_to_pass")
                          if n in instruction]
        ok = not uncovered and not untraced and not unknown and not leaked and not mentions_tests
        return GateResult("spec_to_test_traceability", "pass" if ok else "fail", {
            "requirements": len(req_ids), "coverage": coverage,
            "uncovered_requirements": uncovered, "tests_without_requirement": untraced,
            "unknown_requirement_refs": unknown, "leaked_solution_lines": leaked[:10],
            "instruction_mentions_hidden_tests": mentions_tests,
        })

    def _gate_second_solution(self, spec: FeatureSpec, tests_dir: Path) -> GateResult:
        if not spec.alt_solution:
            return GateResult("over_specification_second_solution", "skip",
                              {"note": "no independent solution available"})
        res = self._run_tree(tests_dir, edits=spec.alt_solution)
        ok = res.get("reward") == 1.0
        ev = self._summary(res)
        ev.update(failing_feature_tests=res.get("f2p_failed", []),
                  note="independent implementation with a different design; "
                       "failures indicate tests coupled to the reference internals")
        return GateResult("over_specification_second_solution", "pass" if ok else "fail", ev)
