"""pytest fixtures: the same clean start as tests/base.py, for function-style tests.

    def test_answer(comm):                     # opened Comm of the bench, clean state, stopped after the test
        ...

    @pytest.mark.hardware                      # skipped unless ASL_HARDWARE=1
    def test_on_target(comm):
        ...

The bench (tests/settings.make_bench) is opened once for the session; every test that uses comm starts from
bench.reset(). unittest-style classes (CommTestCase, HardwareTestCase) also run under pytest as they are and
share the same bench.
"""

__author__ = "İsmail Baysal"

import pytest

from tests.base import HARDWARE, TIMEOUT, check_problems, shared_bench


def pytest_collection_modifyitems(config, items):
    if HARDWARE:
        return
    skip = pytest.mark.skip(reason="hardware tests: set ASL_HARDWARE=1")
    for item in items:
        if "hardware" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def bench():
    """The opened bench of the run (closed at the end of the session)."""
    b = shared_bench()
    yield b
    b.close()


@pytest.fixture
def comm(bench, request):
    """Opened Comm of the bench, clean state; periodic sends stopped and link problems warned after the test."""
    bench.reset()
    yield bench.comm
    bench.comm.stop_all()
    check_problems(bench, request.node.nodeid)


@pytest.fixture
def adapter(bench):
    """Adapter of the bench."""
    return bench.adapter


@pytest.fixture
def timeout() -> float:
    """Default wait time (ASL_TIMEOUT)."""
    return TIMEOUT
