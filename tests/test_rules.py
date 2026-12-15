"""Rules (asl_testing/testing/rules.py): checked in the background, the verdict at the end of the test.

Each test calls self.rules.finish() itself to look at the result (the base then has nothing left to judge).
"""

__author__ = "İsmail Baysal"

import time
import unittest

from asl_testing import Direction, LinkError, Timing
from asl_testing.testing.rules import (Counter, Forbid, InList, Periodic, Range, Received, RuleEngine, Sent, when)
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class RuleTests(CommTestCase):
    def device(self, counter: int = 0, value: int = 0) -> None:
        tx = comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(value, 0))
        tx.messageCounter.val = (counter - 1) % 256               # pack() counts it up
        self.device_sends(tx)

    def bad_checksum(self) -> None:
        rx = comut(DEST, SRC, 0x20)                               # an invalid packet needs its RX message
        wire = bytearray(comut(DEST, SRC, 0x20, direction=Direction.TX).pack())
        wire[-1] ^= 0xFF
        self.adapter.inject(rx.channel, bytes(wire))
        deadline = time.monotonic() + self.timeout
        while not self.rules.violations("integrity") and time.monotonic() < deadline:
            time.sleep(0.005)

    def settle(self, rx, count: int) -> None:
        deadline = time.monotonic() + self.timeout
        while len(rx.rx_history.this_case()) < count and time.monotonic() < deadline:
            time.sleep(0.005)

    def test_counter_jump_fails_the_test(self):
        rx = comut(DEST, SRC, 0x20)
        self.rules.add(Counter(rx, "messageCounter", wrap=256))
        for n in (254, 255, 0, 2):
            self.device(n)
        self.settle(rx, 4)
        result = self.rules.finish()
        self.assertEqual(result.failures, ["rule counter: comut.messageCounter: 0 -> 2, expected 1"])
        self.assertEqual(result.active, ["integrity", "extrabytes", "nounknown", "linkok", "counter"])

    def test_suspended_rule_sees_nothing_and_starts_again(self):
        rx = comut(DEST, SRC, 0x20)
        self.rules.add(Counter(rx, "messageCounter"))
        self.device(1)
        self.settle(rx, 1)
        with self.rules.suspended("counter"):
            self.device(7)
            self.settle(rx, 2)
        self.device(20)                                           # first packet after the block: new start
        self.device(21)
        self.settle(rx, 4)
        result = self.rules.finish()
        self.assertEqual((result.failures, result.suspended), ([], ["counter"]))

    def test_allowed_rule_only_warns(self):
        self.bad_checksum()
        self.rules.allow("integrity")                             # also after the violation
        result = self.rules.finish()
        self.assertEqual(result.failures, [])
        self.assertEqual([(v.rule, v.severity) for v in result.violations], [("integrity", "warn")])
        self.assertEqual(result.allowed, ["integrity"])

    def test_expected_violation(self):
        self.rules.expect_violation("integrity", count=1)
        self.bad_checksum()
        result = self.rules.finish()
        self.assertEqual(result.failures, [])
        self.assertEqual(result.violations[0].severity, "expected")
        self.rules.begin()
        self.rules.expect_violation("integrity")
        self.assertEqual(self.rules.finish().failures, ["rule integrity: expected a violation(s), got 0"])

    def test_link_problem_is_an_error(self):
        self.comm.bus.publish(LinkError(None, "send", OSError("down"), time.time()))
        result = self.rules.finish()
        self.assertEqual((result.failures, len(result.errors)), ([], 1))

    def test_periodic(self):
        rx = comut(DEST, SRC, 0x20)
        never = comut(DEST, SRC, 0x21)
        self.rules.add(Periodic(rx, 0.1, tolerance=0.5), Periodic(never, 0.01, name="never"))
        self.device()
        time.sleep(0.1)
        self.device()                                             # ~0.1 s: fine
        time.sleep(0.3)
        self.device()                                             # ~0.3 s: late
        self.settle(rx, 3)
        failures = self.rules.finish().failures
        self.assertEqual(len(failures), 2, failures)
        self.assertIn("between packets", failures[0])
        self.assertIn("never", failures[1])

    def test_value_rules(self):
        rx = comut(DEST, SRC, 0x20)
        self.rules.add(Range(rx, "messageCounter", 0, 5), InList(comut, "messageCounter", [1, 2, 9], name="list"),
                       Forbid(rx, lambda s: s.comut[0] == 7))
        self.device(1)
        self.device(9, value=7)
        self.settle(rx, 2)
        self.assertEqual([f.split(":")[0] for f in self.rules.finish().failures],
                         ["rule range", "rule forbid"])

    def test_conditional_rule(self):
        state = {"on": False}
        rx = comut(DEST, SRC, 0x20)
        self.rules.add(when(lambda: state["on"]).then(Range(rx, "messageCounter", 0, 5)))
        self.device(9)
        self.settle(rx, 1)
        self.rules.violations()                                   # the packet is handled while off
        state["on"] = True
        self.device(9)
        self.settle(rx, 2)
        self.assertEqual(len(self.rules.finish().failures), 1)

    def test_received_and_sent(self):
        req = comut(SRC, DEST, 0x21, direction=Direction.TX)
        rx = comut(DEST, SRC, 0x20)
        self.rules.add(Sent(req), Received(rx, within=1.0), Received(comut(DEST, SRC, 0x22), 1.0, name="other"))
        self.send(req)
        self.device()
        self.settle(rx, 1)
        self.assertEqual(self.rules.finish().failures, ["rule other: comut: not received"])

    def test_unknown_rule_name(self):
        with self.assertRaises(KeyError):
            self.rules.allow("integrty")


class EngineTests(unittest.TestCase):
    def test_finish_once_and_from_definitions(self):
        engine = RuleEngine()
        self.assertIsNone(engine.finish())                       # no test running
        engine.begin()
        self.assertIsNotNone(engine.finish())
        self.assertIsNone(engine.finish())
        ProjectBase.clear_registry()
        self.addCleanup(ProjectBase.clear_registry)
        comut(DEST, SRC, 0x20, rx=Timing(0.1))
        rules = Periodic.from_definitions(ProjectBase)
        self.assertEqual([(r.name, r.period) for r in rules], [("periodic.comut", 0.1)])


if __name__ == "__main__":
    unittest.main()
