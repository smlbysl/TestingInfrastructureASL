"""The same example tests with unittest: one Bench per class (setUpClass / tearDownClass), begin_test / end_test
per test (setUp / tearDown).

    python -m unittest projects.example_project.tests.test_example_unittest
"""

__author__ = "İsmail Baysal"

import unittest

from asl_testing import Bench, Direction
from asl_testing.testing.verify import soft_verify_equal, verify_equal
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut
from projects.example_project.tests.conftest import PROJECTS, STATION

SRC, DEST = 0x0001, 0x0002


class ExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for project in PROJECTS:
            project.clear_registry()
        cls.bench = Bench(STATION, MyChannels, PROJECTS)       # rules=[...]: every test
        cls.bench.open()

    @classmethod
    def tearDownClass(cls):
        cls.bench.close()

    def setUp(self):
        self.bench.begin_test(self)    # self: the @rules of the test and its class

    def tearDown(self):
        self.bench.end_test()          # soft failures / rule "fail" -> FAIL, rule "error" -> ERROR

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


if __name__ == "__main__":
    unittest.main()
