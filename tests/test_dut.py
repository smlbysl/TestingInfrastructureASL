"""DUT life cycle (asl_testing/bench/dut.py) on the sim bench: the simulated device of the example project.

The tests use phases: the plugin runs them after the tests without a phase, powerup first. The DUT keeps its
state from one test to the next.
"""

__author__ = "İsmail Baysal"

import pytest

from asl_testing import trace
from asl_testing.bench.dut import DutNotReady, State
from asl_testing.testing.rules import Counter, when
from tests.base import CommTestCase

_boot = {}


@pytest.mark.phase("powerup")
def test_power_up_reaches_operational(dut, bench):
    assert dut.state is State.OFF                       # the phase starts powered off
    dut.power_on()
    dut.wait_state(State.OPERATIONAL)
    assert [t.new for t in dut.history if t.time >= dut.boot.power_on] == \
        [State.BOOTING, State.PBIT, State.OPERATIONAL]
    assert set(dut.boot.as_dict()) == {"first_heartbeat_s", "pbit_done_s", "operational_s"}
    assert dut.bit["pbit"].passed
    _boot["power_on"] = dut.boot.power_on
    bench.flush()                                       # state events reach the trace
    states = [r for r in trace.current().snapshot() if r["kind"] == "state"]
    assert states[-1]["new"] == "OPERATIONAL" and "operational_s" in states[-1]["boot"]


@pytest.mark.phase("operational")
def test_state_lasts_over_tests(dut):
    assert dut.state is State.OPERATIONAL and dut.alive
    assert dut.boot.power_on == _boot["power_on"]       # not powered again


@pytest.mark.phase("operational")
def test_ibit(dut, rules):
    rules.add(when(lambda: dut.state is State.OPERATIONAL).then(Counter(dut.msgs["status"], "messageCounter",
                                                                       wrap=256)))
    result = dut.run_ibit()
    assert result.done and result.passed
    dut.wait_state(State.OPERATIONAL)
    assert State.IBIT_RUNNING in [t.new for t in dut.history[-3:]]


@pytest.mark.phase("malfunction")
def test_heartbeat_loss(dut, bench):
    bench.device.silent = True
    dut.wait_state(State.LOST, timeout=1.0)
    assert not dut.alive


@pytest.mark.phase("malfunction")
def test_pbit_failure_and_ensure_recovers(dut, bench):
    bench.device.fail_pbit = True
    try:
        dut.power_cycle()
        dut.wait_state(State.FAULT)
        assert not dut.bit["pbit"].passed
        with pytest.raises(DutNotReady, match="FAULT"):
            dut.ensure(State.OPERATIONAL, timeout=0.3)
    finally:
        bench.device.fail_pbit = False
    dut.ensure(State.OPERATIONAL)                       # from FAULT: power cycle
    assert dut.state is State.OPERATIONAL


@pytest.mark.phase("malfunction")
def test_no_response(dut, bench, monkeypatch):
    monkeypatch.setattr(bench.device, "boot_delay", 10.0)
    monkeypatch.setattr(dut, "boot_timeout", 0.1)
    dut.power_cycle()
    dut.wait_state(State.NO_RESPONSE, timeout=1.0)
    assert dut.history[-1].reason.startswith("no heartbeat within")


class OperationalUnittest(CommTestCase):
    """unittest style: the class attribute phase does what the marker does."""
    phase = "operational"

    def test_dut_is_operational(self):
        self.addCleanup(self.dut.power_off)             # plain unittest runs in file order: leave it off
        self.assertIs(self.dut.state, State.OPERATIONAL)
