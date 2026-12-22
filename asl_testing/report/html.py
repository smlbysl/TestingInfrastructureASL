"""report.html: one file that opens by itself (no server, no network), with the data of the run inside.

Read from the run folder: results.jsonl, traffic.csv; from the test files: the procedure (a test that did not run is
listed too). The packets are decoded with the message classes of [tool.asl] projects, in a separate process.
"""

__author__ = "İsmail Baysal"

import csv
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from asl_testing.report import match as match_mod, record
from asl_testing.report.procedure import TestCase

FILE = "report.html"
MAX_PACKETS = 50_000                    # in the page; packets of tests that did not pass are kept first
TEMPLATE = Path(__file__).with_name("report_template.html")


def read_traffic(run_dir) -> list[dict]:
    path = Path(run_dir) / "traffic.csv"
    if not path.is_file():
        return []
    rows = []
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            if (r["direction"] or "").startswith(("RX", "TX")) and r["data"] is not None:
                rows.append({"t": datetime.fromisoformat(r["host_time"]).timestamp(), "dir": r["direction"],
                             "channel": r["channel"], "message": r["message"], "data": r["data"],
                             "note": r.get("note") or ""})
    return rows


def _cut(rows: list, tests: list) -> tuple[list, int]:
    if len(rows) <= MAX_PACKETS:
        return rows, 0
    spans = [(t["begin"], t["end"] or t["begin"]) for t in tests if t["result"] != "PASSED"]
    first = [i for i, r in enumerate(rows) if any(a <= r["t"] <= b for a, b in spans)]
    keep = set(first[:MAX_PACKETS])
    for i in range(len(rows)):
        if len(keep) >= MAX_PACKETS:
            break
        keep.add(i)
    return [rows[i] for i in sorted(keep)], len(rows) - len(keep)


def _decode(rows: list, root) -> None:
    """Adds "fields" ([[name, value], ...]) to the rows of known messages; without the project the bytes stay."""
    wanted = [r for r in rows if r["message"]]
    unique = list({(r["message"], r["data"]) for r in wanted})
    if not unique:
        return
    ask = json.dumps([{"message": m, "data": d} for m, d in unique])
    try:
        done = subprocess.run([sys.executable, "-m", "asl_testing.ui.decode", "--root", str(root)], input=ask,
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        answers = json.loads(done.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return
    fields = {key: a.get("fields") for key, a in zip(unique, answers)}
    for r in wanted:
        r["fields"] = fields.get((r["message"], r["data"]))


def data(run_dir, cases: list, root) -> dict:
    run, tests = record.read(run_dir)
    results, unknown = match_mod.match(cases, tests)
    case_of = {id(t): r.case for r in results for t in r.runs}
    packets, left_out = _cut(read_traffic(run_dir), tests)
    _decode(packets, root)
    out = []
    for t in tests:
        case = case_of.get(id(t))
        spec = {k: v for k, v in t["spec"].items() if v}
        out.append({**t, "tc": spec.get("id") or (case.id if case else ""), "why": [] if t["result"] == "PASSED" else match_mod.problems(t),
                    "description": spec.get("description") or (case.description if case else ""),
                    "requirements": spec.get("requirements") or (case.requirements if case else []),
                    "file": case.file if case else "", "line": case.line if case else 0})
    missing = [{"key": r.case.key, "tc": r.case.id, "description": r.case.description, "file": r.case.file,
                "line": r.case.line, "requirements": r.case.requirements, "result": "NOT RUN"}
               for r in results if not r.runs]
    return {"run": {**run, "folder": Path(run_dir).name}, "tests": out, "missing": missing, "packets": packets,
            "packets_left_out": left_out}


def write(run_dir, root, cases: list[TestCase] = None) -> Path:
    if cases is None:
        from asl_testing.report.__main__ import project_cases
        cases = project_cases(root)
    text = json.dumps(data(run_dir, cases, root), ensure_ascii=False, default=str).replace("</", "<\\/")
    path = Path(run_dir) / FILE
    path.write_text(TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/null", text, 1), encoding="utf-8")
    return path
