"""check(): logic, strict types, soft failures and the verdict; steps with requirements; strict mode."""

__author__ = "İsmail Baysal"

import enum
import unittest

from asl_testing import strict, trace
from asl_testing.checks import CheckError, CheckedTestCase, CheckFailed, Logic, check, summary, take_failures, verdict
from asl_testing.spec import Level, Technique, spec
from asl_testing.trace import StepError, step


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
