"""pytest: a test with soft check failures (soft_verify_*, a bad packet on the bench) ends FAILED.

    pytest.ini / pyproject:  addopts = -p asl_testing.testing.pytest_plugin

After the test body, the soft failures kept by asl_testing.testing.verify (soft_verify_*, rule violations of severity
"fail") are raised as one AssertionError in the call phase, so the test is FAILED (not a teardown ERROR) and every
report shows it so. A body that failed already keeps its own error; its soft failures are dropped (they are in the
log). Rule violations of severity "error" are raised by bench.end_test() in the teardown: the test is an ERROR.
Soft failures made in the setup (a rule violation right after bench.begin_test()) count for the test.

Result: the outcome of the body (setup / call) is kept on the item for bench.end_test(), which writes it on the
TEST_END line of traffic.csv.

Order: tests that need the same @after_event or @precondition (asl_testing.testing.conditions) run one after another,
in the order their first test was collected (the device is not switched back and forth). Others keep their order.
"""

__author__ = "İsmail Baysal"

import pytest

from asl_testing.testing import verify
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
    return report
