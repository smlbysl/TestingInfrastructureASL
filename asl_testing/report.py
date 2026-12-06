"""Report of a test run: results/<run>/report.json and a folder per test.

    report = RunReport("results", bench="sim")
    folder = report.test_folder("tests/test_motor.py::test_mode")      # results/<run>/test_motor__test_mode/
    report.add_test(id=..., outcome="passed", duration_s=0.4, spec=spec.as_dict(), trace=records, ...)
    report.write()                                                     # report.json (also after every test)

report.json:
    run           bench, start, duration, summary (passed / failed / skipped / error)
    tests         one entry per test: id, outcome, duration_s, spec, message (why it failed / skipped),
                  trace (records of asl_testing/trace.py), folder
    requirements  requirement id -> the tests that verify it, with their outcome

This module does not know pytest.
"""

__author__ = "İsmail Baysal"

import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

OUTCOMES = ("passed", "failed", "skipped", "error")


class RunReport:
    def __init__(self, root: str, bench: str = "", run_name: Optional[str] = None):
        self.started = time.time()
        stamp = run_name or datetime.fromtimestamp(self.started).strftime("%Y-%m-%d_%H%M%S")
        self.folder = (Path(root) / stamp).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.bench = bench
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
                 message: str = "", trace: Optional[list] = None, folder: Optional[Path] = None) -> dict:
        if outcome not in OUTCOMES:
            raise ValueError(f"outcome {outcome!r}: one of {OUTCOMES}")
        entry = {"id": id, "outcome": outcome, "duration_s": round(duration_s, 4)}
        if spec:
            entry["spec"] = spec
        if message:
            entry["message"] = message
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
        for test in self.tests:
            summary[test["outcome"]] += 1
            for req in (test.get("spec") or {}).get("verifies", []):
                requirements.setdefault(req, []).append({"test": test["id"], "outcome": test["outcome"]})
        return {
            "run": {
                "bench": self.bench,
                "started": datetime.fromtimestamp(self.started).astimezone().isoformat(timespec="seconds"),
                "duration_s": round(time.time() - self.started, 3),
                "summary": summary,
            },
            "tests": self.tests,
            "requirements": requirements,
        }

    def write(self) -> Path:
        self.path.write_text(json.dumps(self.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return self.path


def _safe(test_id: str, limit: int = 120) -> str:
    """Folder name of a test id: tests/test_a.py::Cls::test_b[x] -> test_a__Cls__test_b_x_"""
    name = test_id.split("/")[-1].replace(".py::", "__").replace("::", "__")
    name = re.sub(r"[^\w.-]", "_", name)
    return name[:limit]
