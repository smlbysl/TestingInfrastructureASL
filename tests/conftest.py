"""pytest side of the tests: the fixtures come from the asl_testing plugin (pytest.ini: -p asl_testing.pytest_plugin).

    def test_answer(comm):                     # opened Comm of the bench, clean state, stopped after the test
        ...

    @spec(id="SRS-123", title="...")           # requirement info, in report.json
    def test_mode(comm): ...

    @pytest.mark.hardware                      # skipped unless ASL_HARDWARE=1
    def test_on_target(comm):
        ...

The bench (pytest --bench, default in pytest.ini) is opened once for the session; every test that uses comm
starts from bench.reset(). unittest-style classes (CommTestCase, HardwareTestCase) run under pytest as they
are and share the same bench. Fixtures here are only the ones of this project.
"""

__author__ = "İsmail Baysal"

import pytest

from tests.base import TIMEOUT


@pytest.fixture
def timeout() -> float:
    """Default wait time (ASL_TIMEOUT)."""
    return TIMEOUT
