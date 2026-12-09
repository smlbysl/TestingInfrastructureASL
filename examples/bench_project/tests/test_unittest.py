"""unittest örnekleri: istasyonu ortam değişkeni seçer, test aynı.

    python -m unittest discover -s tests                         sim ([tool.asl] station)
    ASL_STATION=full python -m unittest discover -s tests        (Windows: set ASL_STATION=full)
    ASL_BENCH=hand-sim ASL_BENCHES=dev.hand_benches python -m unittest discover -s tests
"""

import unittest

from asl_testing.bench import shared_bench
from asl_testing.dut import State
from dev.messages import bus_poll, clock_ack, ctrl_command, ctrl_status, data_report, data_request


class DevTestCase(unittest.TestCase):
    """Bench koşu boyunca bir kez açılır; her test reset ile başlar, end_test ile biter."""

    @classmethod
    def setUpClass(cls):
        cls.bench = shared_bench()
        cls.comm = cls.bench.comm
        cls.dut = cls.bench.dut

    def setUp(self):
        self.bench.reset()
        self.addCleanup(self.bench.end_test)

    def operational(self):
        """Ön koşul: DUT çalışıyor (gerekirse güç verir)."""
        self.dut.ensure(State.OPERATIONAL)


class LineTests(DevTestCase):
    def test_ctrl(self):
        self.operational()
        status = ctrl_status()
        self.assertGreaterEqual(self.comm.wait_new(status, timeout=1.0), 1)
        cmd = ctrl_command(command=1)
        self.comm.send(cmd)
        self.assertEqual(self.comm.wait_sent(cmd, timeout=1.0), 1)

    def test_bus(self):
        self.operational()
        self.assertGreaterEqual(self.comm.wait_new(bus_poll(), timeout=2.0), 1)
        self.assertGreaterEqual(self.comm.wait_sent(self.bench.node("sensor").reply, timeout=1.0), 1)

    def test_data(self):
        self.operational()
        report = data_report()
        mark = report.rx_history.mark()
        self.comm.send(data_request(item=3))
        rec = self.comm.wait_for(report, lambda r: r.item == 3, timeout=1.0, after=mark)
        self.assertEqual(rec.snapshot().value, 3000)

    def test_mon(self):
        self.operational()
        self.assertGreaterEqual(self.comm.wait_new(clock_ack(), timeout=1.0), 1)


class DutAndNodeTests(DevTestCase):
    def test_power_cycle_and_ibit(self):
        self.dut.power_cycle()
        self.dut.wait_state(State.OPERATIONAL, timeout=2.0)
        self.assertTrue(self.dut.run_ibit(timeout=2.0).passed)

    def test_sensor_stuck(self):
        self.operational()
        sensor = self.bench.node("sensor")
        sensor.scenario = "stuck"                                   # test bitince "normal"
        sensor.reply.has_sent()
        self.assertGreaterEqual(self.comm.wait_sent(sensor.reply, timeout=2.0), 1)
        self.assertEqual(sensor.reply.value, sensor.stuck_value)    # mesaj nesnesi son gönderileni tutar


if __name__ == "__main__":
    unittest.main()
