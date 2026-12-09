"""Report of a test run: results/<run>/report.json and a folder per test.

    report = RunReport("results", bench="sim")
    folder = report.test_folder("tests/test_motor.py::test_mode")      # results/<run>/test_motor__test_mode/
    report.add_test(id=..., outcome="passed", duration_s=0.4, spec=spec.as_dict(), trace=records, ...)
    report.write()                                                     # report.json (also after every test)

report.json:
    run           bench, start, duration, summary (passed / failed / skipped / error)
    tests         one entry per test: id, outcome, duration_s, spec, message (why it failed / skipped),
                  trace (records of asl_testing/trace.py), rules (active, allowed, suspended, violations), folder
    requirements  requirement id -> the tests that verify it: outcome, level, kinds, technique
    coverage      requirement id -> number of NORMAL / ROBUSTNESS test cases
    suites        suite of @spec -> test ids
    impact        tests written for an older revision of a requirement (only with a requirement export:
                  RunReport(..., revisions=read_revisions("export.csv")))

This module does not know pytest.
"""

__author__ = "İsmail Baysal"

import csv
import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from asl_testing.spec import parse_revision

OUTCOMES = ("passed", "failed", "skipped", "error")


class RunReport:
    def __init__(self, root: str, bench: str = "", run_name: Optional[str] = None,
                 revisions: Optional[dict[str, str]] = None):
        self.started = time.time()
        stamp = run_name or datetime.fromtimestamp(self.started).strftime("%Y-%m-%d_%H%M%S")
        self.folder = (Path(root) / stamp).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.bench = bench
        self.variant = ""                                   # variant of the DUT (bench.variant), if any
        self.revisions = revisions or {}                    # requirement id -> current revision (export)
        self.tests: list[dict] = []

    @property
    def path(self) -> Path:
        return self.folder / "report.json"

    def test_folder(self, test_id: str) -> Path:
        """Folder of a test (created): its log and trace.json."""
        folder = self.folder / _safe(test_id)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def add_test(self, id: str, outcome: str, duration_s: float, spec: Optional[dict] = None,
                 message: str = "", trace: Optional[list] = None, folder: Optional[Path] = None,
                 rules: Optional[dict] = None) -> dict:
        if outcome not in OUTCOMES:
            raise ValueError(f"outcome {outcome!r}: one of {OUTCOMES}")
        entry = {"id": id, "outcome": outcome, "duration_s": round(duration_s, 4)}
        if spec:
            entry["spec"] = spec
        if message:
            entry["message"] = message
        if rules:
            entry["rules"] = rules
        entry["trace"] = trace or []
        if folder is not None:
            entry["folder"] = str(folder)
            (folder / "trace.json").write_text(json.dumps(entry["trace"], ensure_ascii=False, indent=2),
                                               encoding="utf-8")
        self.tests.append(entry)
        return entry

    def as_dict(self) -> dict:
        summary = {o: 0 for o in OUTCOMES}
        requirements: dict[str, list[dict]] = {}
        coverage: dict[str, dict[str, int]] = {}
        suites: dict[str, list[str]] = {}
        impact: list[dict] = []
        for test in self.tests:
            summary[test["outcome"]] += 1
            info = test.get("spec") or {}
            for req in info.get("requirements", []):
                entry = {"test": test["id"], "outcome": test["outcome"]}
                entry.update({k: info[k] for k in ("level", "kinds", "technique") if k in info})
                requirements.setdefault(req, []).append(entry)
                counts = coverage.setdefault(req, {"NORMAL": 0, "ROBUSTNESS": 0})
                for kind in info.get("kinds", []):
                    counts[kind] += 1
            if info.get("suite"):
                suites.setdefault(info["suite"], []).append(test["id"])
            for req, rev in _followed_revisions(info).items():
                current = self.revisions.get(req)
                if current is not None and current != rev:
                    impact.append({"test": test["id"], "requirement": req, "test_revision": rev,
                                   "current_revision": current})
        out = {
            "run": {
                "bench": self.bench,
                **({"variant": self.variant} if self.variant else {}),
                "started": datetime.fromtimestamp(self.started).astimezone().isoformat(timespec="seconds"),
                "duration_s": round(time.time() - self.started, 3),
                "summary": summary,
            },
            "tests": self.tests,
            "requirements": requirements,
            "coverage": coverage,
            "suites": suites,
        }
        if self.revisions:
            out["impact"] = impact
        return out

    def write(self) -> Path:
        self.path.write_text(json.dumps(self.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return self.path


def read_revisions(path: str) -> dict[str, str]:
    """Requirement export (CSV with the columns id, revision) -> {id: revision}."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {row["id"].strip(): row["revision"].strip() for row in csv.DictReader(f) if row.get("id")}


def _followed_revisions(info: dict) -> dict[str, str]:
    """Requirement id -> revision the test follows, from the history of its spec dict (latest wins)."""
    out = {}
    for change in info.get("history", []):
        rev = parse_revision(change.get("requirement", ""))
        if rev:
            out[rev[0]] = rev[1]
    return out


def _safe(test_id: str, limit: int = 120) -> str:
    """Folder name of a test id: tests/test_a.py::Cls::test_b[x] -> test_a__Cls__test_b_x_"""
    name = test_id.split("/")[-1].replace(".py::", "__").replace("::", "__")
    name = re.sub(r"[^\w.-]", "_", name)
    return name[:limit]
