"""Static HTML dashboard for a taskgen output folder (no server, no JS deps)."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict

GATE_LABELS = {
    "feature_tests_fail_on_base": "Fail on base (nop = 0.0)",
    "feature_tests_pass_with_patch": "Pass with patch (oracle = 1.0)",
    "regression_existing_tests_pass": "Regression suite",
    "mutation_kill_rate": "Mutation testing",
    "flakiness_5_runs": "Flakiness (5 shuffled runs)",
    "spec_to_test_traceability": "Spec ↔ test traceability",
    "over_specification_second_solution": "Second solution passes",
}

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1b;--muted:#6b6b66;--line:#e4e4df;
--ok:#1f7a4d;--ok-bg:#e6f4ec;--bad:#b42318;--bad-bg:#fdecea;--skip:#8a6d1d;--skip-bg:#fbf3dc;--accent:#2d5bd7}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--card:#1e1e1c;--ink:#ecebe6;--muted:#a3a29c;
--line:#33332f;--ok:#5cc48f;--ok-bg:#16301f;--bad:#f27c6f;--bad-bg:#3a1b18;--skip:#e0c065;--skip-bg:#332b14;--accent:#8aa8ff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif}
main{max-width:1100px;margin:0 auto;padding:40px 24px 80px}
h1{font-size:28px;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:18px;margin:36px 0 12px}
.sub{color:var(--muted);margin:0 0 28px}code{font:13px ui-monospace,SFMono-Regular,Menlo,monospace}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.stat b{display:block;font-size:26px;font-variant-numeric:tabular-nums}.stat span{color:var(--muted);font-size:13px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{padding:10px 12px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);font-weight:600}
tr:last-child td{border-bottom:0}td.num{font-variant-numeric:tabular-nums;text-align:right}
.pill{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:600}
.pass{color:var(--ok);background:var(--ok-bg)}.fail,.error{color:var(--bad);background:var(--bad-bg)}
.skip,.rejected{color:var(--skip);background:var(--skip-bg)}
.dots{display:flex;gap:4px}.dot{width:12px;height:12px;border-radius:3px}
.dot.pass{background:var(--ok)}.dot.fail{background:var(--bad)}.dot.skip{background:var(--skip)}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:12px 0}
summary{cursor:pointer;padding:14px 16px;font-weight:600;display:flex;gap:10px;align-items:center}
.body{padding:0 16px 16px}.gate{display:grid;grid-template-columns:240px 70px 1fr;gap:10px;padding:8px 0;border-top:1px solid var(--line)}
.gate .ev{color:var(--muted);font-size:13px}.mut{font-size:13px;margin:2px 0}
pre{white-space:pre-wrap;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:12px;
font:12.5px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace;max-height:420px;overflow:auto}
a{color:var(--accent)}
"""


def _esc(x: Any) -> str:
    return html.escape(str(x))


def _gate_evidence(name: str, ev: Dict[str, Any]) -> str:
    if name in ("feature_tests_fail_on_base", "feature_tests_pass_with_patch",
                "over_specification_second_solution"):
        s = f"reward {ev.get('reward')} (expected {ev.get('expected_reward', 1.0)}), " \
            f"feature tests passing {ev.get('feature_passed')}"
        bad = ev.get("failing_feature_tests") or ev.get("feature_tests_passing_on_base")
        if bad:
            s += " · offending: " + ", ".join(t.split("::")[-1] for t in bad[:4])
        if ev.get("error"):
            s += f" · error: {str(ev['error'])[:200]}"
        return _esc(s)
    if name == "regression_existing_tests_pass":
        return _esc(f"{ev.get('pass_to_pass_total')} pass-to-pass tests · failing before: "
                    f"{len(ev.get('failing_before_patch', []))} · after: "
                    f"{len(ev.get('failing_after_patch', []))}")
    if name == "mutation_kill_rate":
        rows = "".join(
            f'<div class="mut"><span class="pill {"pass" if m["status"] == "killed" else "fail"}">'
            f'{_esc(m["status"])}</span> <code>{_esc(m["mutant"])}</code> — {_esc(m["description"])}</div>'
            for m in ev.get("mutants", []))
        return _esc(f"{ev.get('mutants_killed')}/{ev.get('mutants_injected')} killed "
                    f"(kill rate {ev.get('kill_rate', 0):.0%}, threshold {ev.get('threshold', 0):.0%})") + rows
    if name == "flakiness_5_runs":
        return _esc(f"{ev.get('runs')} shuffled runs · distinct outcome sets: "
                    f"{ev.get('distinct_outcome_sets')}")
    if name == "spec_to_test_traceability":
        cov = ev.get("coverage", {})
        s = " · ".join(f"{rid}: {len(t)} test{'s' if len(t) != 1 else ''}" for rid, t in cov.items())
        extra = []
        for key in ("uncovered_requirements", "tests_without_requirement",
                    "leaked_solution_lines", "instruction_mentions_hidden_tests"):
            if ev.get(key):
                extra.append(f"{key}: {ev[key]}")
        return _esc(s + (" · " + "; ".join(extra) if extra else " · no leakage"))
    return _esc(json.dumps(ev)[:300])


def write_dashboard(out: Path) -> Path:
    summary = json.loads((out / "summary.json").read_text())
    tasks = summary.get("tasks", [])
    rows, details = [], []
    for t in tasks:
        overall = t.get("overall", "error")
        gates = t.get("gates", {})
        dots = "".join(f'<span class="dot {s}" title="{_esc(GATE_LABELS.get(g, g))}: {s}"></span>'
                       for g, s in gates.items())
        kr = t.get("mutation_kill_rate")
        rows.append(
            f"<tr><td><b>{_esc(t['title'])}</b><br><code>{_esc(t['package_id'])}</code></td>"
            f"<td>{_esc(t['kind'])}</td><td>{_esc(t['difficulty'])}</td>"
            f"<td class='num'>{t.get('f2p', '–')}</td><td class='num'>{t.get('p2p', '–')}</td>"
            f"<td class='num'>{'–' if kr is None else f'{kr:.0%}'}</td>"
            f"<td><div class='dots'>{dots}</div></td>"
            f"<td><span class='pill {overall}'>{_esc(overall)}</span></td></tr>")

        rep_path = out / "reports" / t["package_id"] / "validation_report.json"
        task_dir = out / t.get("task_dir", "")
        gate_html = ""
        if rep_path.exists():
            rep = json.loads(rep_path.read_text())
            for g in rep["gates"]:
                gate_html += (f"<div class='gate'><div>{_esc(GATE_LABELS.get(g['name'], g['name']))}</div>"
                              f"<div><span class='pill {g['status']}'>{g['status']}</span></div>"
                              f"<div class='ev'>{_gate_evidence(g['name'], g['evidence'])}</div></div>")
        instr = (task_dir / "instruction.md").read_text() if (task_dir / "instruction.md").exists() else ""
        patch = (task_dir / "solution" / "solution.patch").read_text() \
            if (task_dir / "solution" / "solution.patch").exists() else ""
        err = f"<p class='fail'>{_esc(t['error'])}</p>" if t.get("error") else ""
        details.append(
            f"<details><summary><span class='pill {overall}'>{_esc(overall)}</span>{_esc(t['title'])}"
            f"<code style='color:var(--muted)'>{_esc(t.get('task_dir', ''))}</code></summary>"
            f"<div class='body'>{err}{gate_html}"
            f"<h3>instruction.md <small>(the only file the agent sees)</small></h3><pre>{_esc(instr)}</pre>"
            f"<h3>solution/solution.patch</h3><pre>{_esc(patch)}</pre></div></details>")

    b = summary.get("baseline", {})
    rejected = summary.get("rejected_candidates", [])
    rej_html = "".join(f"<li><code>{_esc(r['slug'])}</code>: {_esc('; '.join(r['problems']))}</li>"
                       for r in rejected) or "<li>none</li>"
    kill_rates = [t["mutation_kill_rate"] for t in tasks if t.get("mutation_kill_rate") is not None]
    avg_kill = f"{sum(kill_rates) / len(kill_rates):.0%}" if kill_rates else "–"
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TaskForge report · {_esc(summary.get('repo'))}</title><style>{CSS}</style></head><body><main>
<h1>TaskForge task packages</h1>
<p class="sub"><code>{_esc(summary.get('repo'))}</code> @ <code>{_esc(summary.get('base_commit'))}</code>
{_esc(summary.get('tag') or '')} · seed {_esc(summary.get('seed'))} · {_esc(summary.get('generator'))}
· {_esc(summary.get('generated_at', '')[:19].replace('T', ' '))} UTC</p>
<div class="stats">
<div class="stat"><b>{summary.get('passed', 0)}/{len(tasks)}</b><span>packages passing all 7 gates</span></div>
<div class="stat"><b>{avg_kill}</b><span>mean mutation kill rate</span></div>
<div class="stat"><b>{b.get('passed', '–')}</b><span>baseline tests passing ({b.get('failed', 0)} failing)</span></div>
<div class="stat"><b>{summary.get('duration_sec', '–')}s</b><span>pipeline wall time</span></div>
</div>
<h2>Tasks</h2>
<table><thead><tr><th>Task</th><th>Kind</th><th>Difficulty</th><th>F2P</th><th>P2P</th>
<th>Kill rate</th><th>Gates</th><th>Result</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<h2>Validation details</h2>{''.join(details)}
<h2>Rejected candidates</h2><ul>{rej_html}</ul>
<h2>Run the Harbor validation matrix</h2>
<pre>harbor run -p {_esc(out.name)}/tasks/&lt;task&gt; -a nop -k 1 -o jobs/nop --no-delete -y      # expect reward 0.0
harbor run -p {_esc(out.name)}/tasks/&lt;task&gt; -a oracle -k 1 -o jobs/oracle --no-delete -y # expect reward 1.0</pre>
</main></body></html>"""
    path = out / "index.html"
    path.write_text(page)
    return path
