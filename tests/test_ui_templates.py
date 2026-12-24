"""asl-ui: the adapter filter command of the page's bench, and the empty node / variant templates."""

import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

from asl_testing import AdapterSet, FakeUtsAdapter
from asl_testing.ui import adapter_new, message_edit, variant_new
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

    def test_message_edit_and_add(self):
        p = self.project()
        rel = "lib/icd/messages.py"
        self.assertTrue(message_edit.read(p, rel, "example_status")["editable"])
        planned = message_edit.plan_edit(p, rel, "example_status",
                                         [{"name": "level", "type": "c_uint16"}, {"name": "flags", "type": "c_uint8 * 2"},
                                          {"name": "checksum", "type": "CRC16"}])
        self.assertEqual(planned["removed"], ["value"])
        used = {(u["file"], u["line"]) for u in planned["uses"]}
        self.assertIn(("test_cases/test_example.py", 17), used)          # value=7
        self.assertIn(("test_cases/test_example.py", 19), used)          # STATUS.value
        message_edit.apply(p, planned, planned["sha"], self.tmp / "bk")
        added = message_edit.plan_add(p, rel, "temp_msg", "Family1", [{"name": "temp", "type": "c_int16"},
                                                                     {"name": "checksum", "type": "CRC16"}], "Temperature",
                                      {"file": "lib/icd/instances.py", "name": "TEMP", "args": "0x0001, 0x0002, 0x0004"})
        with self.assertRaises(message_edit.MessageEditError):           # the preview is old now
            message_edit.apply(p, planned, planned["sha"], self.tmp / "bk")
        message_edit.apply(p, added, added["sha"], self.tmp / "bk", added["object"]["sha"])
        self.imports(p.root, "lib.icd.instances")
        mod = sys.modules["lib.icd.messages"]
        self.assertEqual([f[0] for f in mod.example_status._fields_], ["level", "flags", "checksum"])
        self.assertEqual(type(sys.modules["lib.icd.instances"].TEMP).__name__, "temp_msg")
        for bad in (("x", "Nope", [{"name": "a", "type": "c_uint8"}]), ("y", "Family1", [{"name": "a", "type": "foo"}]),
                    ("temp_msg", "Family1", [{"name": "a", "type": "c_uint8"}])):
            with self.assertRaises(message_edit.MessageEditError):
                message_edit.plan_add(p, rel, *bad)

    def test_message_with_its_own_code_is_read_only(self):
        p = self.project()
        path = p.root / "lib/icd/messages.py"
        path.write_text(path.read_text(encoding="utf-8") + '    _defaults = {"value": 1}\n', encoding="utf-8")
        info = message_edit.read(p, "lib/icd/messages.py", "example_status")
        self.assertFalse(info["editable"])
        with self.assertRaises(message_edit.MessageEditError):
            message_edit.plan_edit(p, "lib/icd/messages.py", "example_status", [{"name": "a", "type": "c_uint8"}])


if __name__ == "__main__":
    unittest.main()
