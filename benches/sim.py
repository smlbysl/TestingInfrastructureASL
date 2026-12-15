"""Simulation bench: the example project on FakeHttpComAdapter (no hardware), with a simulated device as DUT.

Power: the simulated device (SwitchPower); operator: answers Yes at once (Manual.auto) so runs are unattended.
"""

__author__ = "İsmail Baysal"

from asl_testing import Bench, FakeHttpComAdapter
from asl_testing.bench.manual import Manual
from asl_testing.bench.power import SwitchPower
from projects.example_project.channels import MyChannels
from projects.example_project.dut import ExampleDut
from projects.example_project.header import ProjectBase
from projects.example_project.sim_device import SimDevice


class SimBench(Bench):
    name = "sim"
    projects = [ProjectBase]

    def create_adapters(self):
        if self.station is not None:                        # pytest --station=sim: stations/sim.toml (via sim)
            return super().create_adapters()
        return {"httpcom": FakeHttpComAdapter(channels=MyChannels)}

    def on_open(self):
        self.device = SimDevice(self.adapter)
        self.keep(self.device.attach(self.comm))

    def create_manual(self):
        return Manual.auto()

    def create_power(self):
        return SwitchPower(self.device.power)

    def create_dut(self):
        return ExampleDut(self)

    def close(self) -> None:
        super().close()
        if getattr(self, "device", None) is not None:
            self.device.close()
            self.device = None

    def on_reset(self) -> None:
        """The fake HttpCom forgets the packets and sends of the previous test (its configs and filters were taken
        back by end_test; the ones of a suite / run block stay)."""
        self.adapter.forget_traffic()
