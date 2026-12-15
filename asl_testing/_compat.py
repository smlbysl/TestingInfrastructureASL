"""Old module paths: the modules that were in the package root before the folders (2026-12-15).

    import asl_testing.dut            # is asl_testing.bench.dut (the same module object)
    from asl_testing.rules import Counter

Mock targets, isinstance and logging see the same module. New code uses the new paths (asl_testing/__init__.py).
"""

import importlib
import importlib.abc
import importlib.util
import sys

MOVED = {
    "bench_info": "asl_testing.report.bench_info",
    "checks": "asl_testing.testing.checks",
    "dut": "asl_testing.bench.dut",
    "html_report": "asl_testing.report.html",
    "live": "asl_testing.report.live",
    "manual": "asl_testing.bench.manual",
    "marks": "asl_testing.testing.marks",
    "node": "asl_testing.bench.node",
    "power": "asl_testing.bench.power",
    "preconditions": "asl_testing.testing.preconditions",
    "rules": "asl_testing.testing.rules",
    "run": "asl_testing.bench.run",
    "scope": "asl_testing.bench.scope",
    "settings": "asl_testing.station.settings",
    "spec": "asl_testing.testing.spec",
    "strict": "asl_testing.testing.strict",
    "testcase": "asl_testing.testing.testcase",
    "trace": "asl_testing.testing.trace",
    "unittest_report": "asl_testing.report.unittest_runner",
}
# asl_testing.report and asl_testing.bench are packages now: their old names are re-exported there.


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """asl_testing.<old> -> the module at its new path (imported once, registered under both names)."""

    def find_spec(self, fullname, path=None, target=None):
        head, _, name = fullname.rpartition(".")
        if head == "asl_testing" and name in MOVED:
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec):
        return importlib.import_module(MOVED[spec.name.rpartition(".")[2]])

    def exec_module(self, module):
        pass  # already executed at its new path


if not any(isinstance(f, _Alias) for f in sys.meta_path):
    sys.meta_path.append(_Alias())
