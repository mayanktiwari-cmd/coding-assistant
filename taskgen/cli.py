"""Command-line interface: ``python -m taskgen <command> ...``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from taskgen import __version__


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="taskgen",
        description="TaskForge: generate validated Harbor feature-development tasks from a repo.",
    )
    ap.add_argument("--version", action="version", version=f"taskgen {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    g = sub.add_parser("generate", help="run the full pipeline")
    g.add_argument("repo", type=Path, help="local git clone at the chosen base commit")
    g.add_argument("out", type=Path, nargs="?", default=Path("task_packages"))
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--count", type=int, default=5, help="number of catalog tasks")
    g.add_argument("--only", nargs="*", help="restrict to these feature slugs")
    g.add_argument("--python", help="interpreter used to run the repo's tests "
                                    "(needs pytest; default: this interpreter)")
    g.add_argument("--upstream", type=Path,
                   help="newer snapshot of the repo; features found there are rejected")
    g.add_argument("--llm", type=int, default=0, metavar="N",
                   help="also ask Claude for N extra feature candidates (needs ANTHROPIC_API_KEY)")
    g.add_argument("--model", default=None, help="Claude model for --llm")
    g.add_argument("--min-kill-rate", type=float, default=0.8)

    d = sub.add_parser("dashboard", help="rebuild index.html for an output folder")
    d.add_argument("out", type=Path, nargs="?", default=Path("task_packages"))

    sub.add_parser("list", help="list the built-in feature catalog")

    # Backwards compatible: ``python -m taskgen <repo> [out]``
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in {"generate", "dashboard", "list", "-h", "--help", "--version"}:
        argv = ["generate", *argv]
    args = ap.parse_args(argv)

    if args.cmd == "generate":
        from taskgen.taskgen import generate

        out = generate(args.repo, seed=args.seed, out=args.out, count=args.count,
                       python=args.python, upstream=args.upstream,
                       llm_candidates=args.llm, llm_model=args.model,
                       only=args.only, min_kill_rate=args.min_kill_rate)
        import json

        summary = json.loads((out / "summary.json").read_text())
        kept = [t for t in summary["tasks"] if t.get("overall") != "rejected"]
        return 0 if kept and all(t.get("overall") == "pass" for t in kept) else 1
    if args.cmd == "dashboard":
        from taskgen.dashboard import write_dashboard

        print(write_dashboard(args.out.resolve()))
        return 0
    if args.cmd == "list":
        from taskgen.features import CATALOG

        for f in CATALOG:
            print(f"{f.slug:28} {f.kind:16} {f.difficulty:7} {f.title}")
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
