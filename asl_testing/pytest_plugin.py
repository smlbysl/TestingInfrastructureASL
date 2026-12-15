"""pytest plugin of asl_testing: the bench of the run, fixtures, @spec, trace and report.json.

The only module that knows pytest. Turned on in pytest.ini / pyproject.toml:

    [pytest]                                        # [tool.pytest.ini_options] in pyproject.toml
    addopts = -p asl_testing.pytest_plugin

    pytest                          # [tool.asl] station of pyproject.toml (e.g. sim)
    pytest --station=lab2           # station file stations/lab2.toml (or a bench name of [tool.asl] benches)
    pytest --phase=powerup          # only the tests of a phase
    pytest -m requirement           # only tests with @spec
    pytest -k SRS-123               # tests that verify SRS-123

Everything else is a setting, not an option (asl_testing/station/settings.py): [tool.asl] of pyproject.toml, and the
station file for station_check / strict / requirements / hardware / [report]:

    [tool.asl]
    station = "sim"
    benches = ["benches.sim"]                       # Bench classes selected by name
    phases = ["powerup", "operational", "malfunction"]
    strict = false                                  # rules of the test standard (asl_testing/testing/strict.py)
    requirements = "export.csv"                     # report.json "impact": tests of requirements whose revision changed
    [tool.asl.report]
    folder = "results"
    files = ["json", "html", "traffic", "live"]     # [] = no results folder

Fixtures:
    bench      the opened bench of the run (session; closed at the end)
    comm       Comm of the bench, clean state (bench.reset(); a class with reset = "class": reset once for the
               class, each test bench.begin_test()); periodic sends stopped after the test, link
               problems warned
    adapter    adapter of the bench
    rules      rule engine of the test (asl_testing/testing/rules.py): add, allow, suspended, expect_violation
    dut        DUT of the bench (asl_testing/bench/dut.py) in the start state of the test's phase

Decorators (asl_testing/testing/marks.py, the same in unittest classes):
    @use_rules(speed_in_range)                         # rules of a test or a class
    @allow("integrity")                                # the rule only warns in this test
    @precondition(dut_operational)                     # fn(bench) before the body; not met -> ERROR

Markers:
    @pytest.mark.rules(Counter(status, "counter"))     # rules of a test (pytestmark: of a module)
    @pytest.mark.allow("integrity")                    # the rule only warns in this test
    @pytest.mark.phase("operational")                  # phase: order of the run and start state of dut

Phases ([tool.asl] phases = ["powerup", "operational", "malfunction"]): tests without a phase first, then phase by phase;
pytest --phase=powerup runs one phase. A failed powerup test makes the dut tests of later phases ERRORs.

Rules: the bench's default_rules() in every test that uses comm. After the body a "fail" violation FAILs the
test, an "error" violation (LinkOk) makes it an ERROR; report.json lists the rules of every test.

Every test (also unittest classes) gets a trace (asl_testing/testing/trace.py) and a folder with everything of it:
results/<run>/<tc id or test name>_<HHMMSS>/ (log.txt, trace.json, traffic.csv: its packets, result.json); the
tests of a class under results/<run>/<class>_<HHMMSS>/; results/<run>/report.json collects them with the @spec of
each test and a requirement -> tests table; results.jsonl (one line per test), trace_matrix.csv
(requirement -> test cases, COVERED / NORMAL_ONLY / ROBUSTNESS_ONLY / NOT_COVERED) and test.log (log of the
run) beside it. --junitxml gets tc_id, description, requirements, level, technique and steps of every test as
properties. Checks (asl_testing/testing/checks.py): a failed check FAILs the test after its body, all listed.

Marker hardware: skipped unless hardware = true (station file or [tool.asl]).
"""

__author__ = "İsmail Baysal"

import argparse
import json
import logging
import os
import sys
import time
import unittest

import pytest

from asl_testing.testing import checks
from asl_testing.testing import marks
from asl_testing.testing import strict
from asl_testing.testing import trace
from asl_testing.bench.bench import (Bench, close_shared_bench, opened_bench, run_station, shared_bench, use_bench,
                               use_station)
from asl_testing.bench.dut import DutNotReady
from asl_testing.bench.run import run_station_file, selected_name
from asl_testing.station.settings import (REMOVED_INI, REMOVED_OPTIONS, SettingsError, check_environment, report_files,
                                  run_settings)
from asl_testing.report.html import write_html
from asl_testing.report.live import LiveLog
from asl_testing.report.run_report import RunReport, collect_baseline, read_revisions
from asl_testing.services.comm_logger import CommLogger
from asl_testing.testing.spec import TC_NAME, report_id, spec_of

_SETTINGS = pytest.StashKey[dict]()            # asl_testing.station.settings.run_settings of the run
_REPORT = pytest.StashKey[RunReport]()
_RESULT = pytest.StashKey[dict]()
_RULE_ERRORS = pytest.StashKey[list]()
_GATE = pytest.StashKey[str]()                  # first failed powerup test
_TC_ID = pytest.StashKey[str]()
_EXPORT = pytest.StashKey[dict]()               # requirement export: id -> revision
_LIVE = pytest.StashKey[LiveLog]()              # results/<run>/live.jsonl (asl-ui follows the run)
LOG_FORMAT = "%(asctime)s.%(msecs)03d %(levelname)-7s %(name)s: %(message)s"
_test_folder = None                             # folder of the running test (CommLogger writes its traffic.csv)
_loggers: list = []


def _test_traffic():
    return str(_test_folder / "traffic.csv") if _test_folder is not None else None


def pytest_addoption(parser):
    group = parser.getgroup("asl_testing")
    group.addoption("--station", default=None,
                    help="station of the run: a station file (stations/<name>.toml or a path) or a bench name of "
                         "[tool.asl] benches; default [tool.asl] station (unittest: ASL_STATION)")
    group.addoption("--phase", default=None, help="run only the tests of this phase")
    for option in REMOVED_OPTIONS:                          # removed: a clear message instead of "unrecognized"
        kind = {"action": "store_true"} if option.startswith("--no-") or option == "--asl-strict" else {"default": None}
        group.addoption(option, dest="removed_" + option.strip("-").replace("-", "_"), help=argparse.SUPPRESS, **kind)
    for name in REMOVED_INI:
        parser.addini(name, default=None, help=f"removed: {REMOVED_INI[name]}")


def _removed_settings(config) -> list[str]:
    found = [f"{option} is removed: use {instead}" for option, instead in REMOVED_OPTIONS.items()
             if config.getoption("removed_" + option.strip("-").replace("-", "_"))]
    found += [f"ini {name} is removed: use {instead}" for name, instead in REMOVED_INI.items()
              if config.getini(name) not in (None, "", [])]
    return found


def pytest_configure(config):
    config.addinivalue_line("markers", "hardware: runs against the real target (skipped unless hardware = true)")
    config.addinivalue_line("markers", "requirement(*ids): requirements the test verifies (set by @spec)")
    config.addinivalue_line("markers", "rules(*rules): rules checked during the test (asl_testing.testing.rules)")
    config.addinivalue_line("markers", "allow(*names): these rules only warn in the test")
    config.addinivalue_line("markers", "phase(name): phase of the test (powerup, operational, malfunction); "
                                       "the dut fixture makes its start state, the tests run in phase order")
    problems = _removed_settings(config)
    try:
        check_environment()
    except SettingsError as error:
        problems.append(str(error))
    if problems:
        raise pytest.UsageError("asl_testing: removed options / settings (docs/local-ai/kullanim/15_ayarlar.md)\n  "
                                + "\n  ".join(problems))
    use_station(config.getoption("--station"))
    try:
        settings = run_settings(run_station_file(), config.rootpath)
    except SettingsError as error:
        raise pytest.UsageError(str(error)) from None
    config.stash[_SETTINGS] = settings
    name = selected_name() or ""
    if run_station_file():                                  # a station file: its bench (Bench.for_station)
        Bench.load(settings["benches"])
        name = f"station {run_station_file()}"
    elif name:
        use_bench(name, settings["benches"])
    if settings["strict"]:
        strict.enable()                                     # before the test files are imported (@spec)
    export = settings["requirements"]
    if export and not os.path.isabs(export):
        export = str(config.rootpath / export)
    config.stash[_EXPORT] = read_revisions(export) if export else {}
    files = report_files(settings)
    if "json" in files and not config.option.collectonly:
        root = settings["report"]["folder"]
        if not os.path.isabs(root):
            root = str(config.rootpath / root)
        report = RunReport(root, bench=name, revisions=config.stash[_EXPORT] or None)
        report.baseline = collect_baseline(str(config.rootpath), export, station=run_station_file() or None,
                                           strict=strict.enabled or None)
        config.stash[_REPORT] = report
        if "live" in files:
            live = LiveLog(report.folder)
            config.stash[_LIVE] = live
            config.add_cleanup(live.close)
        handler = logging.FileHandler(report.folder / "test.log", encoding="utf-8")
        handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt="%Y-%m-%dT%H:%M:%S"))
        logging.getLogger().addHandler(handler)
        config.add_cleanup(lambda: (logging.getLogger().removeHandler(handler), handler.close()))
    logger = logging.getLogger("asl_testing")
    if logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)


def pytest_collection_modifyitems(config, items):
    _order_by_phase(config, items)
    skip = pytest.mark.skip(reason="hardware tests: hardware = true in the station file")
    hardware = config.stash[_SETTINGS]["hardware"]
    for item in items:
        info = spec_of(getattr(item, "obj", None))
        item.stash[_TC_ID] = report_id(info, str(item.path), _name(item), item.nodeid)
        if info is not None:
            item.add_marker(pytest.mark.requirement(*info.requirements))
            item.extra_keyword_matches.update({item.stash[_TC_ID], *info.requirements})
            item.user_properties.extend([
                ("tc_id", item.stash[_TC_ID]), ("description", info.description),
                ("requirements", ", ".join(info.requirements)), ("level", info.level.value if info.level else ""),
                ("technique", ", ".join(t.value for t in info.technique))])
        if not hardware and "hardware" in item.keywords:
            item.add_marker(skip)
    if strict.enabled:
        _strict_collection(items, config.stash.get(_EXPORT, {}))


def pytest_collection_finish(session):
    live = session.config.stash.get(_LIVE, None)
    if live is not None and not session.config.option.collectonly:
        report = session.config.stash[_REPORT]
        live.run_start(station=run_station() or "", bench=report.bench, total=len(session.items))


def _name(item) -> str:
    """Function (method) name of a test, without the parameters."""
    return getattr(item, "originalname", None) or item.name.split("[")[0]


def _strict_collection(items, export: dict) -> None:
    """Strict mode: every problem of the collected tests in one error, before the run."""
    problems, seen = [], {}
    for item in items:
        name = _name(item)
        info = spec_of(getattr(item, "obj", None))
        where = f"{item.path.name}::{name}"
        if info is None:
            problems.append(f"{where}: no @spec")
        if not TC_NAME.match(name):
            problems.append(f"{where}: name is not test_tcNNN_<purpose> (e.g. test_tc001_mode_command)")
        tc = item.stash[_TC_ID]
        owner = seen.setdefault(tc, (item.path, name))
        if owner != (item.path, name) and f"{tc}:{where}" not in seen:
            seen[f"{tc}:{where}"] = True
            problems.append(f"{where}: test case id {tc} repeated ({owner[0].name}::{owner[1]})")
        if info is not None and export:
            unknown = [r for r in info.requirements if r not in export]
            if unknown:
                problems.append(f"{where}: requirements not in the export: {unknown}")
    problems = list(dict.fromkeys(problems))                # parameters of one test: once
    if problems:
        raise pytest.UsageError(f"asl strict: {len(problems)} problem(s)\n  " + "\n  ".join(problems))


def _phase_of(item):
    """Phase of a test: pytest.mark.phase, or the phase attribute of a unittest class; None if none."""
    mark = item.get_closest_marker("phase")
    if mark is not None:
        return mark.args[0]
    return getattr(getattr(item, "cls", None), "phase", None)


def _order_by_phase(config, items) -> None:
    """Tests without a phase first, then phase by phase ([tool.asl] phases); the order inside a phase stays.
    --phase keeps only that phase."""
    phases = list(config.stash[_SETTINGS]["phases"])
    only = config.getoption("--phase")
    for item in items:
        name = _phase_of(item)
        if name is not None and name not in phases:
            raise pytest.UsageError(f"{item.nodeid}: unknown phase {name!r}; [tool.asl] phases: {phases}")
    if only:
        keep = [i for i in items if _phase_of(i) == only]
        config.hook.pytest_deselected(items=[i for i in items if _phase_of(i) != only])
        items[:] = keep
    items.sort(key=lambda i: -1 if _phase_of(i) is None else phases.index(_phase_of(i)))


# ---------------------------------------------------------------- fixtures

@pytest.fixture(scope="session")
def bench(request):
    """The opened bench of the run (selected with --station); closed at the end of the session.

    With a report: every packet of the run in results/<run>/traffic.csv ([tool.asl.report] files without
    "traffic": not written);
    bench.baseline() (SUT id ...) in the baseline of the report.
    """
    opened = shared_bench()
    report = request.config.stash.get(_REPORT, None)
    if report is not None:
        report.baseline.update({"bench": opened.name or type(opened).__name__,
                                **({"variant": opened.variant} if opened.variant else {}), **opened.baseline()})
        if not report.bench_info:
            report.bench_info = opened.describe()
    if report is not None and "traffic" in report_files(request.config.stash[_SETTINGS]):
        _loggers.append(opened.service(CommLogger(opened.comm, str(report.folder / "traffic.csv"),
                                                  test_file=_test_traffic)))
    if report is not None and opened.variant:
        report.variant = opened.variant
    return opened


@pytest.fixture
def comm(bench, request):
    """Opened Comm of the bench, clean state; periodic sends stopped after the test.

    Rules of the test: bench.default_rules(), then the rules / allow markers (module or test).
    A rule violation of severity "error" makes the test an ERROR here (its teardown).
    """
    suite = _suite_of(request)
    if getattr(request.cls, "reset", "test") == "class":
        bench.begin_test(suite)                 # the class was reset once (_asl_class_reset)
    else:
        bench.reset(suite)
    for mark in request.node.iter_markers("rules"):
        bench.rules.add(*mark.args)
    for mark in request.node.iter_markers("allow"):
        bench.rules.allow(*mark.args)
    marks.apply(bench, request.function, request.cls)   # @use_rules, @allow, @precondition
    yield bench.comm
    bench.end_test()                            # its periodic sends and subscribers go; the bench's stay
    errors = request.node.stash.get(_RULE_ERRORS, []) + [f"not taken back: {p}" for p in bench.end_problems]
    if errors:
        pytest.fail("environment: " + "; ".join(errors), pytrace=False)


@pytest.fixture
def rules(bench, comm):
    """Rule engine of the test: rules.add(...), rules.suspended("counter"), rules.expect_violation(...)."""
    return bench.rules


@pytest.fixture
def dut(bench, comm, request):
    """DUT of the bench (skipped if it has none), in the start state of the test's phase.

    powerup: powered off (the test powers it); operational: ensure(OPERATIONAL); malfunction: the same, and
    power cycled after the test. If a powerup test failed, the later phases are ERRORs at once (gate).
    ensure() failing is an ERROR too: the precondition failed, not the tested behaviour.
    """
    if bench.dut is None:
        pytest.skip(f"bench {bench.name} has no DUT")
    phase = _phase_of(request.node)
    if phase is not None:
        failed = request.config.stash.get(_GATE, None)
        if failed and phase != "powerup":
            raise DutNotReady(f"DUT did not power up: {failed} failed")
        bench.dut.enter_phase(phase, suite=_suite_of(request))
    yield bench.dut
    if phase is not None:
        bench.dut.leave_phase(phase)


@pytest.fixture(scope="class", autouse=True)
def _asl_class_reset(request):
    """A pytest class with reset = "class": one bench reset before its first test (and its class fixtures);
    its tests share messages and history. unittest classes do it in setUpClass."""
    cls = request.cls
    if cls is not None and getattr(cls, "reset", "test") == "class" and not issubclass(cls, unittest.TestCase):
        request.getfixturevalue("bench").reset(cls)


def _suite_of(request):
    """The test group of a test (its suite: bench.for_suite, @precondition(scope="suite")): class or module."""
    return request.cls if request.cls is not None else request.module


@pytest.fixture(autouse=True)
def _asl_marks(request, _asl_record):
    """The test window (bench.reset / begin_test ... end_test, in the comm fixture) runs for every test that uses
    the bench, also one that asks only for bench (or a fixture made from it): what such a test changes (PSU values,
    filters ...) is taken back too. A test with @use_rules / @allow / @precondition gets it as well. unittest
    classes do it themselves (BenchTestCase)."""
    if isinstance(request.instance, unittest.TestCase) or "comm" in request.fixturenames:
        return
    if ("bench" in request.fixturenames or any(marks.of(request.function, request.cls))
            or marks.variants_of(request.function, request.cls)):
        request.getfixturevalue("comm")


@pytest.fixture
def signals(bench, comm):
    """bench.signals of the selected variant (skipped if the project has none): signals.status.wait(mode=2)."""
    if bench.signals is None:
        pytest.skip(f"bench {bench.name} has no signals ([tool.asl] signals = \"module:Name\")")
    return bench.signals


@pytest.fixture
def adapter(bench):
    """Adapter of the bench."""
    return bench.adapter


@pytest.fixture(autouse=True)
def _asl_record(request):
    """Trace and log of every test; written to the report after the test."""
    global _test_folder
    report = request.config.stash.get(_REPORT, None)
    folder = None
    if report is not None:
        name = request.node.stash.get(_TC_ID, "")
        if name == request.node.nodeid:                     # no test case id: the test name
            name = _name(request.node)
        params = request.node.name[len(_name(request.node)):]  # [OFF_1] of a parametrized test
        cls = getattr(request.node, "cls", None)
        folder = report.test_folder(request.node.nodeid, name + params, cls.__name__ if cls is not None else "")
    _test_folder = folder
    handler = None
    if folder is not None:
        handler = logging.FileHandler(folder / "log.txt", encoding="utf-8")
        handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt="%H:%M:%S"))
        logging.getLogger().addHandler(handler)
    info = spec_of(getattr(request.node, "obj", None))
    live = request.config.stash.get(_LIVE, None)
    if live is not None:
        live.test_start(request.node.nodeid, request.node.stash.get(_TC_ID, ""),
                        getattr(info, "title", "") if info is not None else "",
                        info.requirements if info is not None else ())
    trace.begin(request.node.nodeid, request.node.stash.get(_TC_ID, request.node.nodeid),
                info.requirements if info is not None else ())
    try:
        yield
    finally:
        bench = opened_bench()
        if bench is not None:
            bench.flush()                       # events of the test reach the trace (and its traffic.csv) first
        _test_folder = None
        for logger in _loggers:
            logger.end_test()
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
        failed_checks = checks.take_failures()                     # soft checks of the body (and its rules)
        failures = [checks.summary(failed_checks)] if failed_checks else []
        if result is not None:
            item.stash[_RULE_ERRORS] = result.errors
            failures += result.failures
        if failures and sys.exc_info()[0] is None:
            pytest.fail("\n".join(failures), pytrace=False)


# ---------------------------------------------------------------- report

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    if call.when == "teardown" and item.stash.get(_RESULT, {}).get("trace") and spec_of(getattr(item, "obj", None)):
        from asl_testing.report.run_report import steps_of
        steps = steps_of(item.stash[_RESULT]["trace"], spec_of(item.obj).requirements)
        item.user_properties.append(("steps", json.dumps(steps, ensure_ascii=False)))
    outcome = yield
    rep = outcome.get_result()
    result = item.stash.setdefault(_RESULT, {})
    result.setdefault("duration", 0.0)
    result["duration"] += rep.duration
    if rep.when == "setup":
        result["started"] = time.time()
    if rep.failed and rep.when == "call" and _phase_of(item) == "powerup":
        item.config.stash.setdefault(_GATE, item.nodeid)
    if rep.failed:
        if rep.when == "call" and not (call.excinfo is not None and call.excinfo.errisinstance(marks.PreconditionFailed)):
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
    spec_dict = info.as_dict() if info else None
    group = getattr(getattr(item, "cls", None), "suite", None)
    if spec_dict is not None and not spec_dict.get("suite") and isinstance(group, str):
        spec_dict["suite"] = group              # class attribute suite = "DEV.Modes": the suite of its @specs
    live = item.config.stash.get(_LIVE, None)
    if live is not None:
        live.test_end(item.nodeid, item.stash.get(_TC_ID, ""), result.get("outcome", "passed"), result["duration"],
                      result.get("message", ""))
    report.add_test(id=item.nodeid, outcome=result.get("outcome", "passed"), duration_s=result["duration"],
                    spec=spec_dict, message=result.get("message", ""),
                    trace=result.get("trace", []), folder=result.get("folder"), rules=result.get("rules"),
                    tc_id=item.stash.get(_TC_ID, ""))
    report.write_if_due()                       # during the run too (every write_interval s): a broken run keeps
                                                # what was done; results.jsonl has every test at once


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
    live = session.config.stash.get(_LIVE, None)
    if live is not None and report is not None and not session.config.option.collectonly:
        live.run_end(report.as_dict()["run"]["summary"])
    if report is not None and report.tests:
        report.write()
        if "html" in report_files(session.config.stash[_SETTINGS]):
            write_html(report.folder)
    close_shared_bench()
    _loggers.clear()


def pytest_terminal_summary(terminalreporter, config):
    report = config.stash.get(_REPORT, None)
    if report is None or not report.tests:
        return
    data = report.as_dict()
    run = data["run"]
    counts = ", ".join(f"{v} {k}" for k, v in run["summary"].items() if v)
    statuses = {}
    for c in data["coverage"].values():
        statuses[c["status"]] = statuses.get(c["status"], 0) + 1
    terminalreporter.write_line(f"asl_testing: {counts}; requirements: "
                                + (", ".join(f"{v} {k}" for k, v in sorted(statuses.items())) or "none"))
    for s in run["skipped"]:
        terminalreporter.write_line(f"  SKIPPED {s['tc_id']}: {s['reason']}")
    terminalreporter.write_line(f"asl_testing report: {report.path}")
    html = report.folder / "report.html"
    if html.exists():
        terminalreporter.write_line(f"asl_testing html:   {html}")
