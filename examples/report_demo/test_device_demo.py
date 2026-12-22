"""Tests for the report: some of them FAIL ON PURPOSE, to show how a failure looks in report.html and in DOORS.

    pytest examples/report_demo
    asl-report --tests examples/report_demo
"""

__author__ = "İsmail Baysal"

import time

import pytest

from asl_testing import Direction, NotReceived, log, precondition, precondition_def, rules, spec
from asl_testing.testing.verify import (soft_verify_between, soft_verify_equal, soft_verify_wait, verify_equal,
                                        verify_in, verify_less, verify_true, verify_wait)
from projects.example_project.dut import STATUS
from projects.example_project.messages import comut
from projects.example_project.tests.test_example_pytest import device_sends

SRC, DEST = 0x0001, 0x0002
ALARM = comut(DEST, SRC, 0x22)


@precondition_def("maintenance")
def maintenance(bench):
    if not bench.dut.wait_state("MAINTENANCE", timeout=0.3):    # this device has no such state: the test is an ERROR
        raise RuntimeError(f"the device is in {bench.dut.state}, not in MAINTENANCE")


@spec(type="normal", priority="high")
@precondition("operational")
class TestModes:
    @spec(id="TC-DEV-001", requirements=["SRS-101", "SRS-102"],
          description="The device enters IBIT on command and returns to OPERATIONAL")
    def test_ibit(self, bench, step):
        with step("Send the IBIT command"):
            bench.dut.request("IBIT", timeout=1.0)
        with step("Wait for the end of IBIT"):
            started = time.time()
            bench.dut.wait_state("OPERATIONAL", timeout=1.0)
            verify_less(time.time() - started, 0.5, "IBIT duration [s]")
        with step("Read the status message"):
            verify_equal(STATUS.comut[0], 2, "Mode in the status")

    @spec(id="TC-DEV-002", requirements=["SRS-103"], description="The device answers a request with its value plus one")
    @pytest.mark.parametrize("value", [1, 5, 100])
    def test_answer(self, bench, step, value):
        answer = comut(DEST, SRC, 0x20)
        answer.has_new()
        with step(f"Send request {value}"):
            verify_true(bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(value, 0))), "Request sent")
        with step("Read the answer"):
            verify_equal(bench.comm.wait_new(answer, timeout=1.0), 1, "Answer count")
            verify_equal(answer.comut[0], value + 1, "Answer value")

    @spec(id="TC-DEV-003", requirements=["SRS-104", "SRS-105"], description="The identity answer carries the expected fields")
    def test_identity(self, bench, soft_step):
        answer = comut(DEST, SRC, 0x20)
        answer.has_new()
        with soft_step("Send the identity request"):
            device_sends(bench, comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(7, 42)))
            verify_equal(bench.comm.wait_new(answer, timeout=1.0), 1, "Answer count")
        with soft_step("Check the identity fields"):
            log.info("Identity:", list(answer.comut))
            soft_verify_equal(answer.comut[0], 7, "Device type")
            soft_verify_equal(answer.comut[1], 40, "Serial number")         # fails on purpose
            soft_verify_between(answer.comut[1], 0, 50, "Serial number range")
        with soft_step("Check the mode"):
            verify_in(STATUS.comut[0], (2, 3), "Mode in the status")

    @spec(id="TC-DEV-008", requirements=["SRS-110"], description="The device reports IBIT within 0.2 s of the command")
    def test_ibit_time(self, bench, step, soft_step):
        with step("Send the IBIT command"):
            mark = bench.mark()
            verify_true(bench.comm.send(comut(SRC, DEST, 0x51, direction=Direction.TX, comut=(1, 0))), "Command sent")
        with step("Wait for IBIT in the status"):
            verify_wait(STATUS, lambda s: s.comut[0] == 3, timeout=0.2, after=mark, name="Mode IBIT")
        with soft_step("Wait for the end of IBIT"):
            soft_verify_wait(STATUS, comut=[2, 0], timeout=0.12, name="Mode OPERATIONAL")      # too short on purpose

    @spec(id="TC-DEV-004", requirements=["SRS-106"], type="robustness",
          description="The device rejects an unknown request and stays OPERATIONAL")
    def test_unknown_request(self, bench, step):
        answer = comut(DEST, SRC, 0x20)
        answer.has_new()
        with step("Send an unknown request"):
            bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(200, 0)))
        with step("No answer comes"):
            verify_equal(bench.comm.wait_new(answer, timeout=0.3), 0, "Answer count")       # fails on purpose
        with step("The device stays OPERATIONAL"):
            verify_equal(bench.dut.state, "OPERATIONAL", "DUT state")


@spec(id="TC-DEV-005", requirements=["SRS-107"], type="normal", priority="medium",
      description="No alarm message is sent in normal operation")
@precondition("operational")
@rules(NotReceived(ALARM))
def test_no_alarm(bench, step):
    with step("Watch the device for 0.3 s"):
        time.sleep(0.15)
        device_sends(bench, comut(DEST, SRC, 0x22, direction=Direction.TX, comut=(1, 0)))    # breaks the rule on purpose
        time.sleep(0.15)
        verify_equal(bench.dut.state, "OPERATIONAL", "DUT state")


@spec(id="TC-DEV-006", requirements=["SRS-108"], type="normal", description="Parameters are kept in maintenance mode")
@precondition("maintenance")
def test_maintenance(bench, step):
    with step("Write a parameter"):
        verify_equal(bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX)), True, "Parameter written")


@pytest.mark.skip(reason="needs the climatic chamber")
@spec(id="TC-DEV-007", requirements=["SRS-109"], type="robustness", description="The device starts at -40 °C")
def test_cold_start(bench, step):
    with step("Cool the device to -40 °C and power it on"):
        verify_equal(bench.dut.state, "OPERATIONAL", "DUT state")
