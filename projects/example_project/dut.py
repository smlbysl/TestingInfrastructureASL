"""DUT of the example project: what its messages mean for asl_testing.bench.dut.

The device sends dut_status periodically (heartbeat, mode, BIT results) and runs IBIT on dut_cmd(command=1).
"""

__author__ = "İsmail Baysal"

from asl_testing import Direction
from asl_testing.bench.dut import BitResult, Dut, State
from projects.example_project.messages import dut_cmd, dut_status

HOST, DEVICE = 0x0001, 0x0002
STATUS_ID, CMD_ID = 0x50, 0x51
MODES = {0: State.BOOTING, 1: State.PBIT, 2: State.OPERATIONAL, 3: State.IBIT_RUNNING, 7: State.FAULT}
IBIT = 1


def _bit(code: int) -> BitResult:
    return BitResult(done=code != 0, passed=code == 1)


class ExampleDut(Dut):
    heartbeat = "status"
    heartbeat_period = 0.02
    lost_after = 5
    boot_timeout = 1.0

    def messages(self):
        return {"status": dut_status(DEVICE, HOST, STATUS_ID)}

    def read_state(self, name, values):
        return MODES.get(values.mode)

    def read_bit(self, name, values):
        bits = {"pbit": _bit(values.pbit)}
        if values.ibit:
            bits["ibit"] = _bit(values.ibit)
        return bits

    def request_ibit(self) -> None:
        self.comm.send(dut_cmd(HOST, DEVICE, CMD_ID, direction=Direction.TX, command=IBIT))
