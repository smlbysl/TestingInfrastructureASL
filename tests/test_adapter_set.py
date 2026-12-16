"""AdapterSet: two adapters at the same time behind one Comm; each channel goes to the adapter of its line."""

__author__ = "İsmail Baysal"

import threading
import time
import unittest

from asl_testing import AdapterError, AdapterSet, Comm, Direction, FakeUtsAdapter, WireReceived
from projects.example_project.channels import MyChannels
from projects.example_project.lines import UTS_LINES
from projects.example_project.messages import comut, ser_cmd, ser_report
from tests.settings import DEST, PROJECTS, SRC
from tests.test_loopback_adapter import LoopbackAdapter

CONTROL, DIAG, SER2 = MyChannels.CONTROL, MyChannels.DIAG, MyChannels.SER2


def two_adapters(**loopback):
    uts = FakeUtsAdapter({CONTROL: UTS_LINES[CONTROL], DIAG: UTS_LINES[DIAG]}, poll_interval=0.002)
    loop = LoopbackAdapter({SER2: {}}, poll_interval=0.002, **loopback)
    return uts, loop


class RoutingTests(unittest.TestCase):
    def comm(self, adapter) -> Comm:
        for project in PROJECTS:
            project.clear_registry()
        comm = Comm(adapter, PROJECTS)
        comm.open()
        self.addCleanup(comm.close)
        return comm

    def test_each_channel_goes_to_its_adapter(self):
        uts, loop = two_adapters(manual=True)              # manual: the sent bytes stay in the loopback
        comm = self.comm(AdapterSet([uts, loop]))
        self.assertTrue(comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX)))
        self.assertTrue(comm.send(ser_cmd(SRC, DEST, 0x50, command=7)))
        self.assertEqual([(path, interface) for path, interface, _ in uts.posted], [("serials", 0)])
        self.assertEqual(len(loop.buffers[SER2]), 1)
        self.assertIs(comm.adapter.adapter_of(SER2), loop)
        self.assertIs(comm.adapter.adapter_of(comut(DEST, SRC, 0x20)), uts)

    def test_both_adapters_read_at_the_same_time(self):
        uts, loop = two_adapters()
        comm = self.comm(AdapterSet([uts, loop]))
        status, report = comut(DEST, SRC, 0x20), ser_report(DEST, SRC, 0x51)
        status.has_new(), report.has_new()
        uts.inject(CONTROL, comut(DEST, SRC, 0x20, direction=Direction.TX).pack())
        loop.send(SER2, ser_report(DEST, SRC, 0x51, direction=Direction.TX, count=2, values=(1, 2, 0, 0, 0, 0, 0, 0)).pack())
        self.assertEqual(comm.wait_new(status, timeout=1.0), 1)
        self.assertEqual(comm.wait_new(report, timeout=1.0), 1)
        self.assertEqual(list(report.values)[:2], [1, 2])
        names = {t.name for t in threading.enumerate()}
        self.assertTrue({f"Read-{CONTROL}", f"Read-{DIAG}", f"Read-{SER2}"} <= names)

    def test_config_and_filters_go_to_the_channel_adapter(self):
        uts, loop = two_adapters()
        comm = self.comm(AdapterSet([uts, loop]))
        comm.adapter.set_config(CONTROL, baudRate=9600)
        self.assertEqual(uts.configs[("serials", 0)], {"baudRate": 9600})
        with self.assertRaises(AdapterError):
            comm.adapter.add_filter(ser_cmd(SRC, DEST, 0x50))       # the loopback has no filters

    def test_uts_times_become_host_times(self):
        uts, loop = two_adapters()
        comm = self.comm(AdapterSet([uts, loop]))
        wires = []
        comm.subscribe(WireReceived, wires.append)
        uts.inject(CONTROL, comut(DEST, SRC, 0x20, direction=Direction.TX).pack(), timestamp=1000.0)  # UTS clock
        deadline = time.monotonic() + 1.0
        while not wires and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertAlmostEqual(wires[0].timestamp, time.time(), delta=0.5)

    def test_manual_is_per_adapter(self):
        uts, loop = two_adapters(manual=True)
        adapters = AdapterSet([uts, loop])
        comm = self.comm(adapters)
        self.assertEqual((adapters.manual_for(CONTROL), adapters.manual_for(SER2)), (False, True))
        self.assertEqual(comm.receive(SER2), [])
        with self.assertRaises(AdapterError):
            comm.receive(CONTROL)                              # read by its thread


class SetRuleTests(unittest.TestCase):
    def test_a_channel_in_two_adapters_is_an_error(self):
        with self.assertRaises(ValueError):
            AdapterSet([FakeUtsAdapter({CONTROL: UTS_LINES[CONTROL]}), LoopbackAdapter({CONTROL: {}})])

    def test_a_channel_in_no_adapter_is_an_error(self):
        uts, loop = two_adapters()
        adapters = AdapterSet([FakeUtsAdapter({CONTROL: UTS_LINES[CONTROL]}), loop])
        with self.assertRaises(AdapterError):
            adapters.send(DIAG, b"\x01")
        self.assertFalse(adapters.reads(DIAG))

    def test_failed_open_closes_the_opened_adapters(self):
        uts, loop = two_adapters(fail_connect=True)
        adapters = AdapterSet([uts, loop])
        with self.assertRaises(OSError):
            Comm(adapters, PROJECTS).open()
        self.assertFalse(uts._open)
        self.assertEqual([t.name for t in threading.enumerate() if t.name.startswith("Read-")], [])

    def test_needs_an_adapter(self):
        with self.assertRaises(ValueError):
            AdapterSet([])


if __name__ == "__main__":
    unittest.main()
