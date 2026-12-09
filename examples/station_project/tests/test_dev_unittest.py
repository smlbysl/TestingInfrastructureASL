"""unittest örneği: istasyonu ortam değişkeni seçer, test aynıdır.

    python -m unittest discover -s tests                       sim ([tool.asl] station)
    ASL_STATION=lab2 python -m unittest discover -s tests      (Windows: set ASL_STATION=lab2)

Klasik bench ile: use_bench(ClassicLab2Bench) (aşağıdaki satırı açın) ya da ASL_BENCH=classic-lab2.
"""

import unittest

from asl_testing import Direction
from asl_testing.bench import shared_bench
from dev.project import DEVICE, HOST, command, status

# from asl_testing.bench import use_bench
# from dev.benches import ClassicLab2Bench
# use_bench(ClassicLab2Bench)


class DevTestCase(unittest.TestCase):
    """Her test temiz başlar: bench bir kez açılır (istasyon: ASL_STATION ya da [tool.asl] station)."""

    @classmethod
    def setUpClass(cls):
        cls.bench = shared_bench()
        cls.comm = cls.bench.comm

    def setUp(self):
        self.bench.reset()
        self.addCleanup(self.bench.end_test)

    def device_sends(self, msg):
        if not hasattr(self.bench.adapter, "inject"):
            self.skipTest("cihaz simülasyonu yok: ASL_STATION=sim")
        self.bench.adapter.inject(msg.channel, msg.pack())


class CommandTests(DevTestCase):
    def test_command_goes_out(self):
        cmd = command(HOST, DEVICE)
        cmd.command = 3
        self.comm.send(cmd)
        self.assertEqual(self.comm.wait_sent(cmd, timeout=1.0), 1)

    def test_status_arrives(self):
        answer = status()
        answer.has_new()
        sent = status(direction=Direction.TX)
        sent.mode = 2
        self.device_sends(sent)
        self.assertEqual(self.comm.wait_new(answer, timeout=1.0), 1)
        self.assertEqual(answer.mode, 2)


class PowerTests(DevTestCase):
    def test_change_voltage_for_this_test(self):
        if not hasattr(self.bench.power, "set"):
            self.skipTest("istasyonda güç kaynağı yok ([power])")
        self.bench.power.on()
        self.bench.power.set(voltage=18.0, current=1.0, output=1)
        self.assertEqual(self.bench.power.measure(1)[1].voltage, 18.0)
        # test bitince (end_test) çıkış 1 yeniden dosyadaki değerlere döner


if __name__ == "__main__":
    unittest.main()
