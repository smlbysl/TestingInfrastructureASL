"""Simulation bench: the example project on FakeUtsAdapter (no hardware)."""

__author__ = "İsmail Baysal"

from asl_testing import Bench, FakeUtsAdapter
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class SimBench(Bench):
    name = "sim"
    projects = [ProjectBase]

    def adapters(self):
        return {"uts": FakeUtsAdapter(channels=MyChannels)}

    def on_reset(self) -> None:
        """The fake UTS forgets what the previous test left: packets, sends, configs, filters."""
        self.adapter.reset()
