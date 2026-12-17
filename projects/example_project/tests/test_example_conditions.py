"""Preconditions and events (projects/example_project/conditions.py) with pytest.

@precondition: before EVERY test the device is prepared again (live tests talk to the device).
@after_event: the event happens ONCE for the class; its tests read the frozen record (bench.event_record).
"""

__author__ = "İsmail Baysal"

from asl_testing import after_event, precondition
from asl_testing.testing.verify import verify_equal, verify_less, verify_true
from projects.example_project.dut import STATUS
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002
IBIT_CMD = comut(SRC, DEST, 0x51)


@precondition("operational")
class TestLive:
    def test_ibit_and_back(self, bench):
        bench.dut.request("IBIT", timeout=1.0)

    def test_still_operational(self, bench):
        """The test before left the device in IBIT; the precondition brought it back."""
        verify_equal(bench.dut.state, "OPERATIONAL", "State at start")

    def test_only_this_tests_packets(self, bench):
        """The history is kept; the mark of the test separates this test's packets."""
        verify_true(len(STATUS.rx_history.all()) >= len(STATUS.rx_history.since(bench.test_mark)), "Mark")


@after_event("powerup")
class TestPowerUp:
    def test_boot_time(self, bench):
        rec = bench.event_record("powerup")
        verify_less(rec.duration, 2.0, "Power on -> OPERATIONAL")

    def test_states_in_order(self, bench):
        rec = bench.event_record("powerup")
        verify_equal([a for _, _, a in rec.states], ["BOOTING", "PBIT", "OPERATIONAL"], "States")   # OFF: before the mark

    def test_first_status_after_power_on(self, bench):
        first = bench.event_record("powerup").history(STATUS).first()
        verify_equal(first.snapshot().comut[0], 0, "First mode (BOOTING)")


@after_event("ibit")
class TestIbit:
    def test_status_came_after_the_command(self, bench):
        rec = bench.event_record("ibit")
        cmd = rec.sent(IBIT_CMD).last()
        ibit = next(r for r in rec.history(STATUS).all() if r.snapshot().comut[0] == 3)
        verify_true(ibit.seq > cmd.seq, "IBIT status after the command")
        verify_less(ibit.host_time - cmd.host_time, 0.2, "Answer time")
