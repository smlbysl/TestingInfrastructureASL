"""Parts of a bench beside Comm: power, manual steps, nodes, kept periodic sends, @rule, test decorators."""

__author__ = "İsmail Baysal"

import time
import unittest

from asl_testing.message.history import case_mark
from asl_testing import Direction, Timing, marks
from asl_testing.bench.manual import Manual
from asl_testing.testing.marks import PreconditionFailed, allow, precondition, use_rules
from asl_testing.bench.power import ManualPower, PsuPower, SwitchPower
from asl_testing.testing.rules import rule
from benches.demo import DemoBench
from projects.example_project.dut import DEVICE
from projects.example_project.messages import comut, motor_cmd
from projects.example_project.nodes import CMD_ID, MOTOR
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class PowerTests(unittest.TestCase):
    def test_switch_psu_and_manual_power(self):
        calls = []
        power = SwitchPower(calls.append)
        power.cycle(off_time=0)
        self.assertEqual((calls, power.is_on), ([False, True], True))

        class Psu:
            def output(self, on):
                calls.append(("psu", on))
        PsuPower(Psu()).off()
        self.assertEqual(calls[-1], ("psu", False))

        steps = []
        ManualPower(Manual(ask=steps.append)).on()
        self.assertIn("ON", steps[0])

    def test_manual_verify(self):
        self.assertTrue(Manual.auto().verify("ok?"))
        self.assertFalse(Manual(confirm=lambda q: False).verify("ok?"))


class MarksTests(unittest.TestCase):
    def test_class_then_test_and_base_classes(self):
        @use_rules("base")
        class Base:
            pass

        @use_rules("cls")
        @allow("integrity")
        class Child(Base):
            @use_rules("fn")
            @precondition(len)
            def test(self):
                pass

        rules, allowed, pre = marks.of(Child().test, Child)
        self.assertEqual((rules, allowed, pre), (["base", "cls", "fn"], ["integrity"], [len]))

    def test_failed_precondition_raises(self):
        class Bench:
            rules = None

        def never(bench):
            return False

        def test():
            pass
        precondition(never)(test)
        with self.assertRaises(PreconditionFailed):
            marks.apply(Bench(), test)


@rule(comut)
def small(values):
    if values.comut[0] > 10:
        return f"comut[0] = {values.comut[0]}"


class FunctionRuleTests(CommTestCase):
    def test_violation_of_a_function_rule(self):
        self.rules.add(small)
        self.rules.expect_violation("small", count=1)
        rx = comut(DEST, SRC, 0x20)
        tx = comut(DEST, SRC, 0x20, direction=Direction.TX)
        for value in (1, 20):
            tx.comut[0] = value
            self.device_sends(tx)
        self.expect_value(rx, lambda s: s.comut[0] == 20, after=case_mark())


class KeptSendTests(CommTestCase):
    def test_bench_sends_stay_test_sends_stop(self):
        kept = motor_cmd(SRC, DEST, 0x34, direction=Direction.TX, tx=Timing(0.02))
        self.bench.keep_sending(kept)
        mine = motor_cmd(SRC, DEST, 0x35, direction=Direction.TX, tx=Timing(0.02))
        self.comm.start(mine)
        self.comm.stop_all()                                    # the test stops everything ...
        self.bench.reset()                                      # ... the bench's send starts again
        try:
            self.assertTrue(self.comm.tx.is_running(kept) and kept._registered)
            self.assertFalse(self.comm.tx.is_running(mine) or mine._registered)
        finally:
            self.bench.stop_sending(kept)
            self.bench._kept.pop(id(kept))
        self.bench.reset()
        self.assertFalse(self.comm.tx.is_running(kept) or kept._registered)


class NodeTests(unittest.TestCase):
    def test_node_answers_and_scenario_goes_back(self):
        bench = DemoBench().open()
        self.addCleanup(bench.close)
        motor = bench.node("motor")
        bench.reset()
        motor.scenario = "wrong_speed"
        motor.answer.has_sent()
        cmd = motor_cmd(DEVICE, MOTOR, CMD_ID, direction=Direction.TX, speed=7)
        bench.adapter.inject(cmd.channel, cmd.pack())
        self.assertTrue(bench.comm.wait_sent(motor.answer, timeout=1.0))
        self.assertEqual(motor.answer.speed, 8)
        bench.end_test()
        self.assertEqual(motor.scenario, "normal")
        motor.heartbeat.has_sent()
        bench.reset()
        time.sleep(0.25)
        self.assertGreaterEqual(motor.heartbeat.has_sent(), 1)  # the node's periodic send goes on
        with self.assertRaises(KeyError):
            bench.node("pump")
