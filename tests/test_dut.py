"""Dut: state from its packets, OFF / LOST, ensure / request / restart, the state manager rules."""

__author__ = "İsmail Baysal"

import threading
import time
import unittest
from pathlib import Path

from asl_testing import Bench, DutNotReady, Station
from asl_testing.bench import manual
from asl_testing.bench.manual import ManualPower
from asl_testing.testing import verify
from projects.example_project.channels import MyChannels
from projects.example_project.dut import MyDut
from projects.example_project.header import ProjectBase

ROOT = Path(__file__).resolve().parents[1]


class QuickDut(MyDut):
    max_time = {"BOOTING": 0.05}


def bench_of(dut="projects.example_project.dut:MyDut", power=True) -> Bench:
    st = Station.load(ROOT / "stations" / "sim.toml")
    st.dut = dut
    if not power:
        st.power_settings = None
    st.power_settings = st.power_settings and {**st.power_settings, "off_time": 0.05}
    return Bench(st, MyChannels, [ProjectBase])


class DutTests(unittest.TestCase):
    def setUp(self):
        ProjectBase.clear_registry()
        verify.take_soft_failures()
        self.bench = bench_of()
        self.bench.open()
        self.addCleanup(self.bench.close)
        self.dut = self.bench.dut

    def states(self):
        return [after for _, _, after in self.dut.history]

    def test_off_until_the_power_is_on_then_ready(self):
        self.dut.ensure()
        self.assertEqual(self.states(), ["OFF", "BOOTING", "PBIT", "OPERATIONAL"])
        self.assertGreater(self.dut.time_in("BOOTING"), 0.1)
        self.dut.ensure()                                       # already there: nothing happens
        self.assertEqual(len(self.dut.history), 4)

    def test_lost_when_the_heartbeat_stops_and_ensure_restarts(self):
        self.dut.ensure()
        self.bench.power.off()                                  # not through the DUT: it sees the beats stop
        self.assertTrue(self.dut.wait_state("LOST", 1.0))
        self.dut.ensure()
        self.assertEqual(self.states()[-5:], ["LOST", "OFF", "BOOTING", "PBIT", "OPERATIONAL"])

    def test_request_reached_and_not_reached(self):
        self.dut.ensure()
        self.bench.begin_test()
        self.dut.request("IBIT", timeout=1.0)
        self.bench.node("device").scenario = "ignore_ibit"
        self.dut.wait_state("OPERATIONAL", 1.0)
        self.dut.request("IBIT", timeout=0.3, reached=False)
        self.bench.end_test()
        with self.assertRaisesRegex(AssertionError, "dut IBIT"):
            self.bench.node("device").scenario = "ignore_ibit"
            self.dut.request("IBIT", timeout=0.3)
        with self.assertRaisesRegex(ValueError, "go_PBIT"):
            self.dut.request("PBIT")

    def test_forbidden_transition_fails_the_test_and_can_be_expected(self):
        self.dut.ensure()
        self.bench.begin_test()
        self.dut.state = "BOOTING"                              # OPERATIONAL -> BOOTING is not in the table
        with self.assertRaisesRegex(AssertionError, "dut/transition: OPERATIONAL -> BOOTING"):
            self.bench.end_test()
        self.dut.ensure()
        self.bench.begin_test()
        self.bench.rules.expect_violation("dut/transition", count=1)
        self.dut.state = "BOOTING"
        self.bench.end_test()                                   # expected: passes

    def test_too_long_in_a_state(self):
        self.bench.close()
        ProjectBase.clear_registry()
        self.bench = bench_of("tests.test_dut:QuickDut")         # BOOTING may last 0.05 s; it lasts 0.2 s
        with self.bench:
            self.bench.begin_test()
            self.bench.dut.ensure()
            with self.assertRaisesRegex(AssertionError, "dut/time: BOOTING .* > 0.05 s"):
                self.bench.end_test()

    def test_hooks(self):
        seen = []
        self.dut.on_enter_OPERATIONAL = lambda before: seen.append(("enter", before))
        self.dut.on_exit_PBIT = lambda after: seen.append(("exit", after))
        self.dut.ensure()
        end = time.monotonic() + 1
        while len(seen) < 2 and time.monotonic() < end:     # the hooks run in the thread that saw the state
            time.sleep(0.002)
        self.assertEqual(seen, [("exit", "OPERATIONAL"), ("enter", "PBIT")])

    def test_ready_is_known_when_ensure_returns(self):
        self.dut.ensure()
        written = self.dut.last_boot
        written.ready = None
        self.dut._state = "PBIT"
        with self.dut._cond:                                # nobody goes on before the boot record is complete
            t = threading.Thread(target=setattr, args=(self.dut, "state", "OPERATIONAL"))
            t.start()
            self.assertTrue(self.dut._cond.wait_for(lambda: self.dut._state == "OPERATIONAL", 1))
            self.assertIsNotNone(written.to_ready)
        t.join()

    def test_fault_and_recovery(self):
        self.dut.ensure()
        self.bench.node("device").fault()
        self.assertTrue(self.dut.wait_state("FAULT", 1.0))
        self.dut.ensure()
        self.assertEqual(self.dut.state, "OPERATIONAL")


class DutWithoutPowerTests(unittest.TestCase):
    """No [power]: bench.power is ManualPower, the operator is asked (manual.use gives the answers here)."""

    def setUp(self):
        self.questions = []
        self.answer = True
        manual.use(lambda q: self.questions.append(q) or self.answer)
        self.addCleanup(manual.use, None)

    def test_operator_switches_the_device_on(self):
        ProjectBase.clear_registry()
        with bench_of(power=False) as bench:
            self.assertIsInstance(bench.power, ManualPower)
            bench.dut.ensure()
            self.assertEqual(bench.dut.state, "OPERATIONAL")
            self.assertIn("ON", self.questions[0])
            self.assertLess(bench.dut.last_boot.to_ready, 1.0)
            with self.assertRaises(NotImplementedError):
                bench.power.set(voltage=28)

    def test_operator_says_no(self):
        ProjectBase.clear_registry()
        self.answer = False
        with bench_of(power=False) as bench:
            with self.assertRaisesRegex(AssertionError, "manual step: .* -> no"):
                bench.dut.ensure()

    def test_no_response(self):
        ProjectBase.clear_registry()
        with bench_of(power=False) as bench:
            bench.node("device").scenario = "silent"
            bench.dut.boot_timeout = 0.2
            with self.assertRaisesRegex(DutNotReady, "state NO_RESPONSE"):
                bench.dut.ensure(timeout=0.5)

    def test_no_dut_section(self):
        ProjectBase.clear_registry()
        bench = bench_of(dut=None)
        self.assertIsNone(bench.dut)
        self.assertFalse([r for r in bench.rules.all if r.group == "dut"])


if __name__ == "__main__":
    unittest.main()
