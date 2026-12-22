"""The same tests on every variant, with the common names; @variant marks the ones for some variants only."""

__author__ = "İsmail Baysal"

import time

from asl_testing import variant, verify_equal, verify_less, verify_true


def test_boot_time(bench):
    bench.dut.restart()
    bench.dut.ensure()
    verify_less(bench.dut.last_boot.to_ready, bench.values.boot_time, "Boot time")


def test_modes_of_the_start(bench, signals):
    bench.dut.power_off()
    time.sleep(bench.power.off_time)
    mark = bench.mark()
    bench.dut.power_on()
    bench.dut.ensure()
    first = signals.status.history.first(mode=2, after=mark)            # when was mode 2 for the first time
    verify_true(first is not None, "Mode 2 seen")
    verify_equal(signals.status.history.changes("mode", after=mark), [0, 2], "Modes")


def test_mode_change(bench, signals):
    bench.dut.ensure()
    mark = bench.mark()
    verify_true(signals.command.send(mode_req=4, temp_limit=80.0), "Command sent")
    rec = signals.status.wait(mode=4, timeout=1.0, after=mark)
    verify_true(rec is not None, "Mode 4")
    verify_less(rec.snapshot().temp, bench.values.temp_max, "Temperature")


@variant(has="status.serial")
def test_serial_number(bench, signals):
    bench.dut.ensure()
    verify_equal(signals.status.serial, 123, "Serial number")


@variant(has="health")
class TestHealth:
    def test_voltage(self, bench, signals):
        bench.dut.ensure()
        rec = signals.health.wait(lambda s: s.voltage > 0, timeout=1.0)
        verify_equal(rec.snapshot().voltage, 28, "Voltage")
