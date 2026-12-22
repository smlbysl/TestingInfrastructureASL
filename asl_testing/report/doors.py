"""The CSV files for DOORS, in the folder doors/ of the run (or of the procedure).

    test_cases.csv    a row per test case and per step: text, expected result, requirements. Changes with the tests.
    test_results.csv  the same keys: PASS / FAIL / NOT RUN, actual values, comment. New for every run.
    trace.csv         a row per requirement and test case, for the links.

"Key" joins them and is the attribute an import finds the existing object with: TC-012 for a test case, TC-012.S1 for
its first step, TC-012.R for what must hold during the whole test (@rules). So a test case needs an @spec id that
does not change; without one its name is the key.

Comma, a header line, UTF-8 with a BOM. For DOORS Classic on a Turkish Windows, or another attribute name:

    [tool.asl.doors]
    encoding = "cp1254"
    [tool.asl.doors.columns]
    "Expected Result" = "Beklenen Sonuç"
"""

__author__ = "İsmail Baysal"

import csv
from datetime import datetime
from pathlib import Path

from asl_testing.report.match import CaseResult

CASES = ["Key", "Parent", "Object Type", "Level", "Object Text", "Expected Result", "Precondition", "Requirements",
         "Test Type", "Priority", "Test Script"]
RESULTS = ["Key", "Test Result", "Actual Result", "Test Comment", "Test Run", "Test Date", "Test Station"]
TRACE = ["Requirement", "Key", "Test Result"]


def _write(path: Path, header: list, rows: list, columns: dict, encoding: str) -> Path:
    with open(path, "w", encoding=encoding, errors="replace", newline="") as f:
        out = csv.writer(f)
        out.writerow([columns.get(h, h) for h in header])
        out.writerows(rows)
    return path


def _key(c, step) -> str:
    return f"{c.tc_id}.S{step.id}"


def _parent(c, step) -> str:
    above = step.id.rpartition(".")[0]
    return f"{c.tc_id}.S{above}" if above else c.tc_id


def write(folder, results: list[CaseResult], run: dict = None, columns: dict = None,
          encoding: str = "utf-8-sig") -> list[Path]:
    """run: the run record (record.read); None: only the procedure, no results."""
    folder, columns = Path(folder), columns or {}
    folder.mkdir(parents=True, exist_ok=True)
    cases, outcome, trace = [], [], []
    where = []
    if run is not None:
        where = [run.get("folder", ""), f"{datetime.fromtimestamp(run['started']):%Y-%m-%d %H:%M}" if run.get("started")
                 else "", run.get("station", "")]
    for r in results:
        c = r.case
        reqs = "\n".join(c.requirements)
        cases.append([c.tc_id, "", "Test Case", 1, c.description or c.name, "", "\n".join(c.precondition), reqs, c.type,
                      c.priority, f"{c.file}::{c.name}"])
        outcome.append([c.tc_id, r.result, "", r.comment, *where])
        for s in r.steps:
            cases.append([_key(c, s.step), _parent(c, s.step), "Test Step", 2 + s.step.id.count("."), s.step.title,
                          "\n".join(s.step.expected), "", "", "", "", ""])
            outcome.append([_key(c, s.step), s.result, "\n".join(s.actual), "", *where])
        if c.always:
            cases.append([f"{c.tc_id}.R", c.tc_id, "Test Step", 2, "During the whole test", "\n".join(c.always), "", "",
                          "", "", ""])
            outcome.append([f"{c.tc_id}.R", r.always, "\n".join(r.broken), "", *where])
        trace += [[req, c.tc_id, r.result if run is not None else ""] for req in c.requirements]
    files = [_write(folder / "test_cases.csv", CASES, cases, columns, encoding)]
    if run is not None:
        files.append(_write(folder / "test_results.csv", RESULTS, outcome, columns, encoding))
    files.append(_write(folder / "trace.csv", TRACE, trace, columns, encoding))
    return files
