"""verify_* / soft_verify_*, the log sinks, the pytest plugin and the bench's bad packet check."""

__author__ = "İsmail Baysal"

import logging
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path

from asl_testing import Bench, Direction, Station, log, verify
from asl_testing.testing.log import Check, DefaultSink, ExpansionSink, Sink
from asl_testing.testing.verify import (soft_verify_equal, soft_verify_wait, verify_wait, verify_approx, verify_between, verify_equal, verify_false,
                                verify_greater, verify_in, verify_less, verify_not_equal, verify_true)
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut, motor_cmd

ROOT = Path(__file__).resolve().parents[1]
SRC, DEST = 0x0001, 0x0002


class ListSink(Sink):
    def __init__(self):
        self.checks, self.notes = [], []

    def write_check(self, check):
        self.checks.append(check)

    def write_note(self, level, text):
        self.notes.append((level, text))


class SinkTestCase(unittest.TestCase):
    def setUp(self):
        self.sink = ListSink()
        log.use(self.sink)
        self.addCleanup(log.use)
        verify.take_soft_failures()
        self.addCleanup(verify.take_soft_failures)


class WaitTests(SinkTestCase):
    def setUp(self):
        super().setUp()
        self.status = motor_cmd(DEST, SRC, 0x30)
        self.tx = motor_cmd(DEST, SRC, 0x30, direction=Direction.TX)

    def arrive(self, speed):
        self.tx.speed = speed
        self.assertTrue(self.status.decode(self.tx.pack()))

    def test_it_comes(self):
        timer = threading.Timer(0.05, self.arrive, [4])
        timer.start()
        self.addCleanup(timer.join)
        rec = verify_wait(self.status, speed=4, timeout=1.0, name="Speed")
        self.assertEqual(rec.snapshot().speed, 4)
        check, = self.sink.checks
        self.assertRegex(check.text(), r"^Speed: expected speed == 4 within 1 s, actual speed=4 after 0\.\d{3} s$")

    def test_it_does_not_come(self):
        mark = self.status.rx_history.mark()
        self.arrive(2)
        with self.assertRaisesRegex(AssertionError, r"did not come, 1 packet\(s\) received, last speed=2"):
            verify_wait(self.status, speed=4, timeout=0.02, after=mark)
        self.assertIsNone(soft_verify_wait(self.status, lambda s: s.speed > 5, timeout=0.02))
        self.assertIn("did not come, 0 packet(s)", verify.take_soft_failures()[0].actual)

    def test_after_a_mark(self):
        mark = self.status.rx_history.mark()
        self.arrive(4)
        self.arrive(5)                                      # the live object shows 5 already
        self.assertIsNotNone(verify_wait(self.status, lambda s: s.speed < 5, speed=4, timeout=0, after=mark))
        self.assertEqual(self.sink.checks[0].actual, "speed=4, there before the wait")

    def test_wrong_use_is_an_error_at_once(self):
        with self.assertRaises(TypeError):
            verify_wait(self.status, timeout=0)
        with self.assertRaisesRegex(AttributeError, "sped"):
            verify_wait(self.status, sped=4, timeout=5)
        with self.assertRaisesRegex(ValueError, "not received"):
            verify_wait(self.tx, speed=4)


class VerifyTests(SinkTestCase):
    def test_passing_checks_are_written_too(self):
        verify_equal(1, 1, "a")
        verify_not_equal(1, 2, "b")
        verify_in("KKK", ("KKK", "ADOP"), "c")
        verify_approx(28.2, 28.0, 0.5, "d")
        verify_between(5, 0, 10, "e")
        verify_less(1, 2, "f")
        verify_greater(2, 1, "g")
        verify_true([1], "h")
        verify_false(0, "i")
        self.assertEqual([c.name for c in self.sink.checks], list("abcdefghi"))
        self.assertTrue(all(c.passed for c in self.sink.checks))

    def test_failed_check_stops_with_its_text(self):
        with self.assertRaises(AssertionError) as caught:
            verify_equal("99", "100", "Serial Number")
        self.assertEqual(str(caught.exception), "Serial Number: expected == '100', actual '99'")
        self.assertEqual(self.sink.checks[-1].result, "FAILED")

    def test_soft_failure_goes_on_and_is_raised_once(self):
        soft_verify_equal(1, 2, "x")
        soft_verify_equal(3, 3, "y")
        soft_verify_equal(4, 5, "z")
        self.assertEqual([c.name for c in verify.soft_failures()], ["x", "z"])
        with self.assertRaises(AssertionError) as caught:
            verify.raise_soft()
        self.assertIn("2 soft check(s) failed", str(caught.exception))
        verify.raise_soft()                                         # forgotten: nothing

    def test_notes(self):
        log.info("RET", [1, 2])
        log.warning("late")
        self.assertEqual(self.sink.notes, [(logging.INFO, "RET [1, 2]"), (logging.WARNING, "late")])


class SinkFormatTests(unittest.TestCase):
    def test_default_and_expansion_lines(self):
        check = Check("Serial Number", "==", "100", "100", True)
        with self.assertLogs("asl.verify", logging.INFO) as default:
            DefaultSink().write_check(check)
        self.assertEqual(default.records[0].getMessage(),
                         "CHECK Serial Number: expected == '100', actual '100' -> PASSED")
        with self.assertLogs("project", logging.INFO) as expansion:
            ExpansionSink(logging.getLogger("project")).write_check(Check("CRC", "==", 4660, 4661, False))
        self.assertEqual([r.getMessage() for r in expansion.records],
                         ["EXPECTED  CRC == 4660", "ACTUAL    CRC = 4661", "RESULT    FAILED"])
        self.assertEqual(expansion.records[-1].levelno, logging.ERROR)

    def test_info_lines_pass_with_python_default_levels(self):
        logger = logging.getLogger("asl.verify.level_check")
        self.assertEqual(logger.level, logging.NOTSET)
        DefaultSink(logger)
        self.assertTrue(logger.isEnabledFor(logging.INFO))              # root WARNING would drop PASSED lines
        kept = logging.getLogger("asl.verify.kept")
        kept.setLevel(logging.ERROR)
        ExpansionSink(kept)
        self.assertEqual(kept.level, logging.ERROR)                     # a level the project set stays

    def test_several_sinks(self):
        a, b = ListSink(), ListSink()
        log.use(a, b)
        self.addCleanup(log.use)
        verify_equal(1, 1, "one")
        self.assertEqual((len(a.checks), len(b.checks)), (1, 1))


class PytestPluginTests(unittest.TestCase):
    def run_pytest(self, body: str) -> subprocess.CompletedProcess:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "test_soft.py").write_text(textwrap.dedent(body))
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "asl_testing.testing.pytest_plugin",
                               "-p", "no:cacheprovider", "-c", os.devnull, str(folder)],
                              capture_output=True, text=True, env=env, cwd=ROOT)

    def test_soft_failure_makes_the_test_failed_not_error(self):
        done = self.run_pytest('''
            from asl_testing.testing.verify import soft_verify_equal, verify_equal

            def test_soft():
                soft_verify_equal(1, 2, "soft one")
                verify_equal(3, 3, "goes on")

            def test_clean():
                soft_verify_equal(1, 1, "fine")
        ''')
        self.assertIn("1 failed, 1 passed", done.stdout, done.stdout + done.stderr)
        self.assertNotIn("error", done.stdout.splitlines()[-1])
        self.assertIn("soft one: expected == 2, actual 1", done.stdout)


class BenchBadPacketTests(SinkTestCase):
    STATION = {"interfaces": {"rs422.p0": {"via": "sim", "protocol": "rs422", "interface": 0}},
               "sim": {"poll_interval": 0.005}}

    def setUp(self):
        super().setUp()
        ProjectBase.clear_registry()
        self.bench = Bench(Station.from_dict(self.STATION), MyChannels, [ProjectBase])
        self.bench.open()
        self.addCleanup(self.bench.close)

    def inject_bad(self):
        msg = comut(DEST, SRC, 0x20, direction=Direction.TX)
        bad = bytearray(msg.pack())
        bad[-1] ^= 0xFF
        ch = msg.channel
        self.bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(bytes(bad)))

    def test_bad_packet_is_a_soft_failure_and_end_test_fails(self):
        comut(DEST, SRC, 0x20)
        self.bench.begin_test()
        self.inject_bad()
        deadline = time.monotonic() + 1.0
        while not verify.soft_failures() and time.monotonic() < deadline:
            time.sleep(0.01)
        verify_equal(1, 1, "the test goes on")
        with self.assertRaises(AssertionError) as caught:
            self.bench.end_test()
        self.assertIn("RULE integrity/crc: invalid comut on rs422.p0", str(caught.exception))
        self.assertEqual(self.bench.comm.bus.subscribers(), [self.bench.rules._sub])   # only the rule engine

    def test_clean_test_passes(self):
        with self.bench.test():
            verify_equal(1, 1, "fine")


if __name__ == "__main__":
    unittest.main()
