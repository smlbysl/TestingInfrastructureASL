"""Variants: the station picks one, only its messages are made; @variant skips the tests of the others."""

__author__ = "İsmail Baysal"

import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from ctypes import c_uint16
from pathlib import Path

from asl_testing import (BaseMessageStructure, Bench, BenchTestCase, Range, Signature, Signals, Station, Variant, after_event, close_benches, event_def, precondition,
                         precondition_def, variant)
from asl_testing.bench.variants import select_variant
from asl_testing.ui.station_edit import check_data
from projects.variant_example.channels import Channels
from projects.variant_example.header import ProjectBase
from projects.variant_example.icd.signals import DeviceSignals
from projects.variant_example.icd.variant_a.messages import status_a
from projects.variant_example.icd.variant_b.messages import status_b
from projects.variant_example.variants import VARIANTS

ROOT = Path(__file__).resolve().parents[1]
STATIONS = ROOT / "projects" / "variant_example" / "stations"
PROJECTS = [ProjectBase]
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
        for name, letter, cls, count in (("sim_a", "A", status_a, 2), ("sim_b", "B", status_b, 4), ("sim_c", "C", status_a, 2)):
            with self.subTest(name), self.assertNoLogs("asl_testing", logging.ERROR):
                with make(name) as bench:
                    self.assertEqual((bench.variant, bench.signals.variant), (letter, letter))
                    self.assertIsInstance(bench.signals.status.messages[0], cls)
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
            self.assertIsNot(mine, bench.signals.status.messages[0])
        self.assertEqual([m is mine for m in registered()], [True])

    def test_without_variants_nothing_changes(self):
        station = Station.from_dict({"interfaces": {"rs422.p1": {"via": "sim", "protocol": "rs422", "interface": 1}}})
        with Bench(station, Channels, PROJECTS) as bench:
            self.assertIsNone(bench.variant)
            self.assertIsNone(bench.signals)

    def test_errors_name_what_is_wrong(self):
        lines = {"interfaces": {"rs422.p1": {"via": "sim", "protocol": "rs422", "interface": 1}}}
        cases = [({**lines, "variant": "X"}, VARIANTS, "unknown variant 'X'.*A, B, C"),
                 (lines, VARIANTS, "no variant.*A, B, C"),
                 ({**lines, "variant": "A"}, None, "variants=VARIANTS"),
                 ({**lines, "variant": "A"}, {"A": Variant(signals="nowhere:Nothing")}, "nowhere"),
                 ({**lines, "variant": "A"}, {"A": Variant(signals=ProjectBase)}, "not a Signals class"),
                 ({**lines, "variant": "A"}, {"A": Variant(dut=ProjectBase)}, "not a Dut class"),
                 ({**lines, "variant": "A"}, {"A": "lib.icd:SignalsA"}, r"Variant\(...\) expected")]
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

        bench = make(variants={"A": Variant(signals=Broken)})
        with self.assertRaisesRegex(RuntimeError, "no"):
            bench.open()
        self.assertEqual(registered(), [])

    def test_every_declared_name_is_set(self):
        class Forgot(DeviceSignals):
            def build(self):
                self.status = status_a(2, 1, 0x50)

        bench = make(variants={"A": Variant(signals=Forgot)})
        with self.assertRaisesRegex(ValueError, "(?s)health is not set.*command is not set"):
            bench.open()
        self.assertEqual(registered(), [])

    def test_the_project_of_the_variant_is_missing(self):
        class Other(BaseMessageStructure, endian="little"):
            _fields_ = [("id", c_uint16)]
            _signature = Signature("id")

        bench = Bench(STATIONS / "sim_b.toml", Channels, [Other], variants=VARIANTS)
        with self.assertRaisesRegex(ValueError, "status_b.*projects of the bench"):
            bench.open()

    def test_station_editor_keeps_the_line(self):
        data = {"variant": "B", "interfaces": {"ethernet.p1": {"via": "sim"}}}
        self.assertEqual(check_data(data), [])
        self.assertNotEqual(check_data({**data, "variant": 3}), [])


class TableTests(unittest.TestCase):
    """Variant(signals, values, dut, rules, base)."""

    def test_the_bench_takes_values_dut_and_rules(self):
        kinds = {}
        for name in ("sim_a", "sim_b", "sim_c"):
            bench = make(name)
            kinds[name] = (bench.values.boot_time, bench.values.temp_max, type(bench.dut).__name__,
                           [r.msg for r in bench.rules.all if isinstance(r, Range)])
        self.assertEqual(kinds, {"sim_a": (0.5, 85, "MyDut", []), "sim_b": (1.0, 70, "DutB", ["health"]),
                                 "sim_c": (0.5, 95, "MyDut", [])})

    def test_the_rule_of_the_variant_fails_a_test(self):
        with make("sim_b") as bench:
            bench.begin_test()
            mark = bench.mark()
            bench.signals.health.play(voltage=99)
            self.assertIsNotNone(bench.signals.health.wait(voltage=99, after=mark))
            time.sleep(0.05)
            with self.assertRaisesRegex(AssertionError, "99"):
                bench.end_test()

    def test_station_check_of_the_ui(self):
        """[tool.asl] variants: a wrong dut of the chosen variant is a problem of the station check."""
        for dut, ok in (("projects.variant_example.dut:DutB", True), ("projects.variant_example.dut:Nothing", False)):
            with self.subTest(dut), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "pyproject.toml").write_text('[tool.asl]\nchannels = "projects.variant_example.channels:Channels"\n'
                                                     'variants = "own_table:VARIANTS"\n')
                (root / "own_table.py").write_text("from asl_testing import Variant\n"
                                                   f"VARIANTS = {{'B': Variant(dut={dut!r})}}\n")
                run = subprocess.run([sys.executable, "-m", "asl_testing.ui.validate", "--root", tmp,
                                      str(STATIONS / "sim_b.toml")], cwd=ROOT, capture_output=True, text=True,
                                     env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=60)
                self.assertEqual(json.loads(run.stdout)["ok"], ok, run.stdout + run.stderr)

    def test_base(self):
        table = {"A": Variant(signals="m:A", values={"x": 1, "y": 2}, rules=["a"]),
                 "B": Variant(base="A", values={"y": 3}, rules=[]),
                 "C": Variant(base="B", signals="m:C")}
        c = select_variant("C", table)
        self.assertEqual((c.signals, c.values, c.rules), ("m:C", {"x": 1, "y": 3}, []))
        self.assertEqual(table["A"].values, {"x": 1, "y": 2})

    def test_only_a_limit_differs_no_signals(self):
        table = {"A": Variant(values={"x": 1}), "B": Variant(values={"x": 2})}
        station = Station.from_dict({"variant": "B", "interfaces": {"rs422.p1": {"via": "sim", "protocol": "rs422",
                                                                                 "interface": 1}}})
        with Bench(station, Channels, PROJECTS, variants=table) as bench:
            self.assertIsNone(bench.signals)
            self.assertEqual(bench.values.x, 2)

    def test_mistakes_in_the_table(self):
        cases = [({"A": Variant(values={"x": 1}), "B": Variant(values={"y": 1})}, "missing in A: y; B: x"),
                 ({"A": Variant(base="Z")}, "base 'Z' is not in the table"),
                 ({"A": Variant(base="B"), "B": Variant(base="A")}, "circle.*A -> B -> A")]
        for table, text in cases:
            with self.subTest(text), self.assertRaisesRegex(ValueError, text):
                select_variant("A", table)
        for name in ("two words", "class", "_x", 1):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "bench.values"):
                Variant(values={name: 1})

    def test_values_are_read_only_and_name_what_is_there(self):
        values = make("sim_b").values
        with self.assertRaisesRegex(AttributeError, "variant B has no value 'boot'.*boot_time, temp_max"):
            values.boot
        with self.assertRaisesRegex(AttributeError, "read only"):
            values.temp_max = 1

    def test_only_the_chosen_one_is_imported(self):
        table = {"A": Variant(), "B": Variant(signals="nowhere:S", dut="nowhere:D", rules="nowhere:r")}
        self.assertEqual(make("sim_a", variants=table).variant, "A")
        with self.assertRaisesRegex(ValueError, "nowhere"):
            make("sim_b", variants=table)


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

    def test_has(self):
        @variant(has="status.temp")
        def everywhere(bench): ...

        @variant(has="status.serial")
        def not_in_b(bench): ...

        @variant("B", has="health")
        def b_with_health(bench): ...

        @variant("A", has="health")
        def a_with_health(bench): ...

        for fn in (everywhere, b_with_health):
            with self.bench.test(fn):
                pass
        for fn in (not_in_b, a_with_health):
            with self.subTest(fn.__name__), self.assertRaises(unittest.SkipTest):
                self.bench.begin_test(fn)

    def test_has_with_a_wrong_signal_is_an_error(self):
        for path, text in (("statu.serial", "no 'statu'"), ("status.seriall", "no 'seriall'"), ("command.x", "no 'x'")):
            @variant(has=path)
            def typo(bench): ...

            with self.subTest(path), self.assertRaisesRegex(ValueError, text):
                self.bench.begin_test(typo)

    def test_one_mark_only(self):
        with self.assertRaisesRegex(TypeError, "one @variant"):
            @variant("A")
            @variant(has="health")
            def twice(bench): ...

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
    def test_the_example_on_every_desk(self):
        """projects/variant_example with pytest: the same tests, those of other variants SKIPPED."""
        runs = {}
        for name in ("sim_a", "sim_b", "sim_c"):
            env = {**os.environ, "ASL_STATION": str(STATIONS / f"{name}.toml")}
            with tempfile.TemporaryDirectory() as tmp:
                runs[name] = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", f"--basetemp={tmp}/t",
                     "projects/variant_example/tests"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        for name, run in runs.items():
            with self.subTest(name):
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertTrue(re.search(r"6 passed, 1 skipped", run.stdout), run.stdout)
        self.assertIn("variant A: the test is for variants with health", runs["sim_a"].stdout)
        self.assertIn("variant B: the test is for variants with status.serial", runs["sim_b"].stdout)


if __name__ == "__main__":
    unittest.main()
