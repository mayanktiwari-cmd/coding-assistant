"""Stage 2 - feature miner.

Checks every candidate blueprint against the actual code structure of the
repository at the base commit:

* every hook point (anchor) the reference solution edits must exist exactly once;
* the feature must not already exist (absent markers must not be present),
  which guarantees "generated features must not exist upstream" at this commit.

Feasible candidates are ordered with a seeded RNG so runs are repeatable and
different seeds give a different task order / subset.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Dict, List, Tuple

from taskgen.models import FeatureSpec
from taskgen.util import anchor_count


class FeatureMiner:
    def __init__(self, repo: Path, seed: int = 42, upstream: Path = None):
        self.repo = repo
        self.seed = seed
        # Optional newer snapshot (e.g. click main) used to prove the feature
        # has not been added upstream since the base commit.
        self.upstream = upstream

    def check(self, spec: FeatureSpec) -> Tuple[bool, List[str]]:
        problems: List[str] = []
        if self.upstream is not None:
            for m in spec.absent_markers:
                n = anchor_count(self.upstream, m)
                if n > 0:
                    problems.append(f"feature marker {m.find!r} exists upstream in {m.file}")
        for a in spec.anchors:
            n = anchor_count(self.repo, a)
            if n != 1:
                first = a.find.strip().splitlines()[0][:60]
                problems.append(f"hook point {a.file}:{first!r} found {n}x")
        for m in spec.absent_markers:
            n = anchor_count(self.repo, m)
            if n != 0:
                problems.append(f"feature marker {m.find!r} already present in {m.file} ({n}x)")
        if not spec.requirements:
            problems.append("no requirements")
        if not spec.mutants:
            problems.append("no mutants")
        return (not problems, problems)

    def mine(self, candidates: List[FeatureSpec], count: int) -> Dict[str, object]:
        accepted: List[FeatureSpec] = []
        rejected: List[Dict[str, object]] = []
        seen_kinds: Dict[str, int] = {}
        for spec in candidates:
            ok, problems = self.check(spec)
            if ok:
                accepted.append(spec)
                seen_kinds[spec.kind] = seen_kinds.get(spec.kind, 0) + 1
            else:
                rejected.append({"slug": spec.slug, "problems": problems})

        rng = random.Random(self.seed)
        rng.shuffle(accepted)
        # Prefer kind diversity: round-robin over feature kinds.
        by_kind: Dict[str, List[FeatureSpec]] = {}
        for s in accepted:
            by_kind.setdefault(s.kind, []).append(s)
        ordered: List[FeatureSpec] = []
        while any(by_kind.values()):
            for kind in sorted(by_kind, key=lambda k: rng.random()):
                if by_kind[kind]:
                    ordered.append(by_kind[kind].pop(0))
        return {"selected": ordered[:count], "rejected": rejected,
                "feasible": len(accepted)}
