"""Variants: the station picks one, only its messages are made; @variant skips the tests of the others."""

__author__ = "İsmail Baysal"

import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from asl_testing import (Bench, BenchTestCase, Signals, Station, after_event, close_benches, event_def, precondition,
                         precondition_def, variant)
from asl_testing.ui.station_edit import check_data
from projects.variant_example.channels import Channels
from projects.variant_example.header import Bus1553, ProjectBase
from projects.variant_example.icd.variant_a.messages import status_a
from projects.variant_example.icd.variant_b.messages import status_b1
from projects.variant_example.variants import VARIANTS

ROOT = Path(__file__).resolve().parents[1]
STATIONS = ROOT / "projects" / "variant_example" / "stations"
PROJECTS = [ProjectBase, Bus1553]
CALLS = []


@precondition_def("v.count")
def _count(bench):
    CALLS.append("precondition")


@event_def("v.event")
def _event(bench):
    CALLS.append("event")


def make(name="sim_a", **kw):
    return Bench(STATIONS / f"{name}.toml", Channels, PROJECTS, **{"variants": VARIANTS, **kw})


def registered():
    return [m for p in PROJECTS for reg in p.families() for m in reg.all]


class SelectionTests(unittest.TestCase):
    def setUp(self):
        for p in PROJECTS:
            p.clear_registry()

    def test_only_the_messages_of_the_station_variant(self):
        for name, letter, cls, count in (("sim_a", "A", status_a, 2), ("sim_b", "B", status_b1, 3)):
            with self.subTest(name), self.assertNoLogs("asl_testing", logging.ERROR):
                with make(name) as bench:
                    self.assertEqual((bench.variant, bench.signals.variant), (letter, letter))
                    self.assertIsInstance(bench.signals.status, cls)
                    self.assertEqual(len(registered()), count)
                    time.sleep(0.05)                    # the watchdog: no channel without a line
                self.assertEqual(registered(), [])      # the next bench may be of the other variant

    def test_open_again(self):
        bench = make()
        for _ in range(2):
            with bench:
                self.assertEqual(len(registered()), 2)

    def test_a_later_object_like_it_stays(self):
        with make() as bench:
            mine = status_a(2, 1, 0x50)                 # replaces bench.signals.status in the registry
            self.assertIsNot(mine, bench.signals.status)
        self.assertEqual([m is mine for m in registered()], [True])

    def test_without_variants_nothing_changes(self):
        station = Station.from_dict({"interfaces": {"rs422.p1": {"via": "sim", "protocol": "rs422", "interface": 1}}})
        with Bench(station, Channels, PROJECTS) as bench:
            self.assertIsNone(bench.variant)
            self.assertIsNone(bench.signals)

    def test_errors_name_what_is_wrong(self):
        lines = {"interfaces": {"rs422.p1": {"via": "sim", "protocol": "rs422", "interface": 1}}}
        cases = [({**lines, "variant": "C"}, VARIANTS, "unknown variant 'C'.*A, B"),
                 (lines, VARIANTS, "no variant.*A, B"),
                 ({**lines, "variant": "A"}, None, "variants=VARIANTS"),
                 ({**lines, "variant": "A"}, {"A": "nowhere:Nothing"}, "nowhere"),
                 ({**lines, "variant": "A"}, {"A": ProjectBase}, "not a Signals class")]
        for data, variants, text in cases:
            with self.subTest(text), self.assertRaisesRegex(ValueError, text):
                Bench(Station.from_dict(data), Channels, PROJECTS, variants=variants)
        with self.assertRaisesRegex(ValueError, "variant"):
            Station.from_dict({**lines, "variant": 1})

    def test_a_failed_build_leaves_nothing(self):
        class Broken(Signals):
            def build(self):
                self.status = status_a(2, 1, 0x50)
                raise RuntimeError("no")

        bench = make(variants={"A": Broken})
        with self.assertRaisesRegex(RuntimeError, "no"):
            bench.open()
        self.assertEqual(registered(), [])

    def test_the_project_of_the_variant_is_missing(self):
        bench = Bench(STATIONS / "sim_b.toml", Channels, [ProjectBase], variants=VARIANTS)
        with self.assertRaisesRegex(ValueError, "status_b1.*projects of the bench"):
            bench.open()

    def test_station_editor_keeps_the_line(self):
        data = {"variant": "B", "interfaces": {"mil1553.p1": {"via": "sim"}}}
        self.assertEqual(check_data(data), [])
        self.assertNotEqual(check_data({**data, "variant": 3}), [])


class MarkTests(unittest.TestCase):
    def setUp(self):
        CALLS.clear()
        self.bench = make("sim_b")
        self.bench.open()
        self.addCleanup(self.bench.close)

    def test_skipped_before_precondition_and_event(self):
        @variant("A")
        @precondition("v.count")
        def for_a(bench): ...

        @variant("A")
        @after_event("v.event")
        class ForA: ...

        with self.assertRaisesRegex(unittest.SkipTest, "variant B: the test is for A"):
            self.bench.begin_test(for_a)
        with self.assertRaises(unittest.SkipTest):
            self.bench.begin_suite(ForA)
        self.assertEqual(CALLS, [])
        with self.bench.suite(), self.bench.test():     # no scope is left open
            pass

    def test_runs_on_its_variants(self):
        @variant("A", "B")
        @precondition("v.count")
        def for_both(bench): ...

        with self.bench.test(for_both):
            pass
        self.assertEqual(CALLS, ["precondition"])

    def test_class_and_method_must_both_fit(self):
        @variant("B")
        class T(unittest.TestCase):
            def test_b(self): ...

            @variant("A")
            def test_a(self): ...

        with self.bench.test(T("test_b")):
            pass
        with self.assertRaises(unittest.SkipTest):
            self.bench.begin_test(T("test_a"))

    def test_wrong_name_is_an_error(self):
        @variant("X")
        def typo(bench): ...

        with self.assertRaisesRegex(ValueError, "'X'.*A, B"):
            self.bench.begin_test(typo)
        with self.assertRaises(TypeError):
            variant()


class UnittestCaseTests(unittest.TestCase):
    def test_bench_test_case(self):
        ran = []

        class Common(BenchTestCase):
            station, channels, projects, variants = STATIONS / "sim_b.toml", Channels, PROJECTS, VARIANTS

            def test_common(self):
                ran.append(self.bench.variant)

            @variant("A")
            def test_only_a(self):
                ran.append("wrong")

        @variant("A")
        class OnlyA(Common):
            pass

        self.addCleanup(close_benches)
        result = unittest.TestResult()
        unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (Common, OnlyA)).run(result)
        self.assertEqual((ran, result.errors, result.failures), (["B"], [], []))
        self.assertEqual(len(result.skipped), 2)        # the method; the class as a whole


class ExampleTests(unittest.TestCase):
    def test_the_example_on_both_desks(self):
        """projects/variant_example with pytest: the same tests, those of the other variant SKIPPED."""
        runs = {}
        for name in ("sim_a", "sim_b"):
            env = {**os.environ, "ASL_STATION": str(STATIONS / f"{name}.toml")}
            with tempfile.TemporaryDirectory() as tmp:
                runs[name] = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", f"--basetemp={tmp}/t",
                     "projects/variant_example/tests"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        for name, run in runs.items():
            with self.subTest(name):
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertTrue(re.search(r"3 passed, 1 skipped", run.stdout), run.stdout)
        self.assertIn("variant A: the test is for B", runs["sim_a"].stdout)
        self.assertIn("variant B: the test is for A", runs["sim_b"].stdout)


if __name__ == "__main__":
    unittest.main()
