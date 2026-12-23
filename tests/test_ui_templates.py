"""asl-ui: the adapter filter command of the page's bench, and the empty node / variant templates."""

import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

from asl_testing import AdapterSet, FakeUtsAdapter
from asl_testing.ui import adapter_new, variant_new
from asl_testing.ui.adapter_new import AdapterSkeletonError
from asl_testing.ui.bench_worker import Worker
from asl_testing.ui.project import Project
from asl_testing.ui.scaffold import create, default_channels
from projects.example_project.lines import UTS_LINES

CONTROL = next(iter(UTS_LINES))


class FilterCommandTests(unittest.TestCase):
    def test_get_set_clear(self):
        adapters = AdapterSet([FakeUtsAdapter({CONTROL: UTS_LINES[CONTROL]})])
        marks = []
        worker = Worker.__new__(Worker)
        worker.bench = types.SimpleNamespace(adapters=adapters, marker=lambda *a: marks.append(a))
        worker.testing = False
        name = str(CONTROL)
        self.assertEqual(worker.handle("filter", {"channel": name})["kind"], "NONE")
        done = worker.handle("filter", {"channel": name, "op": "set", "kind": "inclusive", "groups": [[[0, 0x12], [1, 0x34]]]})
        self.assertEqual((done["kind"], done["groups"]), ("INCLUSIVE", [[[0, 0x12], [1, 0x34]]]))
        self.assertEqual(worker.handle("filter", {"channel": name, "op": "clear"})["kind"], "NONE")
        self.assertEqual([m[0] for m in marks], ["FILTER_SET", "FILTER_CLEAR"])
        with self.assertRaises(ValueError):
            worker.handle("filter", {"channel": name, "op": "set", "groups": [[]]})
        with self.assertRaises(ValueError):
            worker.handle("filter", {"channel": "nope"})


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def project(self, **kw) -> Project:
        create(self.tmp / "p", "p", default_channels(), **kw)
        return Project(self.tmp / "p")

    def imports(self, root: Path, *modules: str):
        sys.path.insert(0, str(root))
        self.addCleanup(sys.path.remove, str(root))
        for m in modules:
            for k in [k for k in sys.modules if k == "lib" or k.startswith("lib.")]:
                del sys.modules[k]
            __import__(m)

    def test_node_template(self):
        p = self.project()
        made = adapter_new.create_node(p, "MotorNode")
        self.assertEqual(made["spec"], "lib.project.motor_node:MotorNode")
        self.imports(p.root, "lib.project.motor_node")
        with self.assertRaises(AdapterSkeletonError):
            adapter_new.create_node(p, "MotorNode")
        with self.assertRaises(AdapterSkeletonError):
            adapter_new.create_node(p, "motor")

    def test_variant_rows(self):
        p = self.project(variants=["A", "B"])
        planned = variant_new.plan(p, "C")
        self.assertIn('+    "C": Variant(signals="lib.icd.variant_c:SignalsC",', planned["diff"])
        self.assertFalse((p.root / "lib/icd/variant_c").exists())          # a plan writes nothing
        variant_new.apply(p, "C", backup_dir=self.tmp / "bk")
        variant_new.apply(p, "D", "base", base="A")
        self.assertEqual(len(list((self.tmp / "bk").iterdir())), 1)
        self.imports(p.root, "lib.icd.variant_c")
        self.imports(p.root, "lib.project.variants")
        table = sys.modules["lib.project.variants"].VARIANTS
        self.assertEqual(list(table), ["A", "B", "C", "D"])
        for bad in (("C",), ("E", "base", "Z"), ("a b",)):
            with self.assertRaises(AdapterSkeletonError):
                variant_new.plan(p, *bad)

    def test_first_variant_of_a_project_without_variants(self):
        p = self.project()
        done = variant_new.apply(p, "A")
        self.assertTrue(done["new_table"])
        self.assertIn('variants = "lib.project.variants:VARIANTS"', (p.root / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(Project(p.root).settings["variants"], "lib.project.variants:VARIANTS")
        self.imports(p.root, "lib.project.variants")
        self.assertEqual(list(sys.modules["lib.project.variants"].VARIANTS), ["A"])


if __name__ == "__main__":
    unittest.main()
