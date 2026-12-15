"""Package layout: the root keeps only the entry points; the old module paths still work (asl_testing/_compat.py)."""

import importlib
import unittest
from pathlib import Path

import asl_testing
from asl_testing._compat import MOVED

ROOT = Path(asl_testing.__file__).parent


class LayoutTests(unittest.TestCase):
    def test_root_keeps_only_the_entry_points(self):
        self.assertEqual(sorted(p.name for p in ROOT.glob("*.py")),
                         ["__init__.py", "_compat.py", "cli.py", "comm.py", "pytest_plugin.py"])

    def test_old_paths_are_the_same_modules(self):
        for old, new in MOVED.items():
            with self.subTest(old=old):
                self.assertIs(importlib.import_module(f"asl_testing.{old}"), importlib.import_module(new))

    def test_old_names_of_the_packages(self):
        from asl_testing.bench import Bench, shared_bench, use_bench          # was asl_testing/bench.py
        from asl_testing.report import RunReport                             # was asl_testing/report.py
        from asl_testing.rules import Counter                                 # through _compat
        self.assertIs(Bench, asl_testing.Bench)
        self.assertTrue(callable(shared_bench) and callable(use_bench) and RunReport and Counter)

    def test_report_template_is_in_the_package(self):
        from asl_testing.report.html import TEMPLATE
        self.assertTrue(TEMPLATE.is_file())


if __name__ == "__main__":
    unittest.main()
