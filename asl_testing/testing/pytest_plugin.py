"""pytest: a test with soft check failures (soft_verify_*, a bad packet on the bench) ends FAILED.

    pytest.ini / pyproject:  addopts = -p asl_testing.testing.pytest_plugin

After the test body, the soft failures kept by asl_testing.testing.verify (soft_verify_*, rule violations of severity
"fail") are raised as one AssertionError in the call phase, so the test is FAILED (not a teardown ERROR) and every
report shows it so. A body that failed already keeps its own error; its soft failures are dropped (they are in the
log). Rule violations of severity "error" are raised by bench.end_test() in the teardown: the test is an ERROR.
Soft failures made in the setup (a rule violation right after bench.begin_test()) count for the test.

Result: the outcome of the body (setup / call) is kept on the item for bench.end_test(), which writes it on the
TEST_END line of traffic.csv.

Run record (asl_testing/report): the error of a test, and the tests the bench never began (skipped, failed in a
fixture), are told to the recorder of the open bench; the steps of pytest-reporter-html are followed. With

    [tool.asl]
    report = true

report.html is written into the run folder at the end of the session.

Order: tests that need the same @after_event or @precondition (asl_testing.testing.conditions) run one after another,
in the order their first test was collected (the device is not switched back and forth). Others keep their order.
"""

__author__ = "İsmail Baysal"

import unittest

import pytest

from asl_testing.report import record
from asl_testing.testing import log, verify
from asl_testing.testing.conditions import group_of


def pytest_collection_modifyitems(session, config, items):
    first: dict[str, int] = {}
    for i, item in enumerate(items):
        first.setdefault(group_of(item) or f"#{i}", i)
    order = {id(item): (first[group_of(item) or f"#{i}"], i) for i, item in enumerate(items)}
    items.sort(key=lambda item: order[id(item)])


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    try:
        result = yield
    except BaseException:
        verify.discard_soft()
        raise
    verify.raise_soft()
    return result


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.when == "call" or (report.when == "setup" and not report.passed):
        item.asl_result = report.outcome.upper()          # PASSED, FAILED, SKIPPED
    if not report.passed:
        result = "SKIPPED" if report.skipped else "FAILED" if report.when == "call" else "ERROR"
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else str(call.excinfo.value)
        cls = getattr(item, "cls", None)
        unit = cls is not None and issubclass(cls, unittest.TestCase)       # the name the bench gives it
        record.outcome(f"{cls.__module__}.{cls.__qualname__}.{item.name}" if unit else item.nodeid, item, result,
                       reason, "" if report.skipped else report.longreprtext)
    return report


# ---------------------------------------------------------------- the run record

_runs: list = []                                          # run folders recorded in this session


def pytest_configure(config):
    _follow_steps()
    record.on_close(_runs.append)


def pytest_unconfigure(config):
    record.on_close(None)


def pytest_sessionfinish(session):
    from asl_testing.ui.project import tool_settings

    runs, _runs[:] = list(_runs), []
    if not runs or not tool_settings(session.config.rootpath).get("report"):
        return
    from asl_testing.report import html

    for run_dir in filter(lambda p: p.is_dir(), runs):    # a temporary folder may be gone
        try:
            html.write(run_dir, session.config.rootpath)
        except Exception as e:                            # the results stay; asl-report makes the page again
            session.config.issue_config_time_warning(UserWarning(f"report.html of {run_dir}: {e!r}"), 2)


def _follow_steps() -> None:
    """Tells the open and close of every step of pytest-reporter-html (also inside the project's soft_step) to log."""
    try:
        from pytest_reporter_html.reporter import TestReporter
        begin, end = TestReporter.begin_step, TestReporter.end_step
    except (ImportError, AttributeError):                 # not installed, or another version: log.step_begin() by hand
        return
    if getattr(begin, "asl", False):
        return

    def begin_step(self, name, *args, **kw):
        log.step_begin(name)
        return begin(self, name, *args, **kw)

    def end_step(self, failure_message=None, *args, **kw):
        log.step_end(failure_message or "")
        return end(self, failure_message, *args, **kw)

    begin_step.asl = True
    TestReporter.begin_step, TestReporter.end_step = begin_step, end_step
