"""taskgen - Automated feature-development task factory for AI coding evaluation.

Pipeline:
  repo -> profiler (pin base SHA, baseline tests) ->
  feature miner (code-structure feasibility, seeded order) ->
  spec writer -> reference implementer -> test writer ->
  packager (Harbor 0.25 task dir) -> validator (7 gates, real test runs) ->
  dashboard (index.html + summary.json)
"""

from __future__ import annotations

import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from taskgen import __version__
from taskgen.builder import build_patch, compute_test_lists, write_package
from taskgen.features import CATALOG
from taskgen.miner import FeatureMiner
from taskgen.models import FeatureSpec
from taskgen.profiler import RepoProfiler, save_profile
from taskgen.util import EditError, default_python
from taskgen.validator import Validator


def _harbor_lint(task_dirs: List[Path]) -> Optional[Dict[str, Any]]:
    """Run ``harbor lint`` if Harbor is installed (static check, no Docker).

    ``shared-verifier`` is ignored on purpose: tests must run inside the
    agent's container to see its edits to /repo (SWE-bench style), and the
    hidden tests are only copied in at verification time.
    """
    exe = shutil.which("harbor")
    if not exe or not task_dirs:
        return None
    from taskgen.util import run

    res = run([exe, "lint", "--ignore", "shared-verifier", *map(str, task_dirs)], timeout=300)
    return {"ok": res.returncode == 0, "command": "harbor lint --ignore shared-verifier",
            "output": (res.stdout + res.stderr).strip()[-4000:]}


def generate(
    repo: Path,
    seed: int = 42,
    out: Path = Path("./task_packages"),
    count: int = 5,
    python: Optional[str] = None,
    upstream: Optional[Path] = None,
    llm_candidates: int = 0,
    llm_model: Optional[str] = None,
    only: Optional[List[str]] = None,
    min_kill_rate: float = 0.8,
    keep_failed: bool = True,
) -> Path:
    started = time.time()
    repo = Path(repo).resolve()
    out = Path(out).resolve()
    python = python or default_python()
    tasks_dir, reports_dir = out / "tasks", out / "reports"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    print(f"[taskgen {__version__}] Profiling repo: {repo}")
    profile = RepoProfiler(repo, python).profile()
    b = profile["baseline"]
    print(f"[taskgen] Base commit: {profile['base_commit']} {profile['tag']} "
          f"({profile['language']}/{profile['framework']})")
    print(f"[taskgen] Baseline suite: {b['passed']} passed, {b['skipped']} skipped, "
          f"{b['failed']} failed")
    save_profile(profile, out / "profile.json")

    candidates: List[FeatureSpec] = list(CATALOG)
    if llm_candidates:
        from taskgen.llm import propose_features

        print(f"[taskgen] Asking Claude for {llm_candidates} extra feature candidate(s)...")
        candidates += propose_features(repo, profile, llm_candidates, model=llm_model,
                                       existing=[c.slug for c in candidates])
    if only:
        candidates = [c for c in candidates if c.slug in only]

    print(f"[taskgen] Mining features (seed={seed}) from {len(candidates)} candidates...")
    mined = FeatureMiner(repo, seed=seed, upstream=upstream).mine(candidates, count + llm_candidates)
    for r in mined["rejected"]:
        print(f"[taskgen]   rejected {r['slug']}: {'; '.join(r['problems'])}")
    selected: List[FeatureSpec] = mined["selected"]
    print(f"[taskgen] Selected: {', '.join(s.slug for s in selected)}")

    results: List[Dict[str, Any]] = []
    for i, spec in enumerate(selected, 1):
        package_id = f"click-{spec.slug}"
        print(f"\n[taskgen] ({i}/{len(selected)}) {package_id}  [{spec.kind}]")
        entry: Dict[str, Any] = {"package_id": package_id, "slug": spec.slug,
                                 "title": spec.title, "kind": spec.kind,
                                 "difficulty": spec.difficulty, "source": spec.source}
        try:
            print("  implementing reference solution...")
            patch = build_patch(repo, spec.solution)
            print("  writing tests + computing fail_to_pass / pass_to_pass...")
            f2p, p2p, info = compute_test_lists(repo, spec, python)
            if not f2p:
                raise EditError(f"feature tests were not collected: {info}")
            print(f"  F2P={len(f2p)}  P2P={len(p2p)}")
            task_dir = write_package(tasks_dir / package_id, spec, profile, patch, f2p, p2p, seed)
            print("  validating:")
            report = Validator(repo, profile, python, min_kill_rate=min_kill_rate) \
                .validate(package_id, spec, task_dir)
        except EditError as exc:
            print(f"  ERROR: {exc}")
            entry.update(overall="rejected" if spec.source == "llm" else "error", error=str(exc))
            if (tasks_dir / package_id).exists():
                shutil.rmtree(tasks_dir / package_id)
            results.append(entry)
            continue

        rdir = reports_dir / package_id
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "validation_report.json").write_text(json.dumps(report.to_dict(), indent=2))
        status = {g.name: g.status for g in report.gates}
        entry.update(overall=report.overall, mutation_kill_rate=report.mutation_kill_rate,
                     gates=status, f2p=len(f2p), p2p=len(p2p),
                     duration_sec=round(report.duration_sec, 1),
                     task_dir=str(task_dir.relative_to(out)))
        results.append(entry)
        marks = " ".join("✓" if s == "pass" else ("-" if s == "skip" else "✗") for s in status.values())
        print(f"  gates: {marks}  mutation kill rate {report.mutation_kill_rate:.0%}  "
              f"=> {report.overall.upper()}")
        if report.overall != "pass" and spec.source == "llm":
            # Model proposals are only kept when they survive every gate.
            entry["overall"] = "rejected"
            shutil.rmtree(task_dir)
        elif report.overall != "pass" and not keep_failed:
            shutil.rmtree(task_dir)

    lint = _harbor_lint([tasks_dir / r["package_id"] for r in results
                         if (tasks_dir / r["package_id"]).exists()])
    if lint is not None:
        print(f"[taskgen] harbor lint: {'clean' if lint['ok'] else 'FINDINGS'}")
        if not lint["ok"]:
            print(lint["output"][-2000:])

    summary = {
        "generator": f"taskgen {__version__}",
        "harbor_lint": lint,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repo": profile["repo_name"], "repo_url": profile["repo_url"],
        "base_commit": profile["base_commit"], "tag": profile["tag"], "seed": seed,
        "baseline": {k: b[k] for k in ("total", "passed", "skipped", "failed")},
        "rejected_candidates": mined["rejected"],
        "tasks": results,
        "passed": sum(1 for r in results if r.get("overall") == "pass"),
        "duration_sec": round(time.time() - started, 1),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))

    from taskgen.dashboard import write_dashboard

    write_dashboard(out)
    print(f"\n[taskgen] {summary['passed']}/{len(results)} task packages passed all gates "
          f"in {summary['duration_sec']}s")
    print(f"[taskgen] Packages:  {tasks_dir}")
    print(f"[taskgen] Dashboard: {out / 'index.html'}")
    return out
