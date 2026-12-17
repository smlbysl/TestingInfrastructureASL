"""pytest: a test with soft check failures (soft_verify_*, a bad packet on the bench) ends FAILED.

    pytest.ini / pyproject:  addopts = -p asl_testing.testing.pytest_plugin

After the test body, the soft failures kept by asl_testing.testing.verify (soft_verify_*, rule violations of severity
"fail") are raised as one AssertionError in the call phase, so the test is FAILED (not a teardown ERROR) and every
report shows it so. A body that failed already keeps its own error; its soft failures are dropped (they are in the
log). Rule violations of severity "error" are raised by bench.end_test() in the teardown: the test is an ERROR.
Soft failures made in the setup (a rule violation right after bench.begin_test()) count for the test.
"""

__author__ = "İsmail Baysal"

import pytest

from asl_testing.testing import verify


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    try:
        result = yield
    except BaseException:
        verify.discard_soft()
        raise
    verify.raise_soft()
    return result
