"""Regressions of the code review (docs/MIGRATION.md "Davranış değişiklikleri"): background threads do not die
silently, a broken rule does not pass a test, a bench that fails half way closes what it opened, the state a
test changed goes back to what it was before (also a filter the station set up)."""

__author__ = "İsmail Baysal"

import json
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from asl_testing import Direction, FakeHttpComAdapter, LinkError, Timing
from asl_testing.adapter.base import AdapterError
from asl_testing.adapter.httpcom.adapter import HttpComAdapter
from asl_testing.events.bus import EventBus
from asl_testing.events.types import InvalidReceived
from asl_testing.report.run_report import RunReport as Report
from asl_testing.testing.rules import Custom, Integrity, RuleEngine
from benches.sim import SimBench
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut, motor_cmd
from tests.base import CommTestCase, open_comm
from tests.settings import DEST, SRC


def wait_until(condition, timeout=1.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.002)
    return False


class TxThreadSurvivesTests(CommTestCase):
    def test_a_failing_pack_skips_one_send_and_the_channel_goes_on(self):
        comm = self.own_comm(FakeHttpComAdapter(channels=MyChannels))
        errors = []
        comm.subscribe(LinkError, errors.append)
        motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.01))
        other = comut(SRC, DEST, 0x21, direction=Direction.TX, tx=Timing(0.01))
        calls = {"n": 0}

        @motor.on_send
        def broken(msg):
            calls["n"] += 1
            if calls["n"] == 3:
                raise RuntimeError("hook bug")

        comm.start(motor)
        comm.start(other)
        self.assertTrue(wait_until(lambda: motor.peek_sent() >= 10 and other.peek_sent() >= 10))
        self.assertTrue(wait_until(lambda: any(e.operation == "pack" for e in errors)))
        self.assertTrue(comm.tx.is_running(motor))

    def test_a_dead_thread_is_started_again(self):
        comm = self.own_comm(FakeHttpComAdapter(channels=MyChannels))
        motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.01))
        comm.start(motor)
        line = comm.tx._lines[motor.channel]
        comm.tx.stop(motor)
        line.thread = threading.Thread(target=lambda: None)                    # a thread that has ended
        line.thread.start()
        line.thread.join()
        comm.start(motor)
        self.assertTrue(line.thread.is_alive())


class RegistryRaceTests(unittest.TestCase):
    def test_watchdog_lives_while_the_test_registers_messages(self):
        comm = open_comm(FakeHttpComAdapter(channels=MyChannels))
        self.addCleanup(comm.close)
        comm.rx.interval = 0.0
        comm.rx.stop()
        comm.rx.start()
        died = []
        old = threading.excepthook
        threading.excepthook = lambda args: died.append(args.thread.name)
        self.addCleanup(setattr, threading, "excepthook", old)
        end = time.monotonic() + 0.5
        i = 0
        while time.monotonic() < end:
            comut(DEST, SRC, 0x100 + i % 500, rx=Timing(1.0))
            i += 1
        self.assertEqual(died, [])
        self.assertTrue(comm.rx._thread.is_alive())

    def test_channels_is_a_snapshot(self):
        msg = comut(DEST, SRC, 0x20)
        channels = msg._registry.channels
        self.assertIsInstance(channels, frozenset)
        self.assertIn(MyChannels.CONTROL, channels)


class BrokenRuleTests(unittest.TestCase):
    def test_a_rule_that_raises_is_an_error_and_the_others_still_see_the_event(self):
        engine = RuleEngine(None, [Custom("broken", lambda e: 1 / 0, events=(InvalidReceived,)), Integrity()])
        engine.begin()
        engine.on_event(InvalidReceived(comut(DEST, SRC, 0x20), b"\x00", time.time(), b"", None))
        result = engine.finish()
        self.assertTrue(any("integrity" in f for f in result.failures))
        self.assertTrue(any("rule broken: rule crashed" in e for e in result.errors))

    def test_allow_does_not_hide_a_crashed_rule(self):
        engine = RuleEngine(None, [Custom("broken", lambda e: 1 / 0, events=(InvalidReceived,))])
        engine.begin()
        engine.allow("broken")
        engine.on_event(InvalidReceived(comut(DEST, SRC, 0x20), b"\x00", time.time(), b"", None))
        self.assertTrue(engine.finish().errors)

    def test_events_not_handled_in_time_make_the_verdict_an_error(self):
        bus = EventBus()
        self.addCleanup(bus.close)
        release = threading.Event()
        bus.subscribe(object, lambda e: release.wait(2))
        engine = RuleEngine(bus, [])
        engine.flush_timeout = 0.05
        engine.begin()
        bus.publish(object())
        result = engine.finish()
        release.set()
        self.assertTrue(any("not handled" in e for e in result.errors))


class PsuDown(SimBench):
    name = ""

    def create_power(self):
        raise ConnectionError("PSU not reachable")


class BenchOpenCloseTests(unittest.TestCase):
    def test_open_that_fails_closes_what_it_opened(self):
        before = set(threading.enumerate())
        bench = PsuDown()
        with self.assertRaises(ConnectionError):
            bench.open()
        self.assertIsNone(bench.comm)
        self.assertTrue(wait_until(lambda: not [t for t in set(threading.enumerate()) - before if t.is_alive()]))
        with self.assertRaises(ConnectionError):                    # tried again, not a half bench
            bench.open()

    def test_close_goes_on_when_a_part_fails(self):
        bench = SimBench().open()
        adapter = bench.adapter

        class Broken:
            def close(self):
                raise RuntimeError("svc")
        bench.service(Broken())
        bench.close()
        self.assertIsNone(bench.comm)
        self.assertFalse(adapter._open)

    def test_end_test_that_fails_reports_and_cleans_up(self):
        bench = SimBench().open()
        self.addCleanup(bench.close)
        bench.reset()
        sub = bench.comm.subscribe(LinkError, lambda e: None)

        def broken():
            raise RuntimeError("power")
        bench.power.end_test = broken
        bench.end_test()
        self.assertTrue(any("power" in p for p in bench.end_problems))
        self.assertNotIn(sub, bench.comm.bus.subscribers())
        bench.reset()                                               # the next test starts clean


class StationFilterTests(unittest.TestCase):
    def test_a_filter_set_before_the_test_comes_back(self):
        adapter = FakeHttpComAdapter(channels=MyChannels)
        ch = MyChannels.CONTROL
        adapter.write_filter(adapter.protocol(ch).path, adapter.number(ch), "INCLUSIVE", [[(0, 0xAA)]])
        adapter.begin_test()
        adapter.add_filter(comut(DEST, SRC, 0x20))
        adapter.end_test()
        self.assertEqual(adapter.get_filter(ch), ("INCLUSIVE", [[(0, 0xAA)]]))

    def test_no_change_no_write(self):
        adapter = FakeHttpComAdapter(channels=MyChannels)
        adapter.begin_test()
        adapter.end_test()
        self.assertEqual(adapter.filters, {})


class DownHttpCom(FakeHttpComAdapter):
    def get(self, *args, **kw):
        raise AdapterError("down")


class PollBackoffTests(unittest.TestCase):
    def test_a_down_httpcom_does_not_flood(self):
        adapter = DownHttpCom(channels=[MyChannels.CONTROL])
        adapter.retry_interval = 0.1
        comm = open_comm(adapter)
        errors = []
        comm.subscribe(LinkError, errors.append)
        time.sleep(0.5)
        comm.close()
        self.assertGreaterEqual(len(errors), 2)                    # still reported while it lasts
        self.assertLess(len(errors), 15)                           # not every 5 ms (~100)


class OldAdapter(HttpComAdapter):
    """An adapter written before delete_messages existed."""

    def post(self, path, interface, body, timeout):
        return {}

    def get(self, path, interface, timeout):
        return {"messages": []}


class OldAdapterTests(unittest.TestCase):
    def test_an_adapter_without_delete_messages_opens(self):
        adapter = OldAdapter(channels=[MyChannels.CONTROL], manual=True)
        with self.assertLogs("asl_testing.adapter.httpcom.adapter", "WARNING"):
            adapter.open(None)
        adapter.close()


class ReportWriteTests(unittest.TestCase):
    def test_report_is_written_whole_and_not_after_every_test(self):
        with TemporaryDirectory() as root:
            report = Report(root, bench="sim", run_name="r")
            report.add_test(id="t1", outcome="passed", duration_s=0.1)
            report.write_if_due()
            first = report.path.stat().st_mtime_ns
            report.add_test(id="t2", outcome="passed", duration_s=0.1)
            self.assertIsNone(report.write_if_due())              # within write_interval
            self.assertEqual(report.path.stat().st_mtime_ns, first)
            report.write()
            self.assertEqual(len(json.loads(report.path.read_text(encoding="utf-8"))["tests"]), 2)
            self.assertFalse(list(Path(report.path.parent).glob("*.tmp")))


if __name__ == "__main__":
    unittest.main()
