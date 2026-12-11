"""Scopes of what a test sets up: test (default), suite (test group), run; scoped preconditions, power_on,
powerup once per suite."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing import Direction, EthernetConfig, FakeHttpComAdapter, MessageReceived, Timing, marks
from asl_testing.dut import State
from asl_testing.marks import PreconditionFailed, precondition
from asl_testing.power import PsuPower, SwitchPower
from asl_testing.preconditions import dut_state, power_on
from asl_testing.psu.sim import SimPsu
from asl_testing.rules import Rule
from benches.demo import DemoBench
from projects.example_project.channels import MyChannels
from projects.example_project.messages import motor_cmd
from tests.settings import DEST, SRC
from tests.test_adapter import ConfiguredChannels


class SuiteA:
    pass


class SuiteB:
    pass


class PsuBench(DemoBench):
    def create_power(self):
        return PsuPower(SimPsu(), outputs=[1], defaults={1: {"voltage": 28.0}})


class AdapterKeepTests(unittest.TestCase):
    def test_filter_and_config_of_a_block_stay_after_the_test_until_undo(self):
        httpcom = FakeHttpComAdapter(channels=[ConfiguredChannels.DIAG, ConfiguredChannels.CONTROL],
                                     configs={ConfiguredChannels.DIAG: EthernetConfig(buffersize=2000)}, manual=True)
        httpcom.open(sink=None)
        self.addCleanup(httpcom.close)
        httpcom.begin_test()
        token = httpcom.keep_begin()
        httpcom.set_filter(ConfiguredChannels.CONTROL, [[(4, 1)]])
        httpcom.set_config(ConfiguredChannels.DIAG, buffersize=50)
        saved = httpcom.keep_since(token)
        httpcom.set_filter(ConfiguredChannels.DIAG, [[(8, 7)]])            # the test's own: goes back
        httpcom.end_test()
        self.assertEqual(httpcom.get_filter(ConfiguredChannels.CONTROL), ("INCLUSIVE", [[(4, 1)]]))
        self.assertEqual(httpcom.get_filter(ConfiguredChannels.DIAG), ("NONE", []))
        self.assertEqual(httpcom.written[("ethernet", 1)]["buffersize"], 50)
        httpcom.undo_kept(saved)                                             # the suite ended
        self.assertEqual(httpcom.get_filter(ConfiguredChannels.CONTROL), ("NONE", []))
        self.assertEqual(httpcom.written[("ethernet", 1)]["buffersize"], 2000)


class BenchScopeTests(unittest.TestCase):
    def setUp(self):
        self.bench = PsuBench().open()
        self.addCleanup(self.bench.close)

    def make_in_block(self, block):
        bench = self.bench
        seen = []
        send = motor_cmd(SRC, DEST, 0x36, direction=Direction.TX, tx=Timing(0.02))
        rule = Rule("suite_rule")
        with block():
            sub = bench.comm.subscribe(MessageReceived, seen.append)
            bench.comm.start(send)
            bench.rules.add(rule)
            bench.node("motor").scenario = "no_answer"
            bench.adapter.set_filter(MyChannels.CONTROL, [[(4, 1)]])
            bench.power.set(voltage=12.0)
        return sub, send, rule

    def there(self, sub, send, rule) -> dict:
        bench = self.bench
        return {"sub": sub in bench.comm.bus.subscribers(), "send": bench.comm.tx.is_running(send),
                "registered": send._registered, "rule": any(r is rule for r in bench.rules.defaults),
                "scenario": bench.node("motor").scenario,
                "filter": bench.adapter.get_filter(MyChannels.CONTROL)[0],
                "voltage": bench.power.values[1]["voltage"]}

    def test_a_suite_block_stays_for_the_suite_and_goes_after_it(self):
        bench = self.bench
        bench.reset(suite=SuiteA)
        made = self.make_in_block(bench.for_suite)
        kept = {"sub": True, "send": True, "registered": True, "rule": True, "scenario": "no_answer",
                "filter": "INCLUSIVE", "voltage": 12.0}
        bench.end_test()
        self.assertEqual(self.there(*made), kept)
        self.assertEqual(bench.end_problems, [])
        bench.reset(suite=SuiteA)                                           # next test of the same group
        self.assertEqual(self.there(*made), kept)
        bench.node("motor").scenario = "wrong_speed"                        # the test's own change goes back
        bench.end_test()
        self.assertEqual(bench.node("motor").scenario, "no_answer")
        bench.reset(suite=SuiteB)                                           # another group: all goes back
        self.assertEqual(self.there(*made), {"sub": False, "send": False, "registered": False, "rule": False,
                                             "scenario": "normal", "filter": "NONE", "voltage": 28.0})
        self.assertEqual(bench.end_problems, [])

    def test_a_run_block_stays_over_suites(self):
        bench = self.bench
        bench.reset(suite=SuiteA)
        made = self.make_in_block(bench.for_run)
        bench.reset(suite=SuiteB)
        self.assertEqual(self.there(*made), {"sub": True, "send": True, "registered": True, "rule": True,
                                             "scenario": "no_answer", "filter": "INCLUSIVE", "voltage": 12.0})

    def test_without_a_block_the_test_takes_it_back(self):
        bench = self.bench
        bench.reset(suite=SuiteA)
        made = self.make_in_block(lambda: _Nothing())
        bench.reset(suite=SuiteA)
        self.assertEqual(self.there(*made), {"sub": False, "send": False, "registered": False, "rule": False,
                                             "scenario": "normal", "filter": "NONE", "voltage": 28.0})

    def test_a_suite_precondition_runs_once_per_group_and_again_after_a_failure(self):
        bench = self.bench
        calls = []

        def set_filter(b):
            calls.append(b.suite)
            b.adapter.set_filter(MyChannels.CONTROL, [[(4, 1)]])

        def test():
            pass
        precondition(set_filter, scope="suite")(test)
        for suite in (SuiteA, SuiteA, SuiteB):
            bench.reset(suite=suite)
            marks.apply(bench, test)
            bench.end_test()
            self.assertEqual(bench.adapter.get_filter(MyChannels.CONTROL)[0], "INCLUSIVE")
        self.assertEqual(calls, [SuiteA, SuiteB])

        answers = [False, True]

        def flaky(b):
            return answers.pop(0)

        def test2():
            pass
        precondition(flaky, scope="suite")(test2)
        bench.reset(suite=SuiteA)
        with self.assertRaises(PreconditionFailed):
            marks.apply(bench, test2)
        bench.reset(suite=SuiteA)
        marks.apply(bench, test2)                                           # runs again, now fine
        self.assertEqual(answers, [])
        with self.assertRaises(ValueError):
            precondition(flaky, scope="class")

    def test_close_ends_the_suite(self):
        bench = self.bench
        bench.reset(suite=SuiteA)
        with bench.for_suite():
            bench.adapter.set_filter(MyChannels.CONTROL, [[(4, 1)]])
        adapter = bench.adapter
        bench.close()
        self.assertEqual(adapter.filters[("serials", 0)], ("NONE", []))      # taken back on the hardware


class PowerOnTests(unittest.TestCase):
    def test_power_on_never_switches_off(self):
        calls = []
        power = SwitchPower(calls.append)
        self.assertTrue(power.ensure_on())
        self.assertFalse(power.ensure_on())
        self.assertEqual(calls, [True])

        psu = SimPsu()
        psu.output(True, 1)
        self.assertFalse(PsuPower(psu, outputs=[1]).ensure_on())            # the supply says it is on

    def test_power_on_and_dut_state_with_a_dut(self):
        bench = DemoBench().open()
        self.addCleanup(bench.close)
        bench.reset()
        self.assertIs(bench.dut.state, State.OFF)
        power_on(bench)
        dut_state(State.OPERATIONAL)(bench)
        self.assertIs(bench.dut.state, State.OPERATIONAL)
        power_on(bench)                                                     # on: nothing happens
        bench.end_test()
        bench.reset()
        self.assertIs(bench.dut.state, State.OPERATIONAL)                   # the state is never taken back

    def test_powerup_powers_off_once_per_suite(self):
        bench = DemoBench().open()
        self.addCleanup(bench.close)
        offs = []
        bench.dut.power_off = lambda: offs.append(1)
        for suite in (SuiteA, SuiteA, SuiteB):
            bench.dut.enter_phase("powerup", suite=suite)
        bench.dut.enter_phase("powerup")                                    # no suite: every time
        self.assertEqual(len(offs), 3)


SAMPLE = """
import unittest
import pytest
from asl_testing import BenchTestCase, precondition, spec
from asl_testing.dut import State
from asl_testing.preconditions import power_on
from projects.example_project.channels import MyChannels

CALLS = []


def control_filter(bench):
    CALLS.append(1)
    bench.adapter.set_filter(MyChannels.CONTROL, [[(4, 1)]])


@precondition(control_filter, scope="suite")
class TestGroup:
    suite = "DEV.Filters"

    @spec(title="first", description="d", requirements=["SRS-1"])
    def test_tc001_first(self, bench):
        assert bench.adapter.get_filter(MyChannels.CONTROL)[0] == "INCLUSIVE"

    def test_second(self, bench):
        assert bench.adapter.get_filter(MyChannels.CONTROL)[0] == "INCLUSIVE"
        assert len(CALLS) == 1


def test_other_group(bench):
    assert bench.adapter.get_filter(MyChannels.CONTROL)[0] == "NONE"


class TestUnittestGroup(BenchTestCase):
    @precondition(power_on)
    def test_power(self):
        assert self.dut.state is not State.OFF

    def test_power_stays(self):
        assert self.dut.state is not State.OFF
"""


class PytestScopeTests(unittest.TestCase):
    def test_suite_precondition_under_pytest_and_unittest(self):
        import json, os, subprocess, sys, tempfile
        from pathlib import Path
        from tests.test_pytest_plugin import INI, ROOT
        folder = Path(tempfile.mkdtemp())
        (folder / "pytest.ini").write_text(INI, encoding="utf-8")
        (folder / "test_scope_sample.py").write_text(SAMPLE, encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        env.pop("ASL_BENCH", None)
        out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=folder, env=env,
                             capture_output=True, text=True, timeout=60).stdout
        data = json.loads(next((folder / "results").glob("*/report.json")).read_text(encoding="utf-8"))
        outcomes = {t["id"].split("::")[-1]: t["outcome"] for t in data["tests"]}
        self.assertEqual(set(outcomes.values()), {"passed"}, out)
        self.assertEqual(len(outcomes), 5, out)
        first = next(t for t in data["tests"] if t["id"].endswith("test_tc001_first"))
        self.assertEqual(first["spec"]["suite"], "DEV.Filters")


class _Nothing:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


if __name__ == "__main__":
    unittest.main()
