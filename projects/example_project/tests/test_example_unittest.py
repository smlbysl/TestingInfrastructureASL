"""The same example tests with unittest: BenchTestCase opens one Bench per station for the run and calls
begin_suite / begin_test / end_test / end_suite (setUpClass / setUp / tearDown / tearDownClass).

    python -m unittest projects.example_project.tests.test_example_unittest
"""

__author__ = "İsmail Baysal"

import unittest

import projects.example_project.conditions  # noqa: F401  (@precondition_def / @event_def of the project)
from asl_testing import BenchTestCase, Direction, after_event, precondition, spec
from asl_testing.testing.unittest_case import close_benches
from asl_testing.testing.verify import soft_verify_equal, verify_equal, verify_less
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut
from projects.example_project.rules import project_rules
from projects.example_project.tests.conftest import PROJECTS, STATION

SRC, DEST = 0x0001, 0x0002


class ProjectTestCase(BenchTestCase):
    """The base of the project's unittest classes: the desk and the project."""
    station, channels, projects = STATION, MyChannels, PROJECTS
    rules = project_rules                               # the rules of every test (rules.py)
    log_dir = STATION.parents[1] / "logs" / "runs"      # one folder per run: traffic.csv + errors.log


class ExampleTests(ProjectTestCase):
    def device_sends(self, msg) -> None:
        """Simulation only: msg arrives as if the device had sent it."""
        ch = msg.channel
        self.bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(msg.pack()))

    def test_device_ready_and_ibit(self):
        self.bench.dut.ensure()                                 # [dut]: OPERATIONAL, else DutNotReady (ERROR)
        self.bench.dut.request("IBIT", timeout=1.0)

    def test_send_and_wait_for_the_answer(self):
        status = comut(DEST, SRC, 0x20)
        status.has_new()
        self.assertTrue(self.bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX)))   # node "device" answers
        self.assertEqual(self.bench.comm.wait_new(status, timeout=1.0), 1)

    def test_wait_for_a_value(self):
        status = comut(DEST, SRC, 0x20)
        mark = status.rx_history.mark()
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(1, 0)))
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(7, 0)))
        self.assertIsNotNone(self.bench.comm.wait_for(status, lambda s: s.comut[0] == 7, timeout=1.0, after=mark))

    def test_named_checks(self):
        status = comut(DEST, SRC, 0x20)
        status.has_new()
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(7, 0)))
        verify_equal(self.bench.comm.wait_new(status, timeout=1.0), 1, "Answer count")
        soft_verify_equal(status.comut[0], 7, "Comut value")       # a soft failure: FAIL in tearDown (end_test)

    def test_filter_on_the_channel(self):
        status = comut(DEST, SRC, 0x20)
        self.bench.comm.adapter.add_filter(status)
        kind, groups = self.bench.comm.adapter.get_filter(MyChannels.CONTROL)
        self.assertEqual((kind, len(groups)), ("INCLUSIVE", 1))      # end_test puts the filter back


@spec(type="normal", priority="high")                 # for every test of the class
@precondition("operational")
class DeviceTests(ProjectTestCase):
    @spec(id="TC-EX-02", requirements="SRS-102", description="IBIT on command")
    def test_ibit(self):
        self.bench.dut.request("IBIT", timeout=1.0)


@after_event("powerup")
class PowerUpTests(ProjectTestCase):
    def test_boot_time(self):
        verify_less(self.bench.event_record("powerup").duration, 2.0, "Power on -> OPERATIONAL")


def tearDownModule():
    close_benches()                     # the shared bench of BenchTestCase ends with this module


if __name__ == "__main__":
    unittest.main()
