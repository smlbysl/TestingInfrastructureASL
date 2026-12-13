"""unittest örnekleri: pytest dosyasıyla aynı testler. İstasyonu ortam değişkeni seçer.

    python -m unittest discover -s tests -t .                       sim
    set ASL_STATION=lab1  &  python -m unittest discover -s tests -t .   (Windows cmd; PowerShell: $env:ASL_STATION="lab1")
    asl unittest discover -s tests -t .                             aynı koşu + rapor (results/<koşum>/)

pytest de bu sınıfları koşar (pytest tests/test_dev_unittest.py).
"""

import unittest

from asl_testing import BenchTestCase, Level, Technique, check, spec, step, verify
from dev.messages import DEVICE, HOST, data_report, data_request, mode_command, mode_status


class DevTestCase(BenchTestCase):
    """Kütüphanenin tabanı: bench bir kez açılır (ASL_STATION ya da [tool.asl] station), her test temiz başlar,
    kurallar / check'ler sonuca yazılır. self.bench, self.comm, self.adapter, self.power hazır."""


class ModeTests(DevTestCase):
    @spec(description="This test case verifies that; the DEV answers a mode command on RS-422 with its new "
                      "mode in the mode status message.",
          requirements=["SRS-201"], level=Level.HSI, technique=Technique.EP,
          preconditions=["DEV is powered", "RS-422 line is connected"])
    def test_tc001_mode_command(self):                           # kimlik: DEV_UNITTEST-TC001
        status = mode_status()
        with step("Test moduna geç", requirements=["SRS-201"]):
            cmd = mode_command(HOST, DEVICE, mode=1)
            self.comm.send(cmd)
            verify(what="Mode", msg=status, field="mode", expected=1, within=1.0, since=cmd)


class DataTests(DevTestCase):
    @spec(description="This test case verifies that; the DEV reports the value of a requested data item on "
                      "Ethernet within 1 s.",
          requirements=["SRS-210"], level=Level.HSI, technique=Technique.EP,
          preconditions=["DEV is powered", "Ethernet line is connected"])
    def test_tc002_data_on_ethernet(self):
        report = data_report()
        with step("Veri iste", requirements=["SRS-210"]):
            mark = report.rx_history.mark()
            self.comm.send(data_request(HOST, DEVICE, item=5))
            rec = self.comm.wait_for(report, lambda r: r.item == 5, timeout=1.0, after=mark)
            check(what="Report Arrived", expected=True, actual=rec is not None, fatal=True)
            check(what="Report Value", expected=5000, actual=rec.snapshot().value)


if __name__ == "__main__":
    unittest.main()
