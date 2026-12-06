"""Optional: ask Claude to propose *new* feature blueprints (``--llm N``).

The model returns blueprints in the same shape as the built-in catalog
(spec, anchor edits for a reference solution and an independent second
solution, mutants, hidden tests). Nothing it returns is trusted: every
proposal goes through the same miner checks and all 7 validation gates, and
is rejected if any gate fails.

Requires ``pip install anthropic`` and credentials (ANTHROPIC_API_KEY or an
``ant auth login`` profile).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from taskgen.models import Edit, FeatureSpec, Mutant, Requirement

DEFAULT_MODEL = "claude-opus-5-5"
SOURCE_FILES = ["src/click/core.py", "src/click/types.py", "src/click/decorators.py",
                "src/click/termui.py", "src/click/utils.py"]

SYSTEM = """You design feature-development tasks for evaluating AI coding agents on the \
pallets/click repository at a pinned commit. A task is a realistic NEW feature (never a bug \
fix) that a click maintainer could plausibly accept. You must produce a complete, \
machine-checkable blueprint. Your output is validated automatically by running the tests, so \
precision matters more than ambition."""

INSTRUCTIONS = """Propose {n} new feature blueprint(s) for click. Requirements:

1. Each feature must differ in behaviour from each other and from these existing tasks: {existing}.
   Vary the kind (new parameter, validation rule, interaction between parameters, dispatch, \
output/formatting, limit rule, ...).
2. The feature must NOT exist in the source below. List 1-2 `absent_markers` (identifier \
strings that only your implementation introduces) to prove it.
3. `solution` and `alt_solution` are lists of edits {{"file", "find", "replace"}}. `find` must be \
copied VERBATIM from the source below (including indentation) and must occur exactly once in \
that file; `replace` is the full replacement text. `alt_solution` must be a genuinely different \
design that satisfies the same requirements.
4. `mutants`: 5-8 deliberately broken variants, each {{"name", "description", "edits"}} where the \
edits apply on top of the REFERENCE solution (so `find` must match the patched text exactly once).
5. `feature_tests`: one pytest module (source code string). Every test must FAIL on the current \
source and PASS with the reference solution. Only touch new APIs inside test functions, never at \
module level. Each test's docstring must be exactly `Covers: R1` / `Covers: R2, R4` etc. Use \
`click.testing.CliRunner`. Tests must not depend on internals that the alt_solution does not share.
6. `regression_tests`: a small pytest module that passes both before and after (behaviour without \
the new feature is unchanged).
7. `requirements`: 4-7 items {{"rid": "R1", "text": ...}}, precise enough that the hidden tests \
follow from them (exact messages, exceptions, edge cases). Do not paste implementation code.
8. Never change `to_info_dict()` output or existing messages; the existing test suite must keep \
passing. Warnings are errors in this test suite.

Return ONLY a JSON array (no prose, no markdown fences) of objects with keys:
slug, title, kind, difficulty, summary, interface, requirements, out_of_scope, absent_markers \
(list of {{"file","find"}}), solution, alt_solution, mutants, feature_tests, regression_tests.

Example of one complete blueprint (already used - do not repeat it):
{example}

Source files:
{sources}
"""


def _example_blueprint() -> str:
    from taskgen.features import CATALOG

    spec = next(s for s in CATALOG if s.slug == "option-max-count")
    d = asdict(spec)
    d["absent_markers"] = [{"file": m["file"], "find": m["find"]} for m in d["absent_markers"]]
    for k in ("anchors", "source"):
        d.pop(k, None)
    return json.dumps(d, indent=1)


def _parse_json_array(text: str) -> List[Dict[str, Any]]:
    text = text.strip()
    attempts = [text]
    # Outer markdown fence (greedy: the JSON itself may contain ``` in strings).
    m = re.match(r"^```[a-zA-Z]*\s*\n(.*)\n```\s*$", text, re.S)
    if m:
        attempts.append(m.group(1))
    start, end = text.find("["), text.rfind("]")
    if start >= 0 and end > start:
        attempts.append(text[start:end + 1])
    for candidate in attempts:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return [data]
    raise ValueError("model response contained no parsable JSON array")


def _edits(items) -> List[Edit]:
    return [Edit(i["file"], i["find"], i.get("replace", "")) for i in items or []]


def blueprint_to_spec(d: Dict[str, Any]) -> FeatureSpec:
    slug = re.sub(r"[^a-z0-9-]+", "-", str(d["slug"]).lower()).strip("-")[:40] or "llm-feature"
    solution = _edits(d["solution"])
    return FeatureSpec(
        slug=slug,
        title=d["title"],
        kind=d.get("kind", "new_parameter"),
        difficulty=d.get("difficulty", "medium"),
        summary=d["summary"],
        interface=d["interface"],
        requirements=[Requirement(r["rid"], r["text"]) for r in d["requirements"]],
        out_of_scope=list(d.get("out_of_scope", [])),
        anchors=[Edit(e.file, e.find, "") for e in solution],
        absent_markers=_edits(d.get("absent_markers")),
        solution=solution,
        alt_solution=_edits(d.get("alt_solution")),
        mutants=[Mutant(m["name"], m.get("description", ""), _edits(m["edits"]))
                 for m in d.get("mutants", [])],
        feature_tests=d["feature_tests"],
        regression_tests=d.get("regression_tests") or "def test_placeholder_regression():\n    pass\n",
        source="llm",
    )


def propose_features(repo: Path, profile: Dict[str, Any], n: int,
                     model: Optional[str] = None, existing: Optional[List[str]] = None
                     ) -> List[FeatureSpec]:
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("--llm needs the Anthropic SDK: pip install anthropic") from exc

    sources = "\n\n".join(
        f"===== {rel} =====\n{(repo / rel).read_text()}"
        for rel in SOURCE_FILES if (repo / rel).exists())
    prompt = INSTRUCTIONS.format(n=n, existing=", ".join(existing or []),
                                 example=_example_blueprint(), sources=sources)

    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=model or DEFAULT_MODEL,
        max_tokens=64000,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        message = stream.get_final_message()

    if message.stop_reason == "refusal":
        print("[taskgen] Claude declined the request; continuing with the catalog only.")
        return []
    if message.stop_reason == "max_tokens":
        print("[taskgen] Claude's answer was cut off (max_tokens); continuing with the catalog only.")
        return []
    text = "".join(b.text for b in message.content if b.type == "text")

    specs: List[FeatureSpec] = []
    try:
        blueprints = _parse_json_array(text)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"[taskgen] Could not parse Claude's blueprints: {exc}")
        return []
    for bp in blueprints[:n]:
        try:
            spec = blueprint_to_spec(bp)
        except (KeyError, TypeError) as exc:
            print(f"[taskgen] Skipping malformed blueprint: missing {exc}")
            continue
        if spec.slug in (existing or []):
            spec.slug = f"{spec.slug}-llm"
        specs.append(spec)
    print(f"[taskgen] Claude proposed {len(specs)} blueprint(s): "
          f"{', '.join(s.slug for s in specs) or '-'}")
    return specs
