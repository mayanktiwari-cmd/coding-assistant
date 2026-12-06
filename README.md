# TaskForge (`taskgen`)

**Team:** taskforge  
**Leader:** [Leader Name]  
**Event:** Innodata AI Hackathon 2026 — Track 1  
**Repo:** https://github.com/mayanktiwari-cmd/coding-assistant.git

---

## Problem Statement (PS)

The Innodata AI Hackathon Track 1 asks teams to build **one reusable strategy for generating realistic feature-development tasks** suitable for evaluating AI coding systems.

### What we need to produce

Given any working software repository, our system must automatically create **task packages** that contain:

1. **Clear, achievable requirements** — what the new feature should do, its public interface/signature, edge cases, and what must NOT change
2. **A reference implementation** — the correct code solution, written as a patch against a pinned repository version
3. **Tests** — feature tests (verify the new feature works) AND regression tests (verify existing functionality still works)
4. **Starting repository version** — the exact commit SHA, so the task is fully reproducible
5. **Conformance to the Harbor v0.25 task interface** — the standardized package format required by the organizers

### The validation requirement (the hard part)

It is not enough for an LLM to "write a test and the test passes." Every task package must be **proven correct by evidence**, with all 7 validation gates passing:

| # | Gate | What it proves |
|---|------|---------------|
| 1 | Feature tests fail on base repo | The tests really detect the missing feature (nop reward = 0.0) |
| 2 | Feature tests pass with reference patch | The requirements are achievable (oracle reward = 1.0) |
| 3 | Existing tests pass before AND after | Nothing is broken — regression protection |
| 4 | Mutation testing | Deliberately injected bugs are caught by the tests |
| 5 | Flakiness | 5 runs in shuffled order give identical results |
| 6 | Traceability & leakage | Every requirement maps to a test; no test names leaked in instructions |
| 7 | Over-specification | A second independent solution also passes — tests check behavior, not one implementation's internals |

Tasks that fail any gate are rejected or regenerated. No package is ever hand-edited.

---

## Solution Overview

**TaskForge** is a Python CLI pipeline (`taskgen`) that automates the entire task factory end-to-end. Given a local clone of a repository, it produces Harbor 0.25-compliant task packages, and every package is proven valid by real test runs before it is kept.

### The 7-stage pipeline

```
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 1: REPO PROFILER                                             │
│  • Pins the base commit SHA                                         │
│  • Detects language, framework, dependencies                        │
│  • Runs the existing test suite (baseline)                          │
│  • Emits a Dockerfile for reproducible execution                    │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 2: FEATURE MINER                                             │
│  • Scans code structure for realistic feature candidates            │
│  • Verifies every anchor (edit point) exists exactly once           │
│  • Checks features don't already exist upstream                     │
│  • Seeded RNG for repeatable, diverse task order                    │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 3: SPEC WRITER                                               │
│  • Writes instruction.md (what the AI agent sees)                   │
│  • Background, public interface, requirements R1..Rn                │
│  • Out-of-scope items and constraints                               │
│  • Does NOT leak implementation or test names                       │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 4: REFERENCE IMPLEMENTER                                     │
│  • Writes the reference solution as a unified-diff patch            │
│  • Anchors verified to match exactly once; git apply confirmed      │
│  • Also produces an independent second solution (for gate 7)        │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 5: TEST WRITER                                               │
│  • Derives fail_to_pass.json (fail before, pass after)              │
│  • Derives pass_to_pass.json (pass before and after)                │
│  • Test lists computed from actual execution outcomes               │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 6: VALIDATOR (the USP)                                       │
│  • Runs all 7 gates with REAL tests in fresh scratch copies         │
│  • Rejects and retries any failing task                             │
│  • Records per-gate evidence: rewards, mutants killed, flakiness    │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 7: PACKAGER                                                  │
│  • Emits Harbor 0.25 task directory: task.toml, Dockerfile,         │
│    instruction.md, solution.patch, tests/, validation_report.json   │
└─────────────────────────────────────────────────────────────────────┘
```

### Architecture diagram (three layers)

```
┌─────────────────────────────────────────────────────────────────┐
│                     DELIVERY LAYER                              │
│  ┌─────────────────┐  ┌─────────────────┐                       │
│  │    Packager     │  │   Dashboard     │                       │
│  │  task.toml      │  │  index.html     │                       │
│  │  Dockerfile     │  │  gate badges    │                       │
│  │  solution.patch │  │  patch diff     │                       │
│  │  tests/         │  │  validation     │                       │
│  └─────────────────┘  └─────────────────┘                       │
└─────────────────────────────────────────────────────────────────┘
                              ▲
                              │
┌─────────────────────────────────────────────────────────────────┐
│                   VERIFICATION LAYER                            │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐ │
│  │   Docker        │  │    pytest       │  │   Mutation      │ │
│  │   sandbox       │  │   test runner   │  │   engine        │ │
│  │  Harbor 0.25    │  │  7 validation   │  │  (mutants       │ │
│  │   framework     │  │   gates         │  │   killed)       │ │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              ▲
                              │
┌─────────────────────────────────────────────────────────────────┐
│                    GENERATION LAYER                             │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐ │
│  │  Spec Writer    │  │ Reference       │  │   Test Writer   │ │
│  │  (instruction)  │  │ Implementer     │  │  (feature +     │ │
│  │                 │  │  (solution      │  │   regression)   │ │
│  │                 │  │   patch)        │  │                 │ │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              ▲
                              │
                    ┌─────────┴─────────┐
                    │   Input:          │
                    │   Software Repo   │
                    │   (e.g. click)    │
                    └───────────────────┘
```

**Language:** Python  
**LLM Agents:** Claude Code API (optional, for extra feature candidates)

---

## Technologies Used

| Category | Technology | Purpose |
|----------|-----------|---------|
| Pipeline language | Python (≥3.10) | Core CLI and all pipeline stages |
| Containerization | Docker | Reproducible, isolated task execution |
| Test runner | pytest | The repository's native test framework |
| Evaluation framework | Harbor v0.25 | Standardized task interface and execution |
| Mutation testing | Custom AST mutator | Injects bugs to validate test quality |
| LLM API | Claude Code / Anthropic SDK | Optional: extra feature candidate generation |
| Multimodal LLM | Claude API | Optional: multimodal feature proposals |
| Dashboard | FastAPI / Streamlit | Web interface for task inspection |
| Package format | task.toml | Harbor 0.25 schema 1.4 compliant metadata |
| Version control | Git | Base commit pinning, patch generation |

---

## Key Design Decisions

1. **Anchor-based edits instead of hand-written diffs.** Every patch edit point is verified to exist exactly once in the base commit. `git apply` is part of gate 2, so a patch that doesn't apply is rejected.

2. **Tests derived from execution.** `fail_to_pass` and `pass_to_pass` are measured by actually running tests, not declared. During development this caught a weak test: a `TypeError` check that also passed on the base because any unknown keyword already raises `TypeError`.

3. **Independent second solution for every task (gate 7).** Each alternative takes a different design route. This guards against tests that pin the reference's internals. During development it caught a bug in one alternative where `type` was shadowed by an argument.

4. **Mutation testing by hand-designed semantic mutants** (7–8 per task), not generic operator flipping. Every mutant encodes a plausible wrong implementation an agent might write (e.g., "check `ctx.params` instead of parsed opts", "count flattened values", "skip the check for missing files"). All 36 mutants are killed across 5 tasks.

5. **Traceability through `Covers: Rn` docstrings.** Cheap to parse with `ast`, and readers can see which requirement each test satisfies.

6. **No modification of existing repo tests.** Hidden tests are added as new modules under `tests/`. The existing suite is the regression set.

---

## Results

We ran the pipeline against **pallets/click 8.1.8** (`934813e4d421071a1b3db3973c02fe2721359a6e`):

### Summary
- **5 / 5 task packages passed all 7 gates**
- **100% mean mutation kill rate** (all 36 mutants killed)
- **nop = 0.0, oracle = 1.0** for all 5 tasks (verified in Docker, 10/10 runs)
- **Pipeline wall time: ~38 seconds**
- **harbor lint: clean**

### Per-task results

| Task | Kind | Feature Tests (F2P) | Regression Tests (P2P) | Mutants Killed | Result |
|------|------|---------------------|------------------------|----------------|--------|
| click-group-command-aliases | dispatch | 13 | 629 | 7/7 | PASS |
| click-option-conflicts-with | interaction | 10 | 629 | 7/7 | PASS |
| click-intrange-step | validation rule | 14 | 630 | 7/7 | PASS |
| click-path-allowed-extensions | new type parameter | 15 | 629 | 8/8 | PASS |
| click-option-max-count | limit rule | 11 | 629 | 7/7 | PASS |

None of these features exist in click 8.1.8 or in current upstream `main` (8.6.0.dev). The pipeline checks this itself via `--upstream`.

---

## Quick Start

### Prerequisites
- Python ≥ 3.10
- git
- Docker and Harbor (only needed for official Harbor nop/oracle runs)

### Installation

```bash
# Clone click 8.1.8 (the version the feature catalog targets)
git clone --branch 8.1.8 https://github.com/pallets/click.git click-main

# Install taskgen
cd coding-assistant
python3 -m venv .venv
.venv/bin/pip install -e .
```

### Generate task packages

```bash
.venv/bin/python -m taskgen generate click-main task_packages --count 5 --seed 42
```

Then open `task_packages/index.html` to view the dashboard.

### CLI options

| Option | Effect |
|--------|--------|
| `--seed N` | Repeatable task order (default 42). Same seed = byte-identical task folders. |
| `--count N` | How many catalog tasks to build (default 5). |
| `--only SLUG ...` | Build only these features. |
| `--upstream PATH` | A newer snapshot of the repo; features already present there are rejected. |
| `--llm N` | Ask Claude for N extra feature blueprints (needs `ANTHROPIC_API_KEY`). |
| `--min-kill-rate X` | Mutation gate threshold (default 0.8). |

### Other commands

```bash
python -m taskgen list              # Print the feature catalog
python -m taskgen dashboard task_packages  # Rebuild the HTML report
```

---

## Output Layout

```
task_packages/
  index.html                  Dashboard: tasks, gate evidence, instructions, patches
  summary.json                Machine-readable run summary
  profile.json                Base commit, tag, language, baseline test results
  reports/<task>/             Per-gate validation evidence
    validation_report.json
  tasks/<task>/               One Harbor task package
    instruction.md            The only file the evaluated agent sees
    task.toml                 Metadata; base_commit = full 40-char SHA
    environment/Dockerfile    Reproducible container (python:3.13-slim + click + pytest)
    solution/solve.sh         Oracle: applies solution.patch
    solution/solution.patch   Reference implementation diff
    tests/test.sh             Verifier entry point
    tests/run_tests.py        Installs hidden tests, runs pytest, computes reward
    tests/fail_to_pass.json   Feature tests (fail before, pass after)
    tests/pass_to_pass.json   Regression tests (pass before and after)
    tests/files/tests/*.py    Hidden test modules
```

### Reward model
Any `pass_to_pass` failure gives **0.0**. Otherwise the reward is the share of `fail_to_pass` tests that pass. Harbor and the local gates run the same `run_tests.py`, so they grade identically.

### Running the official Harbor matrix
Requires Docker and `pip install "harbor==0.25.*"`:

```bash
harbor run -p task_packages/tasks/click-intrange-step -a nop -k 1 -o jobs/nop --no-delete -y
harbor run -p task_packages/tasks/click-intrange-step -a oracle -k 1 -o jobs/oracle --no-delete -y
```

The nop run should give 0.0 and the oracle run 1.0. Verified in Docker for all 5 sample tasks.

---

## Submission Deliverables

| Deliverable | Location |
|-------------|----------|
| Runnable source code | `taskgen/` |
| Sample task packages (5) | `task_packages/tasks/` |
| Validation test logs | `task_packages/reports/`, `task_packages/pipeline.log`, `task_packages/summary.json` |
| Technical documentation | `TECHNICAL.md` |
| Solution deck (PDF, under 5 MB) | `TaskForge_Innodata_Solution_Deck.pdf` |
| Live working prototype | `taskgen generate --repo click --seed 42 --n 5` |

---

## Repository Structure

```
coding-assistant/
├── taskgen/                    # Source code: the task generation pipeline
│   ├── cli.py                  # CLI entry point
│   ├── profiler.py             # Stage 1: repo profiling
│   ├── miner.py                # Stage 2: feature mining
│   ├── builder.py              # Stages 3, 4, 5, 7: spec, impl, tests, packager
│   ├── validator.py            # Stage 6: 7 validation gates
│   ├── dashboard.py            # HTML dashboard generator
│   ├── models.py               # Data models
│   ├── util.py                 # Utilities
│   ├── llm.py                  # Optional Claude API integration
│   ├── features/               # Feature blueprints (5 catalog entries)
│   └── assets/                 # Shared assets (run_tests.py)
├── task_packages/              # Generated output (example run)
│   ├── index.html              # Dashboard
│   ├── summary.json            # Run summary
│   ├── profile.json            # Repo profile
│   ├── reports/                # Per-gate validation reports
│   └── tasks/                  # 5 Harbor task packages
├── TaskForge_Innodata_Solution_Deck.pdf  # 10-slide presentation deck
├── TECHNICAL.md                # Detailed design decisions & assumptions
├── README.md                   # This file
├── pyproject.toml              # Package configuration
└── .gitignore                  # Ignored files
```

---

**Team:** taskforge | **Event:** Innodata AI Hackathon 2026 | **Deadline:** 06/12/2026 11:55 PM IST
