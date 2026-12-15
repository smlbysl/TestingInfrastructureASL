"""Base test classes of the infrastructure's own tests (the library's base: asl_testing.testing.testcase.BenchTestCase).

CommTestCase      BenchTestCase on the bench of tests/settings (pytest --station, ASL_STATION, or settings.BENCH)
HardwareTestCase  same, but only runs when the station says hardware = true; otherwise skipped
"""

__author__ = "İsmail Baysal"

import os
import threading
import unittest

from asl_testing import Comm
from asl_testing import bench as bench_module
from asl_testing.testing.testcase import TIMEOUT, BenchTestCase
from asl_testing.bench import opened_bench, use_bench
from tests.settings import BENCH, BENCH_MODULES, PROJECTS, make_adapter


def shared_bench():
    """The bench of the run (shared with the pytest plugin): pytest --station, ASL_STATION, or settings.BENCH."""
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


class HardwareTestCase(CommTestCase):
    """Base for tests that run against the real target. Skipped unless hardware = true (station file)."""

    @classmethod
    def setUpClass(cls):
        from asl_testing.bench.run import run_station_file
        from asl_testing.station.settings import run_settings
        if not run_settings(run_station_file())["hardware"]:
            raise unittest.SkipTest("hardware tests: hardware = true in the station file")
        super().setUpClass()
