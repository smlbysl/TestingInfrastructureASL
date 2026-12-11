"""Bench'ler. Adaptörler, güç kaynağı ve operatör popup'ı istasyon dosyasından gelir (stations/*.toml);
DevBench yalnızca dosyanın veremediğini ekler: DUT, düğümler ve (sim istasyonunda) simüle DUT.

    pyproject.toml [tool.asl] bench = "dev.benches:DevBench"     her istasyonun bench'i
    pytest --station=full                                       unittest: ASL_STATION=full

Toml'suz, tamamen Python'da kurulan bench'ler: dev/hand_benches.py.
"""

from asl_testing import Bench, FakeHttpComAdapter, SwitchPower
from dev.dut import DevDut
from dev.nodes import ClockNode, SensorNode
from dev.sim_device import SimDut


class DevParts:
    """Her bench'te aynı olan parçalar: DUT, düğümler, donanım yokken simüle DUT."""
    device = None

    def nodes(self):
        return [SensorNode(self), ClockNode(self)]

    def create_dut(self):
        return DevDut(self)

    def on_open(self):
        if isinstance(self.adapter, FakeHttpComAdapter):        # donanım yok: DUT'u simüle et
            self.device = SimDut(self.adapter)
            self.keep(self.device.attach(self.comm))

    def create_power(self):
        if self.device is not None:                             # simüle DUT'un gücü
            return SwitchPower(self.device.power)
        return super().create_power()                           # [power] varsa güç kaynağı, yoksa operatör

    def on_reset(self):
        if self.device is not None:
            self.adapter.forget_traffic()                       # sahte HttpCom önceki testin paketlerini unutur

    def close(self):
        super().close()
        if self.device is not None:
            self.device.close()
            self.device = None


class DevBench(DevParts, Bench):
    name = "dev"
    station = "sim"                     # yalnızca varsayılan: --station / ASL_STATION başkasını seçer
