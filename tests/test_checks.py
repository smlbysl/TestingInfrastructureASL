"""check(): logic, strict types, soft failures and the verdict; steps with requirements; strict mode."""

__author__ = "İsmail Baysal"

import enum
import threading
import time
import unittest

from asl_testing import strict, trace
from asl_testing import Direction
from asl_testing.testing.checks import (THIS_CASE, CheckError, CheckedTestCase, CheckFailed, Logic, check, expect, measure,
                                require, summary, take_failures, verdict, verify)
from asl_testing.testing.marks import PreconditionFailed
from asl_testing.testing.spec import Level, Technique, spec
from asl_testing.testing.trace import StepError, step
from projects.example_project.messages import comut, motor_cmd
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class Mode(enum.Enum):
    OFF = 0
    ON = 1


class CheckTests(unittest.TestCase):
    def setUp(self):
        trace.begin("t", tc_id="DEV-TC001", requirements=["SRS-1", "SRS-2"])
        self.addCleanup(trace.end)

    def test_logic(self):
        cases = [
            (Logic.IS_EQUAL, 2, 2, True), (Logic.IS_NOT_EQUAL, 2, 3, True),
            (Logic.IS_BETWEEN, (0.1, 0.13), 0.13, True), (Logic.IS_BETWEEN, (0.1, 0.13), 0.131, False),
            (Logic.IS_NOT_BETWEEN, (-20.0, 50.0), 50.1, True), (Logic.IS_IN_LIST, [1, 2, 3], 2, True),
            (Logic.IS_NOT_IN_LIST, [0xFF], 0xFF, False), (Logic.IS_GREATER, 1, 2, True), (Logic.IS_LESS, 1, 2, False),
            (Logic.IS_GREATER_OR_EQUAL, 2, 2, True), (Logic.IS_LESS_OR_EQUAL, 0.05, 0.049, True),
            (Logic.IS_EQUAL, Mode.ON, Mode.ON, True),
        ]
        for logic, expected, actual, passed in cases:
            self.assertIs(check(what="x", expected=expected, actual=actual, logic=logic), passed, (logic, actual))
        self.assertTrue(check(what="V", expected=3.3, actual=3.34, logic=Logic.IS_APPROX_EQUAL, tolerance=0.05))
        self.assertFalse(check(what="V", expected=3.3, actual=3.36, logic="IS_APPROX_EQUAL", tolerance=0.05))
        take_failures()

    def test_strict_types_are_script_errors(self):
        for expected, actual in [(1, True), (50, 50.0), ("ON", Mode.ON), (1, "1")]:
            with self.assertRaises(CheckError):
                check(what="x", expected=expected, actual=actual)
        with self.assertRaises(CheckError):
            check(what="x", expected=1.0, actual=1.0, tolerance=0.1)            # tolerance only with APPROX
        with self.assertRaises(CheckError):
            check(what="x", expected=1.0, actual=1.0, logic=Logic.IS_APPROX_EQUAL)
        with self.assertRaises(CheckError):
            check(what="x", expected=(1, 2.0), actual=1, logic=Logic.IS_BETWEEN)
        with self.assertRaises(CheckError):
            check(what=" ", expected=1, actual=1)
        self.assertEqual(take_failures(), [])

    def test_soft_failures_and_the_verdict(self):
        with step("Mod 2", requirements=["SRS-1"]):
            self.assertFalse(check(what="Motor Mode", expected=2, actual=1))
            self.assertTrue(check(what="Motor Speed", expected=0, actual=0))
        check(what="Supply", expected=28.0, actual=27.0)
        with self.assertRaises(CheckFailed) as ctx:
            verdict()
        self.assertEqual(str(ctx.exception), "DEV-TC001: 2 checks FAILED\n"
                                             "  [Mod 2] Motor Mode: expected=2 (IS_EQUAL) actual=1\n"
                                             "  Supply: expected=28.0 (IS_EQUAL) actual=27.0")
        verdict()                                                   # given once
        records = [r for r in trace.current().snapshot() if r["kind"] == "check"]
        self.assertEqual((records[0]["step"], records[0]["result"], records[0]["logic"]), ("Mod 2", "fail", "IS_EQUAL"))

    def test_fatal(self):
        with self.assertRaises(CheckFailed):
            check(what="Mode", expected=Mode.ON, actual=Mode.OFF, fatal=True)
        self.assertEqual(take_failures(), [])

    def test_step_requirements_are_a_subset(self):
        with self.assertRaises(StepError):
            with step("x", requirements=["SRS-9"]):
                pass
        with step(requirements="SRS-2"):
            check(what="a", expected=1, actual=1)
        start = [r for r in trace.current().snapshot() if r["kind"] == "step"][0]
        self.assertEqual(start["requirements"], ["SRS-2"])

    def test_summary_without_failures_text(self):
        self.assertEqual(summary([]), "DEV-TC001: 0 checks FAILED")


class StrictTests(unittest.TestCase):
    def setUp(self):
        strict.enable()
        self.addCleanup(strict.disable)

    def test_spec_rules(self):
        with self.assertRaises(ValueError) as ctx:
            spec(description="short", requirements=["srs-1", "SRS-2", "SRS-2"])
        text = str(ctx.exception)
        for part in ("description starts", "8 words", "requirements", "level", "technique", "preconditions"):
            self.assertIn(part, text)
        spec(description="This test case verifies that; Motor Mode is 2 after the mode command.",
             requirements=["SRS-101"], level=Level.HSI, technique=Technique.EP, preconditions=["DUT is OPERATIONAL"])

    def test_step_and_check_rules(self):
        trace.begin("t", requirements=["SRS-1"])
        self.addCleanup(trace.end)
        with self.assertRaises(CheckError):
            check(what="x", expected=1, actual=1)                   # outside a step
        with self.assertRaises(StepError):
            with step("no requirements"):
                pass
        with self.assertRaises(StepError):
            with step(requirements=["SRS-1"]):
                pass                                                # no check inside
        with step(requirements=["SRS-1"]):
            check(what="x", expected=1, actual=1)

    def test_disable(self):
        strict.disable()
        spec(description="short")


class AttachTests(unittest.TestCase):
    def test_unittest_fails_after_the_body(self):
        class T(CheckedTestCase):
            def test_tc001_x(self):
                check(what="a", expected=1, actual=2)
                check(what="b", expected=1, actual=1)

        result = unittest.TestResult()
        T("test_tc001_x").run(result)
        self.assertEqual(len(result.failures), 1)
        self.assertIn("1 check FAILED\n  a: expected=1 (IS_EQUAL) actual=2", result.failures[0][1])


if __name__ == "__main__":
    unittest.main()


class WrapperTests(CommTestCase):
    """expect / require / verify / measure on the bench (simulated device)."""

    def device_sends(self, value, delay=0.0):
        def run():
            time.sleep(delay)
            super(WrapperTests, self).device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(value, 0)))
        if delay:
            threading.Thread(target=run, daemon=True).start()
        else:
            run()

    def failures(self):
        return [f["what"] for f in take_failures()]

    def test_expect_and_measure(self):
        self.assertFalse(expect(what="a", expected=1, actual=2))
        self.assertTrue(measure(what="Boot Time", value=1.2, high=3, unit="s"))
        self.assertFalse(measure(what="Supply", value=30, low=24, high=29))
        self.assertEqual(self.failures(), ["a", "Supply"])
        with self.assertRaises(CheckError):
            measure(what="x", value=1)

    def test_require_is_an_error(self):
        self.assertIsNone(require(what="DUT State", expected=1, actual=1))
        with self.assertRaises(PreconditionFailed) as ctx:
            require(what="DUT State", expected=1, actual=0)
        self.assertIn("DUT State: expected=1 (IS_EQUAL) actual=0", str(ctx.exception))
        self.assertEqual(take_failures(), [])                    # an ERROR, not a failed check

    def test_verify_waits_for_a_new_packet(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends(5)                                    # before the call: not seen without since
        self.device_sends(7, delay=0.05)
        values = verify(what="Comut", msg=status, field=lambda s: s.comut[0], expected=7, within=1.0)
        self.assertEqual(values.comut[0], 7)
        self.assertIsNone(verify(what="Comut", msg=status, field=lambda s: s.comut[0], expected=5, within=0.05))
        failed = take_failures()
        self.assertEqual(failed[0]["actual"], "no new comut packet (last before: 7)")

    def test_verify_since_this_case_and_a_send(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends(3)
        time.sleep(0.05)
        self.assertIsNotNone(verify(what="Comut", msg=status, field=lambda s: s.comut[0], expected=3,
                                    since=THIS_CASE, within=0.05))
        cmd = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX)
        self.comm.send(cmd)
        self.assertIsNone(verify(what="Comut", msg=status, field=lambda s: s.comut[0], expected=3, since=cmd,
                                 within=0.05))                  # 3 came before the command
        self.device_sends(4)
        self.assertIsNotNone(verify(what="Comut", msg=status, field=lambda s: s.comut[0], expected=(4, 9),
                                    logic=Logic.IS_BETWEEN, since=cmd, within=0.5))
        self.assertEqual(self.failures(), ["Comut"])
        with self.assertRaises(CheckError):
            verify(what="x", msg=status, field=lambda s: s.comut[0], expected=3.0, since=THIS_CASE, within=0.05)

    def test_verify_without_any_packet(self):
        status = comut(DEST, SRC, 0x20)
        self.assertIsNone(verify(what="Comut", msg=status, field=lambda s: s.comut[0], expected=1, within=0.05))
        self.assertTrue(take_failures()[0]["actual"].startswith("no new comut packet"))   # (+ last before)


class UnsubscribeTests(CommTestCase):
    def test_comm_unsubscribe(self):
        from asl_testing import MessageSent
        seen = []
        sub = self.comm.subscribe(MessageSent, seen.append)
        self.comm.send(motor_cmd(SRC, DEST, 0x30, direction=Direction.TX))
        self.comm.bus.flush()
        self.comm.unsubscribe(sub)
        self.comm.unsubscribe(sub)                              # second time: nothing
        self.comm.send(motor_cmd(SRC, DEST, 0x30, direction=Direction.TX))
        self.comm.bus.flush()
        self.assertEqual(len([e for e in seen if isinstance(e.message, motor_cmd)]), 1)
