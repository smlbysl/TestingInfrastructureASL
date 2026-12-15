"""Report of a test run: results/<run>/report.json, results.jsonl, trace_matrix.csv and a folder per test.

    report = RunReport("results", bench="sim")
    folder = report.test_folder("tests/test_motor.py::test_tc001_mode", name="MOTOR-TC001")
                                                                       # results/<run>/MOTOR-TC001_204512/
    folder = report.test_folder("...::TestPower::test_on", name="test_on", group="TestPower")
                                                                       # results/<run>/TestPower_204513/test_on_204513/
    report.add_test(id=..., outcome="passed", duration_s=0.4, spec=spec.as_dict(), trace=records, ...)
    report.write()                                                     # report.json (also after every test)

report.json:
    run           bench, variant, start, duration, summary (passed / failed / skipped / error), skipped (test,
                  reason), not_covered (count), baseline (git commit, versions, platform, station, export hash,
                  Bench.baseline() of the project: SUT id ...), bench_info (Bench.describe(): class, station,
                  channels with adapter and line, adapters, power, DUT, nodes, operator, rules)
    tests         one entry per test: id, tc_id, outcome, duration_s, spec, message (why it failed / skipped),
                  steps (title, requirements, checks, passed), trace (records of asl_testing/testing/trace.py),
                  rules (active, allowed, suspended, violations), folder
    requirements  requirement id -> the tests that verify it: outcome, level, kinds, technique
    coverage      requirement id -> NORMAL / ROBUSTNESS counts, tests, status (COVERED / NORMAL_ONLY /
                  ROBUSTNESS_ONLY / NOT_COVERED: in the export but no test)
    suites        suite of @spec -> test ids
    impact        tests written for an older revision of a requirement (only with a requirement export:
                  RunReport(..., revisions=read_revisions("export.csv")))

results.jsonl     one line per test (written when the test ends): nodeid, phase, verdict (PASS / FAIL / ERROR /
                  SKIP), duration_s, tc_id, description, requirements, preconditions, level, techniques, steps
trace_matrix.csv  Gereksinim; Test durumları; Normal; Sağlamlık; Durum (one row per requirement)
report.html       the page over report.json (asl_testing/report/html.py, written by the pytest plugin at the end)

Folder of a test (everything of that test in one place): log.txt, trace.json, traffic.csv (its packets, by
the bench's CommLogger), result.json (its entry of report.json without the trace). Name: test case id (or test
name) + start time HHMMSS; the tests of a class under a folder of the class (class name + time of its first test).

This module does not know pytest.
"""

__author__ = "İsmail Baysal"

import csv
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from asl_testing.testing.spec import parse_revision

OUTCOMES = ("passed", "failed", "skipped", "error")
VERDICTS = {"passed": "PASS", "failed": "FAIL", "error": "ERROR", "skipped": "SKIP"}
MATRIX_COLUMNS = ("Gereksinim", "Test durumları", "Normal", "Sağlamlık", "Durum")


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
        self.baseline: dict = {}                            # what the run was made with (collect_baseline)
        self.bench_info: dict = {}                          # what the bench is made of (Bench.describe())
        self.tests: list[dict] = []
        self._groups: dict[str, Path] = {}

    @property
    def path(self) -> Path:
        return self.folder / "report.json"

    @property
    def results_path(self) -> Path:
        return self.folder / "results.jsonl"

    @property
    def matrix_path(self) -> Path:
        return self.folder / "trace_matrix.csv"

    def test_folder(self, test_id: str, name: str = "", group: str = "") -> Path:
        """Folder of a test (created): <name>_<HHMMSS>, under <group>_<HHMMSS> of its class if group is given.
        name: test case id or test name (default: from test_id)."""
        stamp = datetime.now().strftime("%H%M%S")
        base = self.folder
        if group:
            if group not in self._groups:
                self._groups[group] = _new_folder(self.folder, f"{_safe_name(group)}_{stamp}")
            base = self._groups[group]
        return _new_folder(base, f"{_safe_name(name) if name else _safe(test_id)}_{stamp}")

    def add_test(self, id: str, outcome: str, duration_s: float, spec: Optional[dict] = None,
                 message: str = "", trace: Optional[list] = None, folder: Optional[Path] = None,
                 rules: Optional[dict] = None, tc_id: str = "") -> dict:
        """One test; also its line in results.jsonl. tc_id: id of the test case (default: spec id, else id)."""
        if outcome not in OUTCOMES:
            raise ValueError(f"outcome {outcome!r}: one of {OUTCOMES}")
        tc_id = tc_id or (spec or {}).get("id") or id
        entry = {"id": id, "tc_id": tc_id, "outcome": outcome, "duration_s": round(duration_s, 4)}
        if spec:
            entry["spec"] = spec
        if message:
            entry["message"] = message
        if rules:
            entry["rules"] = rules
        entry["trace"] = trace or []
        entry["steps"] = steps_of(entry["trace"], (spec or {}).get("requirements", []))
        if folder is not None:
            entry["folder"] = str(folder)
            (folder / "trace.json").write_text(json.dumps(entry["trace"], ensure_ascii=False, indent=2),
                                               encoding="utf-8")
            result = test_result(entry)
            (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        self.tests.append(entry)
        with open(self.results_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(result_line(entry), ensure_ascii=False) + "\n")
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
                entry = {"test": test["id"], "tc_id": test.get("tc_id", test["id"]), "outcome": test["outcome"]}
                entry.update({k: info[k] for k in ("level", "kinds", "technique") if k in info})
                requirements.setdefault(req, []).append(entry)
                counts = coverage.setdefault(req, {"NORMAL": 0, "ROBUSTNESS": 0, "tests": []})
                for kind in info.get("kinds") or ["NORMAL"]:
                    counts[kind] += 1
                if entry["tc_id"] not in counts["tests"]:
                    counts["tests"].append(entry["tc_id"])
            if info.get("suite"):
                suites.setdefault(info["suite"], []).append(test["id"])
            for req, rev in _followed_revisions(info).items():
                current = self.revisions.get(req)
                if current and current != rev:
                    impact.append({"test": test["id"], "requirement": req, "test_revision": rev,
                                   "current_revision": current})
        for req in self.revisions:                          # requirements of the export with no test
            coverage.setdefault(req, {"NORMAL": 0, "ROBUSTNESS": 0, "tests": []})
        for counts in coverage.values():
            counts["status"] = coverage_status(counts["NORMAL"], counts["ROBUSTNESS"])
        skipped = [{"test": t["id"], "tc_id": t.get("tc_id", t["id"]), "reason": t.get("message", "")}
                   for t in self.tests if t["outcome"] == "skipped"]
        out = {
            "run": {
                "bench": self.bench,
                **({"variant": self.variant} if self.variant else {}),
                "started": datetime.fromtimestamp(self.started).astimezone().isoformat(timespec="seconds"),
                "duration_s": round(time.time() - self.started, 3),
                "summary": summary,
                "skipped": skipped,
                "not_covered": sum(1 for c in coverage.values() if c["status"] == "NOT_COVERED"),
                **({"baseline": self.baseline} if self.baseline else {}),
                **({"bench_info": self.bench_info} if self.bench_info else {}),
            },
            "tests": self.tests,
            "requirements": requirements,
            "coverage": coverage,
            "suites": suites,
        }
        if self.revisions:
            out["impact"] = impact
        return out

    write_interval = 10.0           # seconds between two writes of report.json during a run (write_if_due)

    def write(self) -> Path:
        """report.json and trace_matrix.csv. Written to a temporary file and moved in place, so a run that
        stops while writing leaves the earlier complete file, never half of one."""
        data = self.as_dict()
        _write_atomic(self.path, json.dumps(data, ensure_ascii=False, indent=2))
        write_matrix(self.matrix_path, data["coverage"])
        self._written = time.monotonic()
        return self.path

    def write_if_due(self) -> Optional[Path]:
        """write() at most every write_interval seconds (after a test): a long run does not rewrite the whole
        report after every test. results.jsonl and the test folders are written at once anyway."""
        if time.monotonic() - getattr(self, "_written", float("-inf")) < self.write_interval:
            return None
        return self.write()


def coverage_status(normal: int, robustness: int) -> str:
    if normal and robustness:
        return "COVERED"
    if normal:
        return "NORMAL_ONLY"
    if robustness:
        return "ROBUSTNESS_ONLY"
    return "NOT_COVERED"


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_matrix(path: Path, coverage: dict) -> None:
    """trace_matrix.csv: requirement -> test cases, normal / robustness (Y / N), status."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(MATRIX_COLUMNS)
        for req in sorted(coverage):
            c = coverage[req]
            out.writerow([req, "; ".join(c["tests"]), "Y" if c["NORMAL"] else "N", "Y" if c["ROBUSTNESS"] else "N",
                          c["status"]])


def steps_of(records: list, requirements=()) -> list[dict]:
    """Steps of a test from its trace: title, requirements (empty: the test's), checks, passed.
    Checks outside every step go to a step without a title."""
    steps: list[dict] = []
    by_no: dict = {}
    loose: Optional[dict] = None
    for r in records:
        kind = r.get("kind")
        if kind == "step":
            entry = {"title": r.get("title", ""), "requirements": r.get("requirements") or list(requirements),
                     "checks": [], "passed": True}
            by_no[r.get("no")] = entry
            steps.append(entry)
        elif kind == "step_end" and r.get("result") == "fail" and r.get("no") in by_no:
            by_no[r["no"]]["passed"] = False
            by_no[r["no"]]["error"] = r.get("detail", "")
        elif kind == "check":
            item = {"what": r.get("what", ""), "passed": r.get("result") == "pass"}
            for key in ("logic", "expected", "actual", "timestamp_utc"):
                if key in r:
                    item[key] = r[key]
            if r.get("detail") and "logic" not in r:
                item["detail"] = r["detail"]
            owner = by_no.get(r.get("step_no"))
            if owner is None:
                if loose is None:
                    loose = {"title": "", "requirements": list(requirements), "checks": [], "passed": True}
                    steps.append(loose)
                owner = loose
            owner["checks"].append(item)
            owner["passed"] = owner["passed"] and item["passed"]
    return steps


def test_result(test: dict) -> dict:
    """result.json of a test: who it is and what it verifies (@spec: id, title, description, requirements, level,
    technique, kinds, priority, preconditions ...), then the verdict, its steps with their checks, rules."""
    info = dict(test.get("spec") or {})
    info.pop("id", None)
    out = {"tc_id": test.get("tc_id", test["id"]), "nodeid": test["id"],
           "title": info.pop("title", ""), "description": info.pop("description", ""),
           "requirements": info.pop("requirements", [])}
    out.update(info)                                        # level, technique, kinds, priority, preconditions ...
    out.update({"outcome": test["outcome"], "verdict": VERDICTS[test["outcome"]], "duration_s": test["duration_s"]})
    for key in ("message", "steps", "rules", "folder"):
        if test.get(key):
            out[key] = test[key]
    return out


def result_line(test: dict) -> dict:
    """The results.jsonl line of a test (report.json tests entry)."""
    info = test.get("spec") or {}
    line = {"nodeid": test["id"], "phase": "call", "verdict": VERDICTS[test["outcome"]],
            "duration_s": test["duration_s"], "tc_id": test.get("tc_id", test["id"]),
            "description": info.get("description", ""),
            "requirements": ", ".join(info.get("requirements", [])),
            "preconditions": " | ".join(info.get("preconditions", [])),
            "level": info.get("level") or "", "techniques": ", ".join(info.get("technique", [])),
            "steps": test.get("steps", [])}
    if test.get("message"):
        line["message"] = test["message"]
    return line


def collect_baseline(root: str = ".", export: Optional[str] = None, **more) -> dict:
    """What the run is made with: git commit (and uncommitted changes), versions, platform, requirement export
    file and its sha256; more: station, variant, SUT id of Bench.baseline() ..."""
    from asl_testing import __version__
    out = {"python": platform.python_version(), "asl_testing": __version__,
           "platform": platform.platform(), "host": platform.node()}
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=5)
        if commit.returncode == 0:
            dirty = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True,
                                   timeout=5)
            out["git_commit"] = commit.stdout.strip()
            out["git_dirty"] = bool(dirty.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    if "pytest" in sys.modules:
        out["pytest"] = getattr(sys.modules["pytest"], "__version__", "")
    if export:
        out["requirements_export"] = str(export)
        out["requirements_export_sha256"] = hashlib.sha256(Path(export).read_bytes()).hexdigest()
    out.update({k: v for k, v in more.items() if v not in (None, "")})
    return out


def read_revisions(path: str) -> dict[str, str]:
    """Requirement export (CSV with the column id, optional revision) -> {id: revision or ""}.
    Its ids are the requirements of the project: NOT_COVERED in the matrix, unknown ids in strict mode."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {row["id"].strip(): (row.get("revision") or "").strip() for row in csv.DictReader(f) if row.get("id")}


def _followed_revisions(info: dict) -> dict[str, str]:
    """Requirement id -> revision the test follows, from the history of its spec dict (latest wins)."""
    out = {}
    for change in info.get("history", []):
        rev = parse_revision(change.get("requirement", ""))
        if rev:
            out[rev[0]] = rev[1]
    return out


def _safe_name(name: str, limit: int = 100) -> str:
    """A name usable as a folder name: DEV_MODES-TC002[OFF 1] -> DEV_MODES-TC002_OFF_1_"""
    return re.sub(r"[^\w.-]", "_", name)[:limit]


def _new_folder(parent: Path, name: str) -> Path:
    """parent/name created; name_2, name_3 ... if it is taken (the same test twice in a second)."""
    folder, n = parent / name, 1
    while folder.exists():
        n += 1
        folder = parent / f"{name}_{n}"
    folder.mkdir(parents=True)
    return folder


def _safe(test_id: str, limit: int = 120) -> str:
    """Folder name of a test id: tests/test_a.py::Cls::test_b[x] -> test_a__Cls__test_b_x_"""
    name = test_id.split("/")[-1].replace(".py::", "__").replace("::", "__")
    name = re.sub(r"[^\w.-]", "_", name)
    return name[:limit]
