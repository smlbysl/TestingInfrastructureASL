"""Example tests with the `bench` fixture (conftest.py). On stations/sim.toml the device is played by injecting
its packets into the fake UTS (device_sends); on a real desk the device answers by itself."""

__author__ = "İsmail Baysal"

import time

from asl_testing import Direction, NotReceived, log, rules
from asl_testing.testing.verify import soft_verify_between, verify_equal, verify_in
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002


def device_sends(bench, msg) -> None:
    """Simulation only: msg arrives as if the device had sent it."""
    ch = msg.channel
    bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(msg.pack()))


def test_send_and_wait_for_the_answer(bench):
    status = comut(DEST, SRC, 0x20)                                    # RX: the answer
    status.has_new()
    assert bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX))
    device_sends(bench, comut(DEST, SRC, 0x20, direction=Direction.TX))
    assert bench.comm.wait_new(status, timeout=1.0) == 1


def test_wait_for_a_value(bench):
    status = comut(DEST, SRC, 0x20)
    mark = status.rx_history.mark()
    device_sends(bench, comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(1, 0)))
    device_sends(bench, comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(7, 0)))
    record = bench.comm.wait_for(status, lambda s: s.comut[0] == 7, timeout=1.0, after=mark)
    assert record is not None


def test_filter_on_the_channel(bench):
    status = comut(DEST, SRC, 0x20)
    bench.comm.adapter.add_filter(status)
    kind, groups = bench.comm.adapter.get_filter(MyChannels.CONTROL)
    assert (kind, len(groups)) == ("INCLUSIVE", 1)          # end_test (each_test fixture) puts the filter back


def test_named_checks(bench):
    """verify_* stops the test when it fails; soft_verify_* notes it and the test goes on (FAILED at its end)."""
    status = comut(DEST, SRC, 0x20)
    status.has_new()
    device_sends(bench, comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(7, 0)))
    verify_equal(bench.comm.wait_new(status, timeout=1.0), 1, "Answer count")
    verify_in(status.comut[0], (6, 7, 8), "Comut value")
    soft_verify_between(status.comut[1], 0, 10, "Second value")
    log.info("RET", list(status.comut))


@rules(NotReceived(comut(DEST, SRC, 0x22)))
def test_rules_of_a_test(bench):
    """This test: 0x22 must not come; integrity rules (CRC, extra bytes, unknown) are on in every test."""
    status = comut(DEST, SRC, 0x20)
    status.has_new()
    device_sends(bench, comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(1, 2)))
    verify_equal(bench.comm.wait_new(status, timeout=1.0), 1, "Answer count")


def test_expected_violation(bench):
    """Fault injection: one bad checksum is expected; the test fails if it does not come."""
    bench.rules.expect_violation("crc", count=1)
    bad = bytearray(comut(DEST, SRC, 0x20, direction=Direction.TX).pack())
    bad[-1] ^= 0xFF
    ch = MyChannels.CONTROL
    bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(bytes(bad)))
    time.sleep(0.05)                                    # end_test waits for the events still in the queue
