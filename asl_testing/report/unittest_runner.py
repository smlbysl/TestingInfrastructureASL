"""Run report of plain unittest runs: the same results folder as under pytest.

    asl unittest discover -s tests -t .           # like python -m unittest ... (python -m asl_testing.report.unittest_runner)
    asl unittest tests.test_modes -v

    # in a test file or a script of the project
    from asl_testing.report.unittest_runner import ReportRunner
    unittest.main(testRunner=ReportRunner())

results/<run>/ gets what the pytest plugin writes: one folder per test (log.txt, trace.json, traffic.csv: its
packets, result.json; the tests of a class under <class>_<HHMMSS>/), report.json, results.jsonl,
trace_matrix.csv, test.log, traffic.csv (every packet of the run) and report.html. Every unittest.TestCase is
reported; BenchTestCase / CheckedTestCase tests also bring their steps, checks and rules.

Settings (asl_testing/station/settings.py): [tool.asl.report] folder / files of pyproject.toml, or [report] of the
selected station file (ASL_STATION); files = [] writes no report. [tool.asl] strict turns strict mode on before
the tests are imported.
"""

__author__ = "İsmail Baysal"

import inspect
import logging
import os
import sys
import time
import unittest
from typing import Optional

from asl_testing.testing import trace
from asl_testing.report.html import write_html
from asl_testing.report.run_report import RunReport, collect_baseline
from asl_testing.testing import strict
from asl_testing.bench.run import forget_when_opened, opened_bench, run_station, run_station_file, when_opened
from asl_testing.station.settings import check_environment, report_files, run_settings
from asl_testing.testing.spec import report_id, spec_of

LOG_FORMAT = "%(asctime)s.%(msecs)03d %(levelname)-7s %(name)s: %(message)s"


class ReportResult(unittest.TextTestResult):
    """TextTestResult that writes every test to a RunReport (set by ReportRunner)."""

    report: Optional[RunReport] = None
    traffic = True
    html = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._test: Optional[dict] = None           # the running test: folder, handler, outcome ...
        self._own_trace = False
        self._loggers: list = []
        self._run_handler: Optional[logging.Handler] = None

    # ---------------------------------------------------------------- run

    def startTestRun(self):
        super().startTestRun()
        if self.report is None:
            return
        self._run_handler = logging.FileHandler(self.report.folder / "test.log", encoding="utf-8")
        self._run_handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt="%Y-%m-%dT%H:%M:%S"))
        logging.getLogger().addHandler(self._run_handler)
        logger = logging.getLogger("asl_testing")
        if logger.level == logging.NOTSET:
            logger.setLevel(logging.INFO)
        when_opened(self._bench_opened)

    def stopTestRun(self):
        super().stopTestRun()
        if self.report is None:
            return
        forget_when_opened(self._bench_opened)
        if self.report.tests:
            self.report.write()
            if self.html:
                write_html(self.report.folder)
        if self._run_handler is not None:
            logging.getLogger().removeHandler(self._run_handler)
            self._run_handler.close()

    def _bench_opened(self, bench) -> None:
        """The shared bench was opened (in the setUp of the first bench test): baseline, bench_info, traffic."""
        report = self.report
        report.bench = report.bench or bench.name or type(bench).__name__
        report.baseline.update({"bench": bench.name or type(bench).__name__,
                                **({"variant": bench.variant} if bench.variant else {}), **bench.baseline()})
        if not report.bench_info:
            report.bench_info = bench.describe()
        if bench.variant:
            report.variant = bench.variant
        if self.traffic:
            from asl_testing.services.comm_logger import CommLogger
            self._loggers.append(bench.service(CommLogger(bench.comm, str(report.folder / "traffic.csv"),
                                                          test_file=self._test_traffic)))

    def _test_traffic(self) -> Optional[str]:
        return str(self._test["folder"] / "traffic.csv") if self._test is not None else None

    # ---------------------------------------------------------------- one test

    def startTest(self, test):
        super().startTest(test)
        if self.report is None:
            return
        method = getattr(test, getattr(test, "_testMethodName", ""), None)
        info = spec_of(method)
        name = getattr(test, "_testMethodName", "") or test.id()
        try:
            file = inspect.getsourcefile(type(test)) or ""
        except TypeError:
            file = ""
        tc_id = report_id(info, file, name, test.id())
        folder = self.report.test_folder(test.id(), name if tc_id == test.id() else tc_id,   # tc id, else name
                                         type(test).__name__)
        handler = logging.FileHandler(folder / "log.txt", encoding="utf-8")
        handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt="%H:%M:%S"))
        logging.getLogger().addHandler(handler)
        self._own_trace = trace.current() is None             # CheckedTestCase began it already
        if self._own_trace:
            trace.begin(test.id(), tc_id, info.requirements if info else ())
        self._test = {"id": test.id(), "tc_id": tc_id, "spec": info, "folder": folder, "handler": handler,
                      "started": time.perf_counter(), "outcome": "passed", "message": "",
                      "group": getattr(type(test), "suite", None)}

    def stopTest(self, test):
        if self.report is not None and self._test is not None:
            self._finish()
        super().stopTest(test)

    def _finish(self) -> None:
        t = self._test
        bench = opened_bench()
        rules = None
        if bench is not None:
            bench.flush()                                     # the test's events reach its trace and traffic.csv
            engine = bench.rules
            if engine is not None and engine.last is not None:
                rules = engine.last.as_dict()
                engine.last = None
        for logger in self._loggers:
            logger.end_test()
        records = trace.end() if self._own_trace else (trace.current().snapshot() if trace.current() else [])
        self._own_trace = False
        spec_dict = t["spec"].as_dict() if t["spec"] else None
        if spec_dict is not None and not spec_dict.get("suite") and isinstance(t["group"], str):
            spec_dict["suite"] = t["group"]
        self._test = None
        self.report.add_test(id=t["id"], outcome=t["outcome"], duration_s=time.perf_counter() - t["started"],
                             spec=spec_dict, message=t["message"][:2000], trace=records, folder=t["folder"],
                             rules=rules, tc_id=t["tc_id"])
        self.report.write_if_due()
        logging.getLogger().removeHandler(t["handler"])
        t["handler"].close()

    # ---------------------------------------------------------------- outcomes

    def _set(self, outcome: str, message: str = "") -> None:
        t = self._test
        if t is None:
            return
        rank = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}
        if rank[outcome] > rank[t["outcome"]]:
            t["outcome"] = outcome
        if message and not t["message"]:
            t["message"] = message

    def _text(self, err) -> str:
        exc = err[1]
        return f"{type(exc).__name__}: {exc}" if exc is not None else ""

    def addError(self, test, err):
        super().addError(test, err)
        if self._test is None and self.report is not None:   # setUpClass / setUpModule: no startTest
            self.report.add_test(id=str(test), outcome="error", duration_s=0.0, message=self._text(err)[:2000])
            return
        self._set("error", self._text(err))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._set("failed", self._text(err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        if self._test is None and self.report is not None:   # a skipped class: no startTest
            self.report.add_test(id=str(test), outcome="skipped", duration_s=0.0, message=reason)
            return
        self._set("skipped", reason)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._set("failed", "unexpected success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            failed = issubclass(err[0], test.failureException)
            self._set("failed" if failed else "error", f"{subtest._subDescription()}: {self._text(err)}")


class ReportRunner(unittest.TextTestRunner):
    """TextTestRunner whose run writes results/<run>/ (see the module).

    results: root folder of the runs (default: [tool.asl.report] folder); run_name: the folder of this run
    (default: date and time); traffic / html: None = as the settings say ([tool.asl.report] files)."""

    resultclass = ReportResult

    def __init__(self, *args, results: Optional[str] = None, run_name: Optional[str] = None,
                 traffic: Optional[bool] = None, html: Optional[bool] = None, **kwargs):
        super().__init__(*args, **kwargs)
        settings = run_settings(run_station_file())
        files = report_files(settings)
        folder = settings["report"]["folder"]
        if not os.path.isabs(folder):
            from asl_testing.station.file import find_root
            folder = str(find_root() / folder)                # relative to the project root, as under pytest
        self.results = results or folder
        self.run_name = run_name
        self.enabled = "json" in files
        self.traffic = "traffic" in files if traffic is None else traffic
        self.html = "html" in files if html is None else html
        self.report: Optional[RunReport] = None

    def _makeResult(self):
        result = super()._makeResult()
        if not self.enabled:                                  # [tool.asl.report] files = []
            result.report, result.traffic, result.html = None, False, False
            return result
        self.report = RunReport(self.results, run_name=self.run_name)
        self.report.baseline = collect_baseline(".", station=run_station() or None)
        result.report, result.traffic, result.html = self.report, self.traffic, self.html
        return result

    def run(self, test):
        out = super().run(test)
        if self.report is not None and self.report.tests:
            self.stream.writeln(f"asl_testing report: {self.report.path}")
            html = self.report.folder / "report.html"
            if html.exists():
                self.stream.writeln(f"asl_testing html:   {html}")
        return out


def main(argv=None) -> None:
    """asl unittest <unittest arguments>  (python -m asl_testing.report.unittest_runner ...)"""
    args = list(sys.argv[1:] if argv is None else argv)
    removed = [a for a in args if a in ("--results", "--no-traffic", "--no-html")]
    if removed:
        raise SystemExit(f"asl unittest: {', '.join(removed)} removed: [tool.asl.report] folder / files "
                         f"(docs/local-ai/kullanim/15_ayarlar.md)")
    if "" not in sys.path and os.getcwd() not in sys.path:
        sys.path.insert(0, os.getcwd())                       # like python -m unittest: the project's modules
    check_environment()
    if run_settings(run_station_file())["strict"]:
        strict.enable()                                       # before the test files are imported (@spec)
    unittest.main(module=None, argv=["asl unittest", *args], testRunner=ReportRunner)


if __name__ == "__main__":
    main()
