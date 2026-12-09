"""AdapterSet: several adapters behind one (routing, open / close, config and filters, time, bench)."""

__author__ = "İsmail Baysal"

import time
import unittest

from asl_testing import Bench, Direction, FakeHttpComAdapter, Timing
from asl_testing.adapter.base import AdapterError
from asl_testing.adapter.set import AdapterSet
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut, ser_report
from tests.settings import DEST, SRC
from tests.test_udp_adapter import Sink


class FailingOpen(FakeHttpComAdapter):
    def open(self, sink):
        raise AdapterError("not reachable")


class AdapterSetTests(unittest.TestCase):
    def setUp(self):
        self.a = FakeHttpComAdapter(channels=[MyChannels.CONTROL, MyChannels.DIAG])
        self.b = FakeHttpComAdapter(channels=[MyChannels.SER2], manual=True)
        self.set = AdapterSet({"a": self.a, "b": self.b})

    def test_routes_from_the_channels_of_the_adapters(self):
        self.assertEqual(self.set.routes, {MyChannels.CONTROL: "a", MyChannels.DIAG: "a", MyChannels.SER2: "b"})
        self.assertIs(self.set.adapter_of(MyChannels.SER2), self.b)
        self.assertIs(self.set.adapter_of(comut(DEST, SRC, 0x20)), self.a)            # a message: its channel
        self.set.send(MyChannels.SER2, b"x")
        self.assertEqual((len(self.a.posted), len(self.b.posted)), (0, 1))

    def test_a_channel_in_two_adapters(self):
        with self.assertRaises(ValueError):
            AdapterSet({"a": self.a, "c": FakeHttpComAdapter(channels=[MyChannels.DIAG])})

    def test_a_channel_in_no_adapter(self):
        only = AdapterSet({"a": self.a})
        with self.assertRaises(AdapterError):
            only.send(MyChannels.SER2, b"x")
        self.assertFalse(only.reads(MyChannels.SER2))

    def test_manual_per_channel(self):
        self.assertTrue(self.set.manual)
        self.assertTrue(self.set.manual_for(MyChannels.SER2))
        self.assertFalse(self.set.manual_for(MyChannels.CONTROL))
        with self.assertRaises(AdapterError):
            self.set.receive(MyChannels.CONTROL)                                     # read periodically

    def test_open_failure_closes_the_opened(self):
        broken = AdapterSet({"a": self.a, "x": FailingOpen(channels=[MyChannels.SER2])})
        with self.assertRaises(AdapterError):
            broken.open(Sink())
        self.assertFalse(self.a._open)

    def test_config_and_filters_go_to_the_adapter_of_the_channel(self):
        status = comut(DEST, SRC, 0x20)
        self.set.add_filter(status)
        self.assertEqual(self.set.get_filter(status)[0], "INCLUSIVE")
        self.assertEqual(self.b.filters, {})
        self.set.set_config(MyChannels.SER2, baudRate=9600)
        self.assertEqual(self.b.get_config(MyChannels.SER2), {"baudRate": 9600})
        self.assertEqual(self.a.written, {})

    def test_own_clock_is_turned_into_host_time(self):
        self.set.open(sink := Sink())
        self.addCleanup(self.set.close)
        self.a.inject(MyChannels.CONTROL, b"\x01", timestamp=1000.0)               # adapter clock: 1000 s
        packets = sink.wait(1)
        self.assertTrue(packets)
        self.b.inject(MyChannels.SER2, b"\x02", timestamp=1000.5)
        polled = self.set.receive(MyChannels.SER2)                                  # manual adapter
        self.assertAlmostEqual(polled.received[0].timestamp, time.time(), delta=1.0)


class SetBench(Bench):
    """HttpCom (fake) for CONTROL and DIAG, a second (manual) adapter for SER2."""

    projects = [ProjectBase]

    def create_adapters(self):
        return {"httpcom": FakeHttpComAdapter(channels=[MyChannels.CONTROL, MyChannels.DIAG]),
                "second": FakeHttpComAdapter(channels=[MyChannels.SER2])}

    def default_rules(self):
        return []


class BenchWithTwoAdaptersTests(unittest.TestCase):
    def test_bench_builds_the_set(self):
        bench = SetBench().open()
        self.addCleanup(bench.close)
        bench.reset()
        self.assertIsInstance(bench.adapter, AdapterSet)
        second = bench.adapters_by_name["second"]
        self.assertIs(bench.adapter.adapter_of(MyChannels.SER2), second)
        report = ser_report(DEST, SRC, 0x60, rx=Timing(1.0))
        report.has_new()
        second.inject(MyChannels.SER2, ser_report(DEST, SRC, 0x60, direction=Direction.TX).pack())
        self.assertEqual(bench.comm.wait_new(report, timeout=1.0), 1)
        status = comut(DEST, SRC, 0x20, rx=Timing(1.0))
        status.has_new()
        bench.adapters_by_name["httpcom"].inject(MyChannels.CONTROL, comut(DEST, SRC, 0x20,
                                                                         direction=Direction.TX).pack())
        self.assertEqual(bench.comm.wait_new(status, timeout=1.0), 1)
