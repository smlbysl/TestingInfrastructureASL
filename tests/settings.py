"""Shared test settings: the bench (station) the tests run on, and the project under test.

make_bench() returns the bench of the tests (benches/sim.py: the example project on FakeUtsAdapter); for the
real UTS return a bench whose adapters() gives RealUtsAdapter. make_adapter() is for the tests of the
infrastructure that build their own Comm.
The adapter reads the channels given with channels=; a channel not in it is not read.
"""

__author__ = "İsmail Baysal"

from asl_testing import FakeUtsAdapter
from benches.sim import SimBench
from projects.example_project.channels import MyChannels

PROJECTS = SimBench.projects

SRC, DEST = 0x0001, 0x0002


def make_bench():
    return SimBench()


def make_adapter():
    return FakeUtsAdapter(channels=MyChannels)
