"""Bench: opens the station once, gives every test a clean state with reset(), collects link problems."""

__author__ = "İsmail Baysal"

import threading
import time
import unittest

from asl_testing import Bench, Direction, FakeHttpComAdapter, LinkError, MessageReceived, Timing
from benches.sim import SimBench
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut, motor_cmd
from tests.settings import DEST, SRC


class TwoAdapterBench(Bench):
    projects = SimBench.projects

    def create_adapters(self):
        return {"httpcom": FakeHttpComAdapter(channels=MyChannels), "serial": FakeHttpComAdapter(channels=MyChannels)}


class BenchTests(unittest.TestCase):
    """Each test opens its own SimBench (not the shared one of the other tests)."""

    def setUp(self):
        self.bench = SimBench().open()
        self.addCleanup(self.bench.close)
        self.bench.reset()

    def wait_until(self, condition, timeout=1.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return True
            time.sleep(0.002)
        return False

    def test_find_by_name(self):
        self.assertIs(Bench.find("sim"), SimBench)
        with self.assertRaises(KeyError) as ctx:
            Bench.find("lab9")
        self.assertIn("sim", str(ctx.exception))

    def test_open_creates_the_adapter_and_comm_once(self):
        comm = self.bench.comm
        self.assertIsInstance(self.bench.adapter, FakeHttpComAdapter)
        self.assertEqual(len(self.bench.adapters_by_name), 1)         # "httpcom", or "sim" with --station=sim
        self.assertIs(self.bench.open().comm, comm)              # opened already: nothing

    def test_a_channel_goes_through_one_adapter(self):
        with self.assertRaises(ValueError):
            TwoAdapterBench().open()                             # every channel in both adapters

    def test_close_and_with(self):
        others = set(threading.enumerate())
        readers = lambda: [t for t in threading.enumerate() if t.name.startswith("HttpComRead-") and t not in others]
        with SimBench() as bench:
            self.assertEqual(len(readers()), len(list(MyChannels.all())))   # the adapter reads every channel
        self.assertIsNone(bench.comm)
        self.assertEqual(readers(), [])
        bench.close()                                            # closed already: nothing

    def test_reset_stops_periodic_sends_and_clears_the_registry(self):
        msg = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.01))
        self.bench.comm.start(msg)
        self.assertTrue(self.bench.comm.tx.is_running(msg))
        self.bench.reset()
        self.assertFalse(self.bench.comm.tx.is_running(msg))
        self.assertFalse(msg._registered)

    def test_reset_removes_the_subscribers_of_the_test_and_empties_the_fake(self):
        got = []
        self.bench.comm.subscribe(MessageReceived, got.append)
        self.bench.adapter.inject(MyChannels.CONTROL, b"\x99" * 12)
        self.assertTrue(self.wait_until(lambda: self.bench.comm.dispatcher.unknown))
        self.bench.reset()
        self.assertEqual(len(self.bench.comm.dispatcher.unknown), 0)
        self.assertEqual(self.bench.adapter.posted, [])
        rx = comut(DEST, SRC, 0x20)
        self.bench.adapter.inject(rx.channel, comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(1, 2)).pack())
        self.assertTrue(self.wait_until(rx.has_new))
        time.sleep(0.02)
        self.assertEqual(got, [])                                # the old subscriber is gone

    def test_link_problems_are_violations_of_linkok_until_reset(self):
        self.bench.comm.bus.publish(LinkError(MyChannels.CONTROL, "send", OSError("down"), time.time()))
        self.assertEqual([v.severity for v in self.bench.rules.violations("linkok")], ["error"])
        self.bench.reset()
        self.assertEqual(self.bench.rules.violations(), [])
        self.bench.comm.bus.publish(LinkError(MyChannels.CONTROL, "send", OSError("down"), time.time()))
        self.assertEqual(len(self.bench.rules.violations("linkok")), 1)    # the engine is a subscriber of the bench

    def test_subscribers_from_before_the_test_stay(self):
        got = []
        self.bench.end_test()                                    # between tests: e.g. a session fixture
        before = self.bench.comm.subscribe(MessageReceived, got.append)
        self.bench.reset()                                       # test 1
        during = self.bench.comm.subscribe(MessageReceived, got.append)
        self.bench.end_test()
        subs = self.bench.comm.bus.subscribers()
        self.assertIn(before, subs)
        self.assertNotIn(during, subs)
        self.bench.reset()                                       # test 2: still there
        self.assertIn(before, self.bench.comm.bus.subscribers())

    def test_reset_without_end_test_removes_the_previous_test_subscribers(self):
        during = self.bench.comm.subscribe(MessageReceived, lambda ev: None)
        self.bench.reset()
        self.assertNotIn(during, self.bench.comm.bus.subscribers())

    def test_service_is_kept_and_closed_with_the_bench(self):
        class Svc:
            closed = False
            def __init__(self, comm):
                self._sub = comm.subscribe(MessageReceived, lambda ev: None)
            @property
            def subscriptions(self):
                return (self._sub,)
            def close(self):
                self.closed = True
        svc = self.bench.service(Svc(self.bench.comm))           # started inside a test
        self.bench.end_test()
        self.bench.reset()
        self.assertIn(svc._sub, self.bench.comm.bus.subscribers())
        self.bench.close()
        self.assertTrue(svc.closed)


if __name__ == "__main__":
    unittest.main()
