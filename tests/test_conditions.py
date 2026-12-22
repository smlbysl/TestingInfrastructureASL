"""Preconditions, events, marks, the pytest order, BenchTestCase, manual power."""

__author__ = "İsmail Baysal"

import unittest
from pathlib import Path

from asl_testing import (BenchTestCase, ConditionFailed, Direction, ManualPower, after_event, event_def, precondition,
                         precondition_def)
from asl_testing.bench import manual
from asl_testing.testing.unittest_case import close_benches
from asl_testing.bench.bench import Bench
from asl_testing.testing import conditions, verify
from asl_testing.testing.pytest_plugin import pytest_collection_modifyitems
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut

ROOT = Path(__file__).resolve().parents[1]
STATION = ROOT / "stations" / "sim.toml"
SRC, DEST = 0x0001, 0x0002
CALLS = []


@precondition_def("t.count")
def _count(bench):
    CALLS.append("count")


@precondition_def("t.broken")
def _broken(bench):
    CALLS.append("broken")
    raise RuntimeError("no device")


@event_def("t.answer", requires="t.count", until=lambda b: b._answer.rx_history.since(b._t_start),
           timeout=1.0, extra=0.05)
def _answer(bench):
    bench._answer = comut(DEST, SRC, 0x20)                  # RX: the answer
    bench._t_start = bench.mark()
    bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(4, 0)))     # the node "device" answers


@event_def("t.never", until=lambda b: False, timeout=0.1)
def _never(bench):
    pass


class ConditionTests(unittest.TestCase):
    def setUp(self):
        ProjectBase.clear_registry()
        CALLS.clear()
        verify.take_soft_failures()
        self.bench = Bench(STATION, MyChannels, [ProjectBase])
        self.bench.open()
        self.addCleanup(self.bench.close)

    def test_precondition_before_every_test(self):
        @precondition("t.count")
        class T(unittest.TestCase):
            def test_a(self): pass
        with self.bench.suite(T):
            for _ in range(2):
                with self.bench.test(T("test_a")):
                    pass
        self.assertEqual(CALLS, ["count", "count"])

    def test_failed_precondition_is_a_gate_until_the_suite_ends(self):
        @precondition("t.broken")
        class T(unittest.TestCase):
            def test_a(self): pass
        with self.bench.suite(T):
            for _ in range(2):
                with self.assertRaisesRegex(ConditionFailed, "no device"):
                    self.bench.begin_test(T("test_a"))
        self.assertEqual(CALLS, ["broken"])                         # tried once
        with self.bench.suite(T):
            with self.assertRaises(ConditionFailed):
                self.bench.begin_test(T("test_a"))
        self.assertEqual(CALLS, ["broken", "broken"])               # a new suite tries again

    def test_undefined_names(self):
        with self.assertRaisesRegex(ConditionFailed, "'nothing' is not defined"):
            self.bench.run_precondition("nothing")
        with self.assertRaisesRegex(LookupError, "@after_event"):
            self.bench.event_record("t.answer")

    def test_event_once_for_the_class_with_rx_and_tx_in_order(self):
        @after_event("t.answer")
        class T(unittest.TestCase):
            pass
        with self.bench.suite(T):
            rec = self.bench.event_record("t.answer")
            cmd = rec.sent(comut(SRC, DEST, 0x21)).last()
            ans = rec.history(comut(DEST, SRC, 0x20)).last()
            self.assertEqual(ans.snapshot().comut[0], 5)
            self.assertGreater(ans.seq, cmd.seq)
            self.assertGreater(rec.duration, 0)
            self.assertEqual(CALLS, ["count"])
            for _ in range(2):                                      # tests do not repeat the event
                with self.bench.test():
                    self.assertIs(self.bench.event_record("t.answer"), rec)
            self.bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX))
            self.assertEqual(len(rec.sent(comut(SRC, DEST, 0x21)).all()), 1)    # frozen
        with self.assertRaises(LookupError):
            self.bench.event_record("t.answer")

    def test_event_not_reached_is_an_error_and_leaves_no_scope(self):
        @after_event("t.never")
        class T(unittest.TestCase):
            pass
        with self.assertRaisesRegex(ConditionFailed, "not reached within 0.1 s"):
            self.bench.begin_suite(T)
        self.assertEqual(self.bench._scopes, [])

    def test_mark_orders_sent_and_received(self):
        before = self.bench.mark()
        self.bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX))
        status = comut(DEST, SRC, 0x20)
        self.assertEqual(self.bench.comm.wait_for(status, lambda s: True, timeout=1.0, after=before) is not None, True)
        self.assertGreater(self.bench.mark(), before)


class OrderTests(unittest.TestCase):
    def test_same_needs_run_together(self):
        @precondition("a")
        class A:
            def t(self): pass

        @after_event("e")
        class E:
            def t(self): pass

        class Item:
            def __init__(self, cls, name):
                self.cls, self.function, self.name = cls, getattr(cls, "t") if cls else (lambda: 0), name
        items = [Item(A, "a1"), Item(None, "x1"), Item(E, "e1"), Item(A, "a2"), Item(None, "x2"), Item(E, "e2")]
        pytest_collection_modifyitems(None, None, items)
        self.assertEqual([i.name for i in items], ["a1", "a2", "x1", "e1", "e2", "x2"])

    def test_after_event_only_on_a_class(self):
        with self.assertRaises(TypeError):
            after_event("e")(lambda: 0)


class ManualPowerTests(unittest.TestCase):
    def tearDown(self):
        manual.use(None)

    def test_yes_and_no(self):
        power = ManualPower()
        manual.use(lambda q: True)
        power.on()
        self.assertTrue(power.is_on)
        manual.use(lambda q: False)
        with self.assertRaisesRegex(AssertionError, "OFF.* -> no"):
            power.off()
        with self.assertRaises(NotImplementedError):
            power.measure()


class _Probe(BenchTestCase):
    station, channels, projects = STATION, MyChannels, [ProjectBase]

    def test_bench_is_open_and_in_a_test(self):
        self.assertEqual([s.kind for s in self.bench._scopes], ["suite", "test"])


class BenchTestCaseTests(unittest.TestCase):
    def test_opening_the_bench_keeps_the_registered_objects(self):
        """Like lib/icd/instances.py: objects made at import, before the first class opens the bench."""
        close_benches()
        early = comut(DEST, SRC, 0x41)
        self.addCleanup(type(early)._registry.remove, early)

        class _Instances(BenchTestCase):
            station, channels, projects = STATION, MyChannels, [ProjectBase]

            def test_an_object_made_before_the_bench_is_still_registered(self):
                self.assertTrue(early._registered)

        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(_Instances).run(result)
        self.assertEqual((result.testsRun, result.errors, result.failures), (1, [], []))

    def test_runs_with_the_shared_bench(self):
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(_Probe).run(result)
        self.assertEqual((result.testsRun, result.errors, result.failures), (1, [], []))
        self.assertEqual(_Probe.bench._scopes, [])



def tearDownModule():
    close_benches()                     # the shared bench of BenchTestCase ends with this module


if __name__ == "__main__":
    unittest.main()
