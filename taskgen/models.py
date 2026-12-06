"""Data models shared by every pipeline stage."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass
class Edit:
    """Replace exactly one occurrence of ``find`` with ``replace`` in ``file``.

    Anchor-based edits (instead of hand-written diffs) keep the reference
    solution robust: the unified diff is produced by ``git diff`` after the
    edits are applied, so line numbers are always correct for the pinned
    base commit.
    """

    file: str
    find: str
    replace: str


@dataclass
class Mutant:
    """A deliberately broken variant of the reference solution.

    Edits are applied on top of the *patched* tree. A good feature test suite
    must fail for every mutant ("kill" it).
    """

    name: str
    description: str
    edits: List[Edit]


@dataclass
class Requirement:
    rid: str  # "R1", "R2", ...
    text: str


@dataclass
class FeatureSpec:
    """Everything needed to turn one feature idea into a validated task."""

    slug: str  # short id, e.g. "group-command-aliases"
    title: str
    kind: str  # new_parameter | validation_rule | interaction | dispatch | ...
    difficulty: str  # easy | medium | hard
    summary: str  # one paragraph motivation, no implementation details
    interface: str  # public API the implementer must provide (markdown)
    requirements: List[Requirement]
    out_of_scope: List[str]
    # Code-structure checks the miner runs against the repository:
    # every anchor must exist (hook points) and every absent marker must not
    # (the feature does not already exist upstream at this commit).
    anchors: List[Edit]
    absent_markers: List[Edit]
    solution: List[Edit]
    alt_solution: List[Edit]  # independent second implementation (gate 7)
    mutants: List[Mutant]
    feature_tests: str  # pytest module, fail-to-pass
    regression_tests: str  # pytest module, pass-to-pass (behaviour w/o feature)
    source: str = "catalog"  # catalog | llm

    @property
    def feature_test_file(self) -> str:
        return f"tests/test_feature_{self.slug.replace('-', '_')}.py"

    @property
    def regression_test_file(self) -> str:
        return f"tests/test_regression_{self.slug.replace('-', '_')}.py"


@dataclass
class GateResult:
    name: str
    status: str  # "pass" | "fail" | "skip"
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidationReport:
    package_id: str
    base_commit: str
    repo: str
    gates: List[GateResult] = field(default_factory=list)
    mutation_kill_rate: float = 0.0
    overall: str = "fail"
    duration_sec: float = 0.0
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def gate(self, name: str) -> Optional[GateResult]:
        for g in self.gates:
            if g.name == name:
                return g
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "package_id": self.package_id,
            "base_commit": self.base_commit,
            "repo": self.repo,
            "overall": self.overall,
            "mutation_kill_rate": self.mutation_kill_rate,
            "duration_sec": round(self.duration_sec, 2),
            "generated_at": self.generated_at,
            "gates": [asdict(g) for g in self.gates],
        }
