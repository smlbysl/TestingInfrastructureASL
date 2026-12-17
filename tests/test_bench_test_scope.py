"""Bench per test: begin_test / end_test take back what a test added (periodics, subscribers, filters, power)."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing import Bench, Direction, Station, Timing
from asl_testing.events.types import MessageReceived
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut, motor_cmd

SRC, DEST = 0x0001, 0x0002
STATION = {
    "interfaces": {"rs422.p0": {"via": "sim", "protocol": "rs422", "interface": 0},
                   "ethernet.p1": {"via": "sim", "protocol": "ethernet", "interface": 1}},
    "sim": {"poll_interval": 0.005},
    "power": {"type": "sim", "switch": [1], "output": {"1": {"voltage": 28.0, "current": 3.0, "ovp": 32.0}}},
}


class BenchTestScopeTests(unittest.TestCase):
    def setUp(self):
        ProjectBase.clear_registry()
        self.bench = Bench(Station.from_dict(STATION), MyChannels, [ProjectBase])
        self.bench.open()
        self.addCleanup(self.bench.close)
        self.comm = self.bench.comm

    def device_sends(self, msg) -> None:
        ch = msg.channel
        self.bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(msg.pack()))

    def test_periodic_started_in_the_test_stops_the_one_before_stays(self):
        before = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.01))
        inside = motor_cmd(SRC, DEST, 0x31, direction=Direction.TX, tx=Timing(0.01))
        self.comm.start(before)
        with self.bench.test():
            self.comm.start(inside)
            self.assertTrue(self.comm.tx.is_running(inside))
        self.assertFalse(self.comm.tx.is_running(inside))
        self.assertTrue(self.comm.tx.is_running(before))

    def test_subscriber_added_in_the_test_is_removed(self):
        status = comut(DEST, SRC, 0x20)
        kept = self.comm.on_receive(status, lambda e: None)
        with self.bench.test():
            added = self.comm.subscribe(MessageReceived, lambda e: None)
            self.assertIn(added, self.comm.bus.subscribers())
        subs = self.comm.bus.subscribers()
        self.assertNotIn(added, subs)
        self.assertIn(kept, subs)

    def test_begin_keeps_the_history_and_marks_the_start(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX))
        self.assertEqual(self.comm.wait_new(status, timeout=1.0), 1)
        self.bench.begin_test()
        self.assertEqual(len(status.rx_history), 1)                     # kept: nothing is deleted
        self.assertEqual(status.rx_history.since(self.bench.test_mark), [])
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX))
        self.assertEqual(self.comm.wait_new(status, timeout=1.0), 1)
        self.assertEqual(len(status.rx_history.since(self.bench.test_mark)), 1)
        self.bench.end_test()

    def test_filters_changed_in_the_test_are_put_back(self):
        status = comut(DEST, SRC, 0x20)
        adapters = self.comm.adapter
        adapters.set_filter(MyChannels.CONTROL, [[[0, 0xAA]]])
        before = adapters.get_filter(MyChannels.CONTROL)
        with self.bench.test():
            adapters.add_filter(status)
            adapters.add_filter(status)
            adapters.set_filter(MyChannels.DIAG, [[[0, 0x55]]])
            self.assertNotEqual(adapters.get_filter(MyChannels.CONTROL), before)
        self.assertEqual(adapters.get_filter(MyChannels.CONTROL), before)
        self.assertEqual(adapters.get_filter(MyChannels.DIAG), ("NONE", []))

    def test_filters_outside_a_test_are_not_noted(self):
        adapters = self.comm.adapter
        adapters.set_filter(MyChannels.DIAG, [[[0, 0x55]]])
        adapters.restore_filters()
        self.assertEqual(adapters.get_filter(MyChannels.DIAG)[0], "INCLUSIVE")

    def test_power_values_set_in_the_test_are_put_back_on_off_stays(self):
        power = self.bench.power
        psu = power.psu
        with self.bench.test():
            power.on()
            power.set(voltage=12.0, current=1.0, ovp=14.0)
            power.set(voltage=10.0)
            self.assertEqual(psu.settings(1).voltage, 10.0)
        self.assertEqual((psu.settings(1).voltage, psu.settings(1).current), (28.0, 3.0))
        self.assertEqual(psu.state[1].ovp, 32.0)
        self.assertTrue(psu.is_on(1))                                   # on / off is not put back
        power.set(voltage=20.0)                                         # outside a test: stays
        self.bench.end_test()
        self.assertEqual(psu.settings(1).voltage, 20.0)

    def test_end_runs_every_step_and_raises_the_first_error(self):
        inside = motor_cmd(SRC, DEST, 0x31, direction=Direction.TX, tx=Timing(0.01))
        self.bench.begin_test()
        self.comm.start(inside)
        self.bench.power.set(voltage=5.0)
        self.bench.power.psu.set_voltage = None                         # power step fails
        with self.assertRaises(TypeError):
            self.bench.end_test()
        self.assertFalse(self.comm.tx.is_running(inside))               # the earlier steps still ran


if __name__ == "__main__":
    unittest.main()
