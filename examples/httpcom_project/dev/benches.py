"""Bench: adaptörleri istasyon dosyası kurar (stations/*.toml). DevBench yalnızca dosyanın veremediğini ekler:
donanım yokken (sim istasyonu) cihazın yerine cevap veren SimDevice.

    pyproject.toml [tool.asl] bench = "dev.benches:DevBench"    her istasyonun bench'i
"""

from asl_testing import Bench, FakeHttpComAdapter
from asl_testing.bench.manual import Manual
from dev.sim_device import SimDevice


class DevBench(Bench):
    name = "dev"
    station = "sim"                     # yalnızca varsayılan: --station / ASL_STATION başkasını seçer
    device = None

    def on_open(self):
        if isinstance(self.adapter, FakeHttpComAdapter):            # sim: donanım yok, cihazı simüle et
            self.device = SimDevice(self.adapter)
            self.keep(self.device.attach(self.comm))

    def on_reset(self):
        if self.device is not None:
            self.adapter.forget_traffic()                           # önceki testin paketleri unutulur

    def create_manual(self):
        """Operatör soruları (güç kaynağı yoksa aç / kapa): sim'de hemen Evet, laboratuvarda popup / konsol."""
        return Manual.auto() if self.device is not None or self.station.name == "sim" else super().create_manual()
