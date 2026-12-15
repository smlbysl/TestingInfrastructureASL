"""DUT: durumunu Signals'tan okur, variant'tan bağımsız.

    dut.ensure(State.OPERATIONAL)      gerekirse güç verir, çalışır duruma gelene kadar bekler
    dut.run_ibit()                     IBIT ister (signals.command), sonucu bekler

Heartbeat: durumun herhangi bir parçası (A'da status_a, B'de status_b1..b6). Mod, parçalar birleştikçe
güncellenen modelden (signals.status.partial) okunur.
"""

from asl_testing.bench.dut import BitResult, Dut, State

MODES = {0: State.BOOTING, 1: State.PBIT, 2: State.OPERATIONAL, 3: State.IBIT_RUNNING, 7: State.FAULT}
RUN_IBIT = 1


def _bit(code: int) -> BitResult:
    return BitResult(done=code != 0, passed=code == 1)


class DevDut(Dut):
    heartbeat = ""                      # durumun her parçası heartbeat
    heartbeat_period = 0.05
    lost_after = 5
    boot_timeout = 2.0

    def messages(self):
        # bench'in kendi nesneleri (yenisini yaratmak Signals'ın nesnelerinin yerine geçerdi)
        return {type(m).__name__: m for m in self.bench.signals.status.messages}

    def read_state(self, name, values):
        return MODES.get(self.bench.signals.status.partial.mode)

    def read_bit(self, name, values):
        s = self.bench.signals.status.partial
        bits = {"pbit": _bit(s.pbit)}
        if s.ibit:
            bits["ibit"] = _bit(s.ibit)
        return bits

    def request_ibit(self) -> None:
        self.bench.signals.command.set(command=RUN_IBIT)
