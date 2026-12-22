"""The same tests on every variant; @variant marks the ones for some variants only."""

__author__ = "İsmail Baysal"

from asl_testing import variant, verify_equal, verify_less, verify_true


def test_boot_time(bench):
    bench.dut.restart()
    bench.dut.ensure()
    verify_less(bench.dut.last_boot.to_ready, bench.values.boot_time, "Boot time")


def test_mode_change(bench, signals):
    bench.dut.ensure()
    mark = bench.mark()
    signals.command.mode_req = 4
    bench.comm.send(signals.command)
    rec = bench.comm.wait_for(signals.status, lambda s: s.mode == 4, timeout=1.0, after=mark)
    verify_true(rec is not None, "Mode 4")
    verify_less(rec.snapshot().temp, bench.values.temp_max, "Temperature")


@variant("A", "C")
def test_serial_number(bench, signals):
    mark = bench.mark()
    bench.node("device").device_sends(signals.status, mode=2, serial=123)
    rec = bench.comm.wait_for(signals.status, lambda s: s.serial == 123, timeout=1.0, after=mark)
    verify_true(rec is not None, "Serial number")


@variant("B")
class TestHealth:
    def test_voltage(self, bench, signals):
        mark = bench.mark()
        bench.node("device").device_sends(signals.health, voltage=28)
        rec = bench.comm.wait_for(signals.health, lambda s: s.voltage > 0, timeout=1.0, after=mark)
        verify_equal(rec.snapshot().voltage, 28, "Voltage")
