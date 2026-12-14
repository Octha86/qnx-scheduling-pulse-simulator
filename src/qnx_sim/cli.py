"""qnxsim command line: list / run scenarios, Gantt, JSON, HTML report."""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

from .model import Simulator

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"


def gantt(report: dict) -> str:
    trace = report["trace"]
    names = list(report["threads"])
    width = max(len(n) for n in names)
    lines = [" " * (width + 1) + "".join(str(t["tick"] % 10) for t in trace)]
    for name in names:
        row = "".join("#" if t["running"] == name else "." for t in trace)
        lines.append(f"{name:<{width}} {row}")
    return "\n".join(lines)


def summary(report: dict) -> str:
    out = [f"Scenario: {report['scenario']}  "
           f"(mutex priority inheritance: "
           f"{'on' if report['mutex_priority_inheritance'] else 'OFF'})",
           f"Ticks simulated: {report['ticks_simulated']}   "
           f"Priority-inversion ticks: {report['priority_inversion_ticks']}",
           "", gantt(report), ""]
    for name, s in report["threads"].items():
        done = ", ".join(f"job{c['job']} resp {c['response']}"
                         for c in s["completions"]) or "no completion"
        out.append(f"{name}: prio {s['priority']} {s['policy']}, "
                   f"cpu {s['cpu_ticks']}, wait {s['waiting_ticks']}, "
                   f"preempted {s['preemptions']}x, "
                   f"deadline misses {s['deadline_misses']} [{done}]")
    out += ["", "Events:"]
    out += [f"  t={e['tick']:<3} {e['detail']}" for e in report["events"]]
    return "\n".join(out)


def html_report(report: dict) -> str:
    names = list(report["threads"])
    colors = ["#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed", "#0891b2"]
    rows = []
    for i, name in enumerate(names):
        cells = "".join(
            f'<td class="on" style="background:{colors[i % len(colors)]}"></td>'
            if t["running"] == name else "<td></td>"
            for t in report["trace"])
        s = report["threads"][name]
        rows.append(f"<tr><th>{html.escape(name)}<br><small>prio "
                    f"{s['priority']} {s['policy']}</small></th>{cells}</tr>")
    events = "".join(f"<li>t={e['tick']} — {html.escape(e['detail'])}</li>"
                     for e in report["events"])
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{html.escape(report['scenario'])} — QNX scheduling simulator</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem}}
table{{border-collapse:collapse}}td{{width:14px;height:22px;border:1px solid #ddd}}
th{{text-align:right;padding-right:.5rem}}</style></head><body>
<h1>{html.escape(report['scenario'])}</h1>
<p>Mutex priority inheritance:
<b>{'on' if report['mutex_priority_inheritance'] else 'OFF'}</b> ·
priority-inversion ticks: <b>{report['priority_inversion_ticks']}</b></p>
<table>{''.join(rows)}</table><h2>Events</h2><ul>{events}</ul>
<p><small>Host-side teaching model of QNX Neutrino scheduling concepts;
see docs/model-vs-qnx.md for simplifications.</small></p></body></html>"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="qnxsim",
                                     description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list bundled example scenarios")
    run = sub.add_parser("run", help="run a scenario JSON file or example name")
    run.add_argument("scenario")
    run.add_argument("--json", action="store_true", help="emit JSON report")
    run.add_argument("--html", metavar="PATH", help="write HTML timeline report")
    run.add_argument("--no-inheritance", action="store_true",
                     help="disable mutex priority inheritance (show inversion)")
    args = parser.parse_args(argv)

    if args.cmd == "list":
        for p in sorted(EXAMPLES_DIR.glob("*.json")):
            print(p.stem)
        return 0

    path = Path(args.scenario)
    if not path.exists():
        path = EXAMPLES_DIR / f"{args.scenario}.json"
    if not path.exists():
        print(f"scenario not found: {args.scenario}", file=sys.stderr)
        return 2
    scenario = json.loads(path.read_text())
    if args.no_inheritance:
        scenario["mutex_priority_inheritance"] = False
    report = Simulator(scenario).run()
    if args.html:
        Path(args.html).write_text(html_report(report))
        print(f"wrote {args.html}")
    print(json.dumps(report, indent=2) if args.json else summary(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
