"""Shared test settings: the bench (station) the tests run on, and the project under test.

BENCH / BENCH_MODULES: default bench of plain unittest runs (python -m unittest). pytest takes it from
pyproject.toml [tool.asl] station / benches; pytest --station and ASL_STATION override this default. make_adapter() is for the tests of
the infrastructure that build their own Comm.
The adapter reads the channels given with channels=; a channel not in it is not read.
"""

__author__ = "İsmail Baysal"

from asl_testing import FakeHttpComAdapter
from benches.sim import SimBench
from projects.example_project.channels import MyChannels

PROJECTS = SimBench.projects
BENCH = "sim"
BENCH_MODULES = ["benches.sim", "benches.lab1"]

SRC, DEST = 0x0001, 0x0002


def make_adapter():
    return FakeHttpComAdapter(channels=MyChannels)
