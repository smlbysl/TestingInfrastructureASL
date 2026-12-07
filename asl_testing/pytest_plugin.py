"""pytest plugin of asl_testing: the bench of the run, fixtures, @spec, trace and report.json.

The only module that knows pytest. Turned on in pytest.ini:

    [pytest]
    addopts = -p asl_testing.pytest_plugin --bench=sim
    asl_benches = benches.sim benches.lab1          # modules of the benches (registered by name on import)
    asl_results = results                           # folder of the reports (default: results)

    pytest                          # bench from addopts (sim)
    pytest --bench=lab1             # another station; the tests do not change
    pytest -m requirement           # only tests with @spec
    pytest -k SRS-123               # tests that verify SRS-123
    pytest --asl-requirements=export.csv   # report.json "impact": tests of requirements whose revision changed
    pytest --no-asl-report          # no results folder
    pytest --no-asl-traffic         # no results/<run>/traffic.csv

Fixtures:
    bench      the opened bench of the run (session; closed at the end)
    comm       Comm of the bench, clean state (bench.reset()); periodic sends stopped after the test, link
               problems warned
    adapter    adapter of the bench
    rules      rule engine of the test (asl_testing/rules.py): add, allow, suspended, expect_violation

Markers:
    @pytest.mark.rules(Counter(status, "counter"))     # rules of a test (pytestmark: of a module)
    @pytest.mark.allow("integrity")                    # the rule only warns in this test

Rules: the bench's default_rules() in every test that uses comm. After the body a "fail" violation FAILs the
test, an "error" violation (LinkOk) makes it an ERROR; report.json lists the rules of every test.

Every test (also unittest classes) gets a trace (asl_testing/trace.py) and a folder in
results/<run>/<test>/ (log.txt, trace.json); results/<run>/report.json collects them with the @spec of
each test and a requirement -> tests table.

Marker hardware: skipped unless ASL_HARDWARE=1.
"""

__author__ = "İsmail Baysal"

import logging
import os
import sys
import time

import pytest

from asl_testing import trace
from asl_testing.bench import close_shared_bench, opened_bench, shared_bench, use_bench
from asl_testing.report import RunReport, read_revisions
from asl_testing.services.comm_logger import CommLogger
from asl_testing.spec import spec_of

HARDWARE = os.environ.get("ASL_HARDWARE") == "1"
_REPORT = pytest.StashKey[RunReport]()
_RESULT = pytest.StashKey[dict]()
_RULE_ERRORS = pytest.StashKey[list]()
LOG_FORMAT = "%(asctime)s.%(msecs)03d %(levelname)-7s %(name)s: %(message)s"


def pytest_addoption(parser):
    group = parser.getgroup("asl_testing")
    group.addoption("--bench", default=None, help="bench (station) of the run, by name: sim, lab1 ...")
    group.addoption("--asl-results", default=None, help="folder of the reports (default: ini asl_results)")
    group.addoption("--no-asl-report", action="store_true", help="no report.json and no folders per test")
    group.addoption("--asl-requirements", default=None,
                    help="requirement export (CSV: id, revision): report.json lists tests of changed requirements")
    group.addoption("--no-asl-traffic", action="store_true", help="no traffic.csv of the run")
    parser.addini("asl_benches", type="args", default=[], help="modules of the benches, e.g. benches.sim")
    parser.addini("asl_results", default="results", help="folder of the reports")


def pytest_configure(config):
    config.addinivalue_line("markers", "hardware: runs against the real target (skipped unless ASL_HARDWARE=1)")
    config.addinivalue_line("markers", "requirement(*ids): requirements the test verifies (set by @spec)")
    config.addinivalue_line("markers", "rules(*rules): rules checked during the test (asl_testing.rules)")
    config.addinivalue_line("markers", "allow(*names): these rules only warn in the test")
    name = config.getoption("--bench") or os.environ.get("ASL_BENCH", "")
    if name:
        use_bench(name, config.getini("asl_benches"))
    if not config.getoption("--no-asl-report"):
        root = config.getoption("--asl-results") or config.getini("asl_results")
        export = config.getoption("--asl-requirements")
        config.stash[_REPORT] = RunReport(root, bench=name, revisions=read_revisions(export) if export else None)
    logger = logging.getLogger("asl_testing")
    if logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)


def pytest_collection_modifyitems(config, items):
    skip = pytest.mark.skip(reason="hardware tests: set ASL_HARDWARE=1")
    for item in items:
        info = spec_of(getattr(item, "obj", None))
        if info is not None:
            item.add_marker(pytest.mark.requirement(*info.requirements))
            item.extra_keyword_matches.update({info.id, *info.requirements})
        if not HARDWARE and "hardware" in item.keywords:
            item.add_marker(skip)


# ---------------------------------------------------------------- fixtures

@pytest.fixture(scope="session")
def bench(request):
    """The opened bench of the run (selected with --bench); closed at the end of the session.

    With a report: every packet of the run in results/<run>/traffic.csv (--no-asl-traffic: not written).
    """
    opened = shared_bench()
    report = request.config.stash.get(_REPORT, None)
    if report is not None and not request.config.getoption("--no-asl-traffic"):
        opened.service(CommLogger(opened.comm, str(report.folder / "traffic.csv")))
    return opened


@pytest.fixture
def comm(bench, request):
    """Opened Comm of the bench, clean state; periodic sends stopped after the test.

    Rules of the test: bench.default_rules(), then the rules / allow markers (module or test).
    A rule violation of severity "error" makes the test an ERROR here (its teardown).
    """
    bench.reset()
    for mark in request.node.iter_markers("rules"):
        bench.rules.add(*mark.args)
    for mark in request.node.iter_markers("allow"):
        bench.rules.allow(*mark.args)
    yield bench.comm
    bench.comm.stop_all()
    bench.end_test()                            # subscribers of the test go; the ones from before stay
    errors = request.node.stash.get(_RULE_ERRORS, [])
    if errors:
        pytest.fail("environment: " + "; ".join(errors), pytrace=False)


@pytest.fixture
def rules(bench, comm):
    """Rule engine of the test: rules.add(...), rules.suspended("counter"), rules.expect_violation(...)."""
    return bench.rules


@pytest.fixture
def adapter(bench):
    """Adapter of the bench."""
    return bench.adapter


@pytest.fixture(autouse=True)
def _asl_record(request):
    """Trace and log of every test; written to the report after the test."""
    report = request.config.stash.get(_REPORT, None)
    folder = report.test_folder(request.node.nodeid) if report is not None else None
    handler = None
    if folder is not None:
        handler = logging.FileHandler(folder / "log.txt", encoding="utf-8")
        handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt="%H:%M:%S"))
        logging.getLogger().addHandler(handler)
    trace.begin(request.node.nodeid)
    try:
        yield
    finally:
        bench = opened_bench()
        if bench is not None:
            bench.flush()                       # events of the test reach the trace first
        request.node.stash.setdefault(_RESULT, {}).update(trace=trace.end(), folder=folder)
        if handler is not None:
            logging.getLogger().removeHandler(handler)
            handler.close()


# ---------------------------------------------------------------- rules

@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """After the test body: the verdict of the rules. A "fail" violation FAILs the test even if the body passed;
    an "error" violation is raised in the teardown of comm (ERROR)."""
    try:
        return (yield)
    finally:
        bench = opened_bench()
        engine = bench.rules if bench is not None else None
        result = engine.finish() if engine is not None else None   # None: not begun, or finished by the test
        if engine is not None and engine.last is not None:
            item.stash.setdefault(_RESULT, {})["rules"] = engine.last.as_dict()
            engine.last = None                                     # not given to the next test
        if result is not None:
            item.stash[_RULE_ERRORS] = result.errors
            if result.failures and sys.exc_info()[0] is None:
                pytest.fail("\n".join(result.failures), pytrace=False)


# ---------------------------------------------------------------- report

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    result = item.stash.setdefault(_RESULT, {})
    result.setdefault("duration", 0.0)
    result["duration"] += rep.duration
    if rep.when == "setup":
        result["started"] = time.time()
    if rep.failed:
        if rep.when == "call":
            result.setdefault("outcome", "failed")
        else:
            result.setdefault("outcome", "error")
        result.setdefault("message", _message(rep, call))
    elif rep.skipped and "outcome" not in result:
        result["outcome"] = "skipped"
        result["message"] = _message(rep, call)
    if rep.when == "teardown":
        _finish(item)


def _finish(item) -> None:
    report = item.config.stash.get(_REPORT, None)
    if report is None:
        return
    result = item.stash[_RESULT]
    info = spec_of(getattr(item, "obj", None))
    report.add_test(id=item.nodeid, outcome=result.get("outcome", "passed"), duration_s=result["duration"],
                    spec=info.as_dict() if info else None, message=result.get("message", ""),
                    trace=result.get("trace", []), folder=result.get("folder"), rules=result.get("rules"))
    report.write()                              # also after every test: a broken run keeps what was done


def _message(rep, call) -> str:
    if call.excinfo is not None:
        if rep.skipped and isinstance(rep.longrepr, tuple):
            return str(rep.longrepr[2])
        return call.excinfo.exconly()[:2000]
    if isinstance(rep.longrepr, tuple):
        return str(rep.longrepr[2])
    return str(rep.longrepr or "")[:2000]


def pytest_sessionfinish(session):
    report = session.config.stash.get(_REPORT, None)
    if report is not None and report.tests:
        report.write()
    close_shared_bench()


def pytest_terminal_summary(terminalreporter, config):
    report = config.stash.get(_REPORT, None)
    if report is not None and report.tests:
        terminalreporter.write_line(f"asl_testing report: {report.path}")
