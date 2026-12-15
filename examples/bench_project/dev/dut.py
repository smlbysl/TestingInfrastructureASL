"""DUT: mesajlarının asl_testing.bench.dut için anlamı. Durumu ctrl_status'tan okur, IBIT'i ctrl_command ile ister.

    dut.ensure(State.OPERATIONAL)      gerekirse güç verir (bench.power), çalışır duruma gelene kadar bekler
    dut.run_ibit()                     IBIT ister, sonucu bekler -> BitResult(done, passed)
    dut.state                          OFF, BOOTING, PBIT, OPERATIONAL, IBIT_RUNNING, FAULT, LOST ...
"""

from asl_testing.bench.dut import BitResult, Dut, State
from dev.messages import ctrl_command, ctrl_status

MODES = {0: State.BOOTING, 1: State.PBIT, 2: State.OPERATIONAL, 3: State.IBIT_RUNNING, 7: State.FAULT}
RUN_IBIT = 1


def _bit(code: int) -> BitResult:
    return BitResult(done=code != 0, passed=code == 1)


class DevDut(Dut):
    heartbeat = "status"                # ctrl_status periyodik gelir: gelmezse LOST
    heartbeat_period = 0.05
    lost_after = 5
    boot_timeout = 2.0

    def messages(self):
        return {"status": ctrl_status()}

    def read_state(self, name, values):
        return MODES.get(values.mode)

    def read_bit(self, name, values):
        bits = {"pbit": _bit(values.pbit)}
        if values.ibit:
            bits["ibit"] = _bit(values.ibit)
        return bits

    def request_ibit(self) -> None:
        self.comm.send(ctrl_command(command=RUN_IBIT))
