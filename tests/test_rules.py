"""Rules on the bench: groups, severities, allow / expect / suspended / when, @rules, scopes (suite, test)."""

__author__ = "İsmail Baysal"

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

from asl_testing import (Bench, Counter, Direction, InList, LinkError, NotReceived, Periodic, Range, ReceivedWithin,
                         RuleError, Station, Timing, rule, rules, verify)
from asl_testing.testing import log
from asl_testing.testing.log import Sink
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut, motor_cmd

ROOT = Path(__file__).resolve().parents[1]
SRC, DEST = 0x0001, 0x0002
STATION = {"interfaces": {"rs422.p0": {"via": "sim", "protocol": "rs422", "interface": 0}},
           "sim": {"poll_interval": 0.002},
           "power": {"type": "sim", "switch": [1], "output": {"1": {"voltage": 28.0, "current": 3.0}}}}


class Lines(Sink):
    def __init__(self):
        self.lines = []

    def write_check(self, check):
        self.lines.append(check.text())

    def write_note(self, level, text):
        self.lines.append(text)


class RuleTestCase(unittest.TestCase):
    def setUp(self):
        self.out = Lines()
        log.use(self.out)
        self.addCleanup(log.use)
        ProjectBase.clear_registry()
        self.bench = Bench(Station.from_dict(STATION), MyChannels, [ProjectBase])
        self.bench.open()
        self.addCleanup(self.bench.close)
        self.addCleanup(verify.take_soft_failures)

    def send(self, msg, raw: bytes = None) -> None:
        ch = msg.channel
        data = msg.pack() if raw is None else raw
        self.bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(data))

    def bad_crc(self):
        bad = bytearray(comut(DEST, SRC, 0x20, direction=Direction.TX).pack())
        bad[-1] ^= 0xFF
        self.send(comut(DEST, SRC, 0x20, direction=Direction.TX), bytes(bad))

    def motor(self, speed):
        self.send(motor_cmd(DEST, SRC, 0x30, direction=Direction.TX, speed=speed))

    def settle(self, seconds=0.05):
        time.sleep(seconds)
        self.bench.rules.sync()

    def rule_lines(self):
        return [line for line in self.out.lines if line.startswith("RULE")]


class SeverityTests(RuleTestCase):
    def test_fail_is_a_soft_failure(self):
        comut(DEST, SRC, 0x20)
        self.bench.begin_test()
        self.bad_crc()
        self.settle()
        with self.assertRaises(AssertionError) as caught:
            self.bench.end_test()
        self.assertIn("RULE integrity/crc: invalid comut", str(caught.exception))
        self.assertTrue(self.rule_lines()[0].endswith("(fail)"))

    def test_error_is_rule_error_and_wins(self):
        comut(DEST, SRC, 0x20)
        self.bench.begin_test()
        self.bad_crc()
        self.bench.comm.bus.publish(LinkError(MyChannels.CONTROL, "send", OSError("down"), time.time()))
        self.settle()
        with self.assertRaises(RuleError) as caught:
            self.bench.end_test()
        self.assertIn("integrity/linkok: send on rs422.p0: down", str(caught.exception))
        self.assertEqual(verify.soft_failures(), [])                     # the fail was raised away with it

    def test_warn_and_allow(self):
        comut(DEST, SRC, 0x20)
        with self.bench.test():
            self.bench.rules.allow("integrity")
            self.bad_crc()
            self.settle()
        self.assertTrue(self.rule_lines()[0].endswith("(warn)"))
        with self.assertRaises(AssertionError):                          # allow was for that test only
            with self.bench.test():
                self.bad_crc()
                self.settle()

    def test_extra_bytes_warns(self):
        comut(DEST, SRC, 0x20)
        with self.bench.test():
            self.send(comut(DEST, SRC, 0x20, direction=Direction.TX),
                      comut(DEST, SRC, 0x20, direction=Direction.TX).pack() + b"\xAA\xBB")
            self.settle()
        self.assertIn("RULE integrity/extrabytes: comut on rs422.p0: 2 extra bytes (aa bb) (warn)", self.rule_lines())


class ExpectAndSuspendTests(RuleTestCase):
    def test_expected_violation_passes(self):
        comut(DEST, SRC, 0x20)
        with self.bench.test():
            self.bench.rules.expect_violation("crc", count=1)
            self.bad_crc()
            self.settle()
        self.assertTrue(self.rule_lines()[0].endswith("(expected)"))

    def test_expected_violation_missing_fails(self):
        with self.assertRaises(AssertionError) as caught:
            with self.bench.test():
                self.bench.rules.expect_violation("integrity")
        self.assertIn("expected violation of integrity: at least 1, seen 0", str(caught.exception))

    def test_wrong_count_fails(self):
        comut(DEST, SRC, 0x20)
        with self.assertRaises(AssertionError):
            with self.bench.test():
                self.bench.rules.expect_violation("crc", count=2)
                self.bad_crc()
                self.settle()

    def test_suspended(self):
        comut(DEST, SRC, 0x20)
        with self.bench.test():
            with self.bench.rules.suspended("crc"):
                self.bad_crc()
                self.settle()
        self.assertEqual(self.rule_lines(), [])


class MessageRuleTests(RuleTestCase):
    def test_counter_range_inlist_and_own_rule(self):
        motor_cmd(DEST, SRC, 0x30)

        @rule(severity="warn")
        def no_zero(event):
            if isinstance(event.message, motor_cmd) and event.snapshot().speed == 0:
                return "speed 0"

        with self.assertRaises(AssertionError) as caught:
            with self.bench.test():
                status = motor_cmd(DEST, SRC, 0x30)
                self.bench.rules.add(Counter(status, "speed"), Range(status, "speed", 0, 10),
                                     InList(status, "speed", range(0, 5)), no_zero)
                for speed in (0, 1, 2, 4, 20):
                    self.motor(speed)
                self.settle()
        text = str(caught.exception)
        self.assertIn("content/counter: motor_cmd.speed: 2 -> 4, expected 3", text)
        self.assertIn("content/range: motor_cmd.speed = 20, expected 0..10", text)
        self.assertIn("content/inlist: motor_cmd.speed = 20", text)
        self.assertIn("RULE content/no_zero: speed 0 (warn)", self.rule_lines())

    def test_a_field_that_is_not_there_fails_when_the_rule_is_made(self):
        status = motor_cmd(DEST, SRC, 0x30)
        for make in (lambda: Range(status, "sped", 0, 10), lambda: InList(motor_cmd, "sped", [1]),
                     lambda: Counter(status, "sped")):
            with self.assertRaises(ValueError) as caught:
                make()
            self.assertIn("motor_cmd has no field 'sped'", str(caught.exception))

    def test_a_rule_that_raises_makes_the_test_an_error(self):
        motor_cmd(DEST, SRC, 0x30)

        @rule
        def broken(event):
            return event.snapshot().no_such_field

        with self.assertRaises(RuleError) as caught, self.assertLogs("asl_testing.errors") as run_log:
            with self.bench.test():
                self.bench.rules.add(broken)
                self.motor(1)
                self.settle()
        self.assertIn("content/broken failed on MessageReceived: AttributeError", str(caught.exception))
        self.assertTrue(any(line.startswith("ERROR:asl_testing.errors:RULE content/broken: failed on")
                            and line.endswith("(error)") for line in run_log.output))     # errors.log of the run

    def test_rule_made_before_the_registry_was_cleared_still_sees_packets(self):
        early = NotReceived(motor_cmd(DEST, SRC, 0x30))
        ProjectBase.clear_registry()                                     # like a conftest before the bench
        with self.assertRaises(AssertionError) as caught:
            with self.bench.test():
                self.bench.rules.add(early)
                self.motor(1)
                self.settle()
        self.assertIn("timing/notreceived: motor_cmd received", str(caught.exception))

    def test_periodic_when_and_received_within(self):
        status = motor_cmd(DEST, SRC, 0x30)
        mode = {"on": True}
        with self.assertRaises(AssertionError) as caught:
            with self.bench.test():
                self.bench.rules.add(Periodic(status, 0.02, tolerance=0.5).when(lambda: mode["on"]),
                                     ReceivedWithin(comut(DEST, SRC, 0x20), 0.05))
                for _ in range(3):
                    self.motor(1)
                    time.sleep(0.01)
                mode["on"] = False
                self.motor(1)                                            # off: the gap is not counted
                time.sleep(0.08)
                self.motor(1)
                mode["on"] = True
                self.motor(1)
                time.sleep(0.01)
                self.motor(1)
                self.settle(0.0)
        text = str(caught.exception)
        self.assertNotIn("between packets", text)
        self.assertIn("timing/receivedwithin: comut: not received", text)


@rules(NotReceived(motor_cmd))
class DecoratedTests(RuleTestCase):
    @rules(Range(motor_cmd, "speed", 0, 5))
    def test_rules_of_the_class_and_the_method(self):
        motor_cmd(DEST, SRC, 0x30)
        self.bench.begin_test(self)
        self.motor(9)
        self.settle()
        with self.assertRaises(AssertionError) as caught:
            self.bench.end_test()
        self.assertIn("timing/notreceived: motor_cmd received", str(caught.exception))
        self.assertIn("content/range: motor_cmd.speed = 9", str(caught.exception))
        names = [r.name for r in self.bench.rules.all]
        self.assertNotIn("notreceived", names)                          # the test's rules are gone
        self.assertNotIn("range", names)


class ScopeTests(RuleTestCase):
    def test_suite_keeps_until_its_end(self):
        bench, comm = self.bench, self.bench.comm
        heartbeat = motor_cmd(SRC, DEST, 0x31, direction=Direction.TX, tx=Timing(0.01))
        status = comut(DEST, SRC, 0x20)
        with bench.suite():
            comm.start(heartbeat)
            bench.rules.add(NotReceived(motor_cmd(DEST, SRC, 0x30)))
            comm.adapter.set_filter(MyChannels.CONTROL, [[[0, 0x11]]])
            bench.power.set(voltage=12.0)
            with bench.test():
                comm.adapter.set_filter(MyChannels.CONTROL, [[[0, 0x22]]])
                bench.power.set(voltage=5.0)
            self.assertTrue(comm.tx.is_running(heartbeat))                 # the suite's: stays
            self.assertIn("notreceived", [r.name for r in bench.rules.all])
            self.assertEqual(comm.adapter.get_filter(MyChannels.CONTROL)[1], [[[0, 0x11]]])
            self.assertEqual(bench.power.psu.settings(1).voltage, 12.0)
        self.assertFalse(comm.tx.is_running(heartbeat))
        self.assertNotIn("notreceived", [r.name for r in bench.rules.all])
        self.assertEqual(comm.adapter.get_filter(MyChannels.CONTROL), ("NONE", []))
        self.assertEqual(bench.power.psu.settings(1).voltage, 28.0)
        self.assertIn("crc", [r.name for r in bench.rules.all])             # the run's stay

    def test_wrong_order(self):
        with self.assertRaises(RuntimeError):
            self.bench.end_suite()
        self.bench.begin_test()
        with self.assertRaises(RuntimeError):
            self.bench.begin_suite()
        self.bench.end_test()


class PytestResultTests(unittest.TestCase):
    def test_fail_is_failed_error_is_error(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "test_r.py").write_text(textwrap.dedent('''
            import time
            import pytest
            from asl_testing import Bench, Station, LinkError
            from projects.example_project.channels import MyChannels
            from projects.example_project.header import ProjectBase

            STATION = {"interfaces": {"rs422.p0": {"via": "sim", "protocol": "rs422", "interface": 0}}}

            @pytest.fixture(scope="module")
            def bench():
                with Bench(Station.from_dict(STATION), MyChannels, [ProjectBase]) as b:
                    yield b

            @pytest.fixture(autouse=True)
            def each_test(bench, request):
                with bench.test(request.node):
                    yield

            def test_link_error(bench):
                bench.comm.bus.publish(LinkError(MyChannels.CONTROL, "poll", OSError("x"), time.time()))

            def test_expected_missing(bench):
                bench.rules.expect_violation("crc")

            def test_clean(bench):
                pass
        '''))
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "asl_testing.testing.pytest_plugin",
                               "-p", "no:cacheprovider", "-c", os.devnull, str(folder)],
                              capture_output=True, text=True, env=env, cwd=ROOT)
        last = done.stdout.strip().splitlines()[-1]
        self.assertIn("1 failed, 2 passed, 1 error", last, done.stdout + done.stderr)
        self.assertIn("ERROR", done.stdout)


if __name__ == "__main__":
    unittest.main()
