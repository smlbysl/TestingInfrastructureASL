"""Base test classes of the infrastructure's own tests (the library's base: asl_testing.testcase.BenchTestCase).

CommTestCase      BenchTestCase on the bench of tests/settings (pytest --bench, ASL_BENCH, or settings.BENCH)
HardwareTestCase  same, but only runs when ASL_HARDWARE=1 is set; otherwise skipped
"""

__author__ = "İsmail Baysal"

import os
import threading
import unittest

from asl_testing import Comm
from asl_testing import bench as bench_module
from asl_testing.testcase import TIMEOUT, BenchTestCase
from asl_testing.bench import opened_bench, use_bench
from tests.settings import BENCH, BENCH_MODULES, PROJECTS, make_adapter

HARDWARE = os.environ.get("ASL_HARDWARE") == "1"


def shared_bench():
    """The bench of the run (shared with the pytest plugin): pytest --bench, ASL_BENCH, or settings.BENCH."""
    use_bench(BENCH, BENCH_MODULES, default=True)
    return bench_module.shared_bench()


def running_threads(prefix) -> list[str]:
    """Names of the running threads that start with prefix, without the threads of the shared bench
    (for tests that count the threads of their own Comm or adapter)."""
    bench = opened_bench()
    others = bench.threads if bench is not None else set()
    return sorted(t.name for t in threading.enumerate() if t.name.startswith(prefix) and t not in others)


def open_comm(adapter) -> Comm:
    """Clean registry, opened Comm on its own adapter (tests of the infrastructure that need a new Comm)."""
    for project in PROJECTS:
        project.clear_registry()
    comm = Comm(adapter, PROJECTS)
    comm.open()
    return comm


class CommTestCase(BenchTestCase):
    """BenchTestCase of the infrastructure's own tests: default bench from tests/settings."""

    @classmethod
    def open_bench(cls):
        return shared_bench()

    def own_comm(self, adapter=None) -> Comm:
        """A Comm of this test only (default adapter: settings.make_adapter()); closed at the end."""
        return super().own_comm(adapter if adapter is not None else make_adapter())


@unittest.skipUnless(HARDWARE, "hardware tests: set ASL_HARDWARE=1")
class HardwareTestCase(CommTestCase):
    """Base for tests that run against the real target. Skipped unless ASL_HARDWARE=1."""
