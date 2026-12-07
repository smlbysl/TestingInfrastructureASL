"""Simulation bench: the example project on FakeUtsAdapter (no hardware), with a simulated device as DUT."""

__author__ = "İsmail Baysal"

from asl_testing import Bench, FakeUtsAdapter
from projects.example_project.channels import MyChannels
from projects.example_project.dut import ExampleDut
from projects.example_project.header import ProjectBase
from projects.example_project.sim_device import SimDevice


class SimBench(Bench):
    name = "sim"
    projects = [ProjectBase]

    def adapters(self):
        return {"uts": FakeUtsAdapter(channels=MyChannels)}

    def create_dut(self):
        self.device = SimDevice(self.adapter)
        self.keep(self.device.attach(self.comm))
        return ExampleDut(self)

    def power(self, on: bool) -> None:
        self.device.power(on)

    def close(self) -> None:
        super().close()
        if getattr(self, "device", None) is not None:
            self.device.close()
            self.device = None

    def on_reset(self) -> None:
        """The fake UTS forgets what the previous test left: packets, sends, configs, filters."""
        self.adapter.reset()
