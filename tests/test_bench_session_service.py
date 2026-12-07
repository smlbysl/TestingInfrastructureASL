"""Design 9.1: a service set up before the tests (module / session fixture) keeps working through every test;
a subscription made inside a test is gone in the next one."""

__author__ = "İsmail Baysal"

import pytest

from asl_testing import CommLogger, Direction, MessageReceived
from projects.example_project.messages import comut
from tests.settings import DEST, SRC

_seen = []                  # events of the subscription made inside the first test
_state = {}


@pytest.fixture(scope="module")
def run_logger(bench, tmp_path_factory):
    path = tmp_path_factory.mktemp("traffic") / "run.csv"
    logger = CommLogger(bench.comm, str(path))
    yield path
    bench.end_test()
    bench.comm.bus.unsubscribe(logger.subscriptions[0])
    logger.close()


def _device_sends(bench):
    rx = comut(DEST, SRC, 0x20)
    bench.adapter.inject(rx.channel, comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(1, 2)).pack())
    assert bench.comm.wait_new(rx, timeout=1.0)
    bench.flush()


def _rows(path) -> int:
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if ",RX," in line)


@pytest.mark.parametrize("n", [1, 2, 3])
def test_logger_from_before_the_tests_writes_in_every_test(run_logger, comm, bench, n):
    if n == 1:
        _state["sub"] = comm.subscribe(MessageReceived, _seen.append)
    else:
        assert _state["sub"] not in comm.bus.subscribers()      # the test's own subscription is gone
    before = _rows(run_logger)
    _device_sends(bench)
    assert _rows(run_logger) == before + 1
    assert len(_seen) == 1                                       # only test 1 heard it
