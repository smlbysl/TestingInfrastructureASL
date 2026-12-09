"""Bench: adaptörler istasyon dosyasından, Signals [tool.asl] signals'tan, variant istasyondan (variant = ...).
DevBench yalnızca DUT'u ve donanım yokken simüle DUT'u ekler.

    pytest --station=sim_b            unittest: ASL_STATION=sim_b
"""

from asl_testing import Bench, FakeHttpComAdapter, SwitchPower
from dev.dut import DevDut
from dev.sim_device import SimDut


class DevBench(Bench):
    name = "dev"
    station = "sim_a"                   # yalnızca varsayılan
    device = None

    def create_dut(self):
        return DevDut(self)

    def on_open(self):
        if isinstance(self.adapter, FakeHttpComAdapter):        # donanım yok: DUT'u simüle et
            self.device = SimDut(self)
            self.keep(self.device.attach(self.comm))

    def create_power(self):
        if self.device is not None:
            return SwitchPower(self.device.power)
        return super().create_power()                           # [power] varsa güç kaynağı, yoksa operatör

    def on_reset(self):
        if self.device is not None:
            self.device.reset()

    def close(self):
        super().close()
        if self.device is not None:
            self.device.close()
            self.device = None
