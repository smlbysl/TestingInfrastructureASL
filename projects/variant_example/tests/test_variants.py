"""The same tests on both variants; @variant marks the ones for a single variant."""

__author__ = "İsmail Baysal"

from asl_testing import variant, verify_equal, verify_true


def device_sends(bench, msg, **values) -> None:
    """Simulation only: a packet like msg arrives with these values, as if the device had sent it."""
    packet = msg.snapshot()
    for name, value in values.items():
        setattr(packet, name, value)
    bench.adapters.adapter_of(msg.channel).inject(msg.channel, bytes(packet))


def test_mode(bench, signals):
    mark = bench.mark()
    device_sends(bench, signals.status, mode=1)
    device_sends(bench, signals.status, mode=2, submode=4)
    rec = bench.comm.wait_for(signals.status, lambda s: s.mode == 2, timeout=1.0, after=mark)
    verify_true(rec is not None, "Mode 2")
    verify_equal(rec.snapshot().submode, 4, "Submode")


def test_command(bench, signals):
    signals.command.mode_req = 3
    verify_true(bench.comm.send(signals.command), "Command sent")


@variant("A")
def test_serial_number(bench, signals):
    mark = bench.mark()
    device_sends(bench, signals.status, serial=123)
    rec = bench.comm.wait_for(signals.status, lambda s: s.serial == 123, timeout=1.0, after=mark)
    verify_true(rec is not None, "Serial number")


@variant("B")
class TestSecondMessage:
    def test_temperatures(self, bench, signals):
        mark = bench.mark()
        device_sends(bench, signals.status_2, temps=(20, 21, 22, 23))
        rec = bench.comm.wait_for(signals.status_2, lambda s: s.temps[3] == 23, timeout=1.0, after=mark)
        verify_true(rec is not None, "Temperatures")
