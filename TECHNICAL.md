# TaskForge: technical explanation

## 1. Goal and scope

Track 1 asks for a pipeline that reads a repository and **produces** realistic
feature-development tasks. It must not be a set of hand-made tasks. Every task must start from a
real commit where the existing tests pass, ship in the Harbor 0.25 format, and score 0.0 under
the `nop` agent and 1.0 under the `oracle` agent.

TaskForge targets **pallets/click** at release tag **8.1.8**
(`934813e4d421071a1b3db3973c02fe2721359a6e`). That is a stable release, and its suite is green:
627 passed and 23 skipped on Python 3.13 with pytest 8.3.4.

## 2. Pipeline

| Stage | Module | What it does |
|---|---|---|
| 1. Profiler | `taskgen/profiler.py` | Requires a git checkout. Records the 40-char SHA, the tag and the origin URL. Refuses a dirty working tree. Detects language and test runner. Runs the full existing suite in a scratch copy and aborts unless it is green. |
| 2. Feature miner | `taskgen/miner.py` | Checks each candidate blueprint against the code. Every hook point the solution edits must exist exactly once. The feature's marker identifiers must be absent, both at the base commit and, with `--upstream`, in a newer snapshot. The run then orders the feasible candidates with a seeded RNG, round-robin over feature kinds. |
| 3. Spec writer | `taskgen/builder.py` | Writes `instruction.md` with background, public interface, numbered requirements R1..Rn, out-of-scope items and constraints. It contains no implementation code and no test names. |
| 4. Reference implementer | `taskgen/builder.py` | Applies anchor-based edits to a scratch copy and emits a unified diff. Line numbers are always correct for the pinned commit. |
| 5. Test writer | `taskgen/builder.py` | Installs the hidden feature and regression modules, runs the whole suite on the base commit, and derives `fail_to_pass.json` and `pass_to_pass.json` from the actual outcomes. |
| 6. Validator | `taskgen/validator.py` | Runs 7 gates (see README). Every gate runs real tests. |
| 7. Packager | `taskgen/builder.py` | Writes the Harbor task directory: `task.toml`, Dockerfile, `solve.sh`, `test.sh`, `run_tests.py`. |
| Dashboard | `taskgen/dashboard.py` | Static `index.html` with every gate's evidence, the instruction and the patch. |

### One grader, used everywhere

`tests/run_tests.py` is shipped inside every package. Harbor runs it in Docker through
`tests/test.sh`. The validator runs the same file locally against scratch copies of the repo. So
the local nop and oracle simulations (gates 1 and 2) grade exactly the way Harbor does. The reward
rule follows the guideline: a regression failure gives 0.0, otherwise the reward is the share of
feature tests that pass. A regression test that is missing counts as failed, so an agent cannot
raise its score by deleting tests. Skipped tests are tolerated, because platform-dependent skips
must not zero the reward.

## 3. Task variation strategy

The guideline asks for 5 tasks that differ in behaviour, rules or interactions, not in wording.
Each catalog entry is a different **kind** of change, and each touches a different part of click:

| Task | Kind | Where in click | What the agent must reason about |
|---|---|---|---|
| Group command aliases | dispatch | `Group.add_command/command/get_command/resolve_command` | Name resolution, canonical vs alias names in `ctx.invoked_subcommand`, help listing, conflict detection, `token_normalize_func`, chain mode |
| `Option(conflicts_with=...)` | interaction between parameters | `Option.__init__`, parameter processing | Command-line presence vs default, envvar or `default_map` values, order independence, error before the callback |
| `IntRange(step=...)` | validation rule | `types.IntRange` | Grid arithmetic with a negative or absent minimum, interaction with `clamp` and open bounds, error precedence |
| `Path(allowed_extensions=...)` | new type parameter | `types.Path.convert` | Case folding, multi-part extensions, dotfiles, directories, `-` with `allow_dash`, `path_type` |
| `Option(max_count=...)` | limit rule | `Option.type_cast_value` | Occurrences vs values (`nargs=2`), envvar sources, enforcing before the callback |

`--seed` changes the order in which tasks are produced and, with `--count`, which subset is
produced. The same seed always gives byte-identical task folders. `--llm N` adds new candidates
from Claude, which go through the same gates.

## 4. Design decisions

* **Anchor edits instead of hand-written diffs.** The original prototype hard-coded a diff with
  wrong line numbers and `...` placeholders, which could never apply. Anchors are checked to
  match exactly once, and `git apply` is part of gate 2.
* **Tests derived from execution.** `fail_to_pass` and `pass_to_pass` are measured, not
  declared. Gate 1 then requires every feature test to fail on the base commit. During
  development this caught a real weak test: a `TypeError` check that also passed on the base,
  because any unknown keyword already raises `TypeError`.
* **An independent second solution for every task (gate 7).** Each alternative takes a different
  route. Aliases rewrite argv before dispatch instead of extending lookup. Conflicts are checked
  in `Command.parse_args` instead of per option. The count limit is enforced by wrapping the user
  callback instead of overriding `type_cast_value`. This guards against tests that pin the
  reference's internals. During development it caught a bug in one alternative: inside
  `Option.__init__`, `type` is shadowed by the option's own `type` argument.
* **Mutation testing by hand-designed semantic mutants** (7–8 per task) rather than generic
  operator flipping. Every mutant encodes a plausible wrong implementation an agent might write,
  for example "check `ctx.params` instead of parsed opts", "count flattened values", or "skip the
  check for missing files". All 36 mutants are killed.
* **Traceability through docstrings** (`Covers: R2, R4`). This is cheap to parse with `ast`, and
  readers can see it.
* **Shared verifier mode.** Tests must observe the agent's edits to `/repo`. Hidden tests are
  only copied to `/tests` at verification time, so the agent never sees them.
* **No modification of existing files in the repo's tests.** Hidden tests are added as new modules
  under `tests/`. The existing suite is the regression set.

## 5. Assumptions

* Python 3.13 with `pytest==8.3.4` locally and in the Docker image. Pytest 9 makes click 8.1.8's
  own suite fail to collect, because click turns warnings into errors.
* The container image clones click from GitHub at build time. Verification itself needs no network.
* `task.toml` stores the base commit as `[metadata].base_commit`. Harbor's schema 1.4 has no
  top-level `base_commit` key, and `harbor lint` rejects unknown fields.

## 6. Reused components and tools

* pallets/click (BSD-3-Clause), pytest, git, Harbor 0.25 (`harbor lint` for static validation).
* Optional `anthropic` Python SDK for `--llm`. The default model is `claude-opus-5-5` with adaptive
  thinking, and the server-side refusal fallback is enabled.
* The catalog blueprints, pipeline code and documentation were written with Claude Code (Claude
  Opus 5.5), as permitted when declared.

## 7. Validation evidence

* `task_packages/reports/*/validation_report.json` holds the per-gate evidence: rewards,
  failing-test lists, each mutant and the tests that killed it, shuffled-run seeds, and the
  coverage map.
* `task_packages/pipeline.log` is the console log of the run that produced the sample packages.
* `task_packages/harbor_validation.md` records the official Harbor matrix, run in Docker. All 5
  tasks scored nop = 0.0 and oracle = 1.0 (10/10 runs), with no exceptions and no regression
  failures.
* Failure cases found and fixed during development are listed in section 4. The gates rejected
  them automatically, and the root cause was fixed in the blueprint. No package output was
  edited by hand.

## 8. Known limitations

* The local gates run without Docker, so they are fast. The Harbor nop and oracle runs in Docker
  are a separate step (commands in the README). They have been run for the sample packages, and
  all 10 runs passed. `harbor lint` passes, apart from the intentional `shared-verifier`
  exception.
* The `--llm` path has been tested with canned model output: a valid blueprint was accepted and a
  broken one rejected. It has not been run against the live API in this environment, because no
  API key was available.
