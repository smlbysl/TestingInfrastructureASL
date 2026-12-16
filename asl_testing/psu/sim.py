"""Power supplies without hardware.

    SimPsu            any number of outputs, in memory ([power] type = "sim", outputs = 2); a resistive load
                      per output gives a current: sim.load[1] = 10.0 (ohm)
    LineEmulator      base of a model's emulator: answers text commands from memory, in memory
                      (EmulatorTransport) or over TCP (emulator.serve() -> (host, port)); a model's file has its own
                      (genesys.py GenesysEmulator, scpi.py ScpiEmulator)
    CpxEmulator       answers the text commands of the CPX400DP like the supply: the real driver is tested
                      through it
"""

__author__ = "İsmail Baysal"

import re
import socket
import threading
from typing import Optional

from asl_testing.psu.base import Psu, Setting, psu_type
from asl_testing.psu.errors import PsuError
from asl_testing.psu.transport import Transport


class Output:
    def __init__(self):
        self.voltage = 0.0
        self.current = 0.0
        self.ovp = 66.0
        self.on = False


@psu_type("sim")
class SimPsu(Psu):
    keys = ("outputs", "max_voltage", "max_current")
    outputs = 2
    max_voltage = 60.0
    max_current = 20.0
    default_transport = None

    @classmethod
    def rated(cls, settings):
        return (int(settings.get("outputs", 2)), float(settings.get("max_voltage", 60.0)),
                float(settings.get("max_current", 20.0)))

    def __init__(self, transport=None, verify: bool = True, outputs: int = 2, max_voltage: float = 60.0,
                 max_current: float = 20.0):
        super().__init__(transport, verify)
        self.outputs, self.max_voltage, self.max_current = int(outputs), float(max_voltage), float(max_current)
        self.state = {n: Output() for n in range(1, self.outputs + 1)}
        self.load: dict[int, float] = {}               # ohm per output (none: no current)
        self.log: list[str] = []                       # every change, for tests

    def _identify(self):
        return f"SIM,PSU,{self.outputs} outputs"

    def _set_voltage(self, out, volts):
        self.state[out].voltage = volts
        self.log.append(f"V{out} {volts}")

    def _set_current(self, out, amps):
        self.state[out].current = amps
        self.log.append(f"I{out} {amps}")

    def _set_ovp(self, out, volts):
        self.state[out].ovp = volts
        self.log.append(f"OVP{out} {volts}")

    def _output(self, out, on):
        self.state[out].on = on
        self.log.append(f"OP{out} {int(on)}")

    def _is_on(self, out):
        return self.state[out].on

    def _measure_voltage(self, out):
        return measured(self.state[out], self.load.get(out))[0]

    def _measure_current(self, out):
        return measured(self.state[out], self.load.get(out))[1]

    def _settings(self, out):
        return Setting(self.state[out].voltage, self.state[out].current)


def measured(o: Output, load: Optional[float]) -> tuple[float, float]:
    """Constant voltage until the load needs more than the limit, then constant current."""
    if not o.on:
        return 0.0, 0.0
    if not load:
        return o.voltage, 0.0
    if o.voltage / load <= o.current:
        return o.voltage, o.voltage / load
    return o.current * load, o.current


class LineEmulator:
    """A supply that answers text commands from memory: a model's emulator writes _one(command). Lines end
    with eol ("\n"; "\r" for a serial protocol); several commands on a line are separated by ';'."""
    eol = b"\n"
    separator: Optional[str] = ";"

    def __init__(self):
        self.commands: list[str] = []                  # every command received
        self._server: Optional[socket.socket] = None

    def handle(self, line: str) -> Optional[str]:
        """One command line -> the answer of the last command that answers, or None."""
        answer = None
        parts = line.split(self.separator) if self.separator else [line]
        for command in (c.strip() for c in parts):
            if command:
                self.commands.append(command)
                answer = self._one(command.upper()) or answer
        return answer

    def _one(self, command: str) -> Optional[str]:
        raise NotImplementedError

    # ---------------------------------------------------------------- over TCP

    def serve(self, host: str = "127.0.0.1", port: int = 0) -> tuple[str, int]:
        """Listens like the supply's LAN socket (one connection at a time); returns the address."""
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((host, port))
        self._server.listen(1)
        threading.Thread(target=self._accept, name=type(self).__name__, daemon=True).start()
        return self._server.getsockname()

    def _accept(self) -> None:
        while self._server is not None:
            try:
                conn, _ = self._server.accept()
            except OSError:
                return
            with conn:
                buffer = b""
                while True:
                    try:
                        chunk = conn.recv(256)
                    except OSError:
                        break
                    if not chunk:
                        break
                    buffer += chunk
                    while self.eol in buffer:
                        line, _, buffer = buffer.partition(self.eol)
                        answer = self.handle(line.decode("ascii", "replace"))
                        if answer is not None:
                            conn.sendall(answer.encode("ascii") + (b"\r\n" if self.eol == b"\n" else self.eol))

    def close(self) -> None:
        if self._server is not None:
            server, self._server = self._server, None
            server.close()


class CpxEmulator(LineEmulator):
    """The CPX400DP command set (cpx400dp.py), answered from memory."""
    outputs = 2

    def __init__(self, identity: str = "EMULATOR,CPX400DP,0,1.00-1.00"):
        super().__init__()
        self.identity = identity
        self.state = {n: Output() for n in (1, 2)}
        self.load: dict[int, float] = {}

    def _one(self, c: str) -> Optional[str]:
        if c == "*IDN?":
            return self.identity
        if c in ("TRIPRST", "*RST", "LOCAL"):
            return None
        m = re.fullmatch(r"OPALL\s+([01])", c)
        if m:
            for o in self.state.values():
                o.on = m.group(1) == "1"
            return None
        m = re.fullmatch(r"(V|I|OVP|OP)([12])(O)?(\?)?(?:\s+(\S+))?", c)
        if not m:
            return None                                # the supply ignores (and flags) a bad command
        what, out, readback, query, value = m.groups()
        o = self.state[int(out)]
        if query and readback:
            v, a = measured(o, self.load.get(int(out)))
            return f"{v:.2f}V" if what == "V" else f"{a:.3f}A"
        if query:
            if what == "OP":
                return str(int(o.on))
            if what == "OVP":
                return f"VP{out} {o.ovp:.2f}"
            return f"{what}{out} {(o.voltage if what == 'V' else o.current):.2f}"
        if value is not None:
            if what == "V":
                o.voltage = float(value)
            elif what == "I":
                o.current = float(value)
            elif what == "OVP":
                o.ovp = float(value)
            else:
                o.on = value == "1"
        return None


class EmulatorTransport(Transport):
    """A transport to an emulator in memory: the driver's commands go to emulator.handle()."""
    kind = "emulator"

    def __init__(self, emulator):
        super().__init__()
        self.emulator = emulator

    def __str__(self) -> str:
        return "emulator"

    def write(self, command):
        self.emulator.handle(command)

    def query(self, command):
        answer = self.emulator.handle(command)
        if answer is None:
            raise PsuError(f"emulator: no answer to {command!r}")
        return answer
