"""CPX400DP: dual output, 60 V / 20 A / 420 W per output, LAN (TCP socket 9221), USB and RS-232.

Commands (from the instruction manual of the model; NOT yet tried on the real supply):

    *IDN?            identity                       "<maker>,CPX400DP,<serial>,<version>"
    V<N> <v>         set voltage                    V<N>?   -> "V<N> <v>"
    I<N> <a>         set current limit              I<N>?   -> "I<N> <a>"
    OVP<N> <v>       over-voltage trip point        OVP<N>? -> "VP<N> <v>"
    OP<N> 0|1        output off / on                OP<N>?  -> "0" | "1"
    OPALL 0|1        every output off / on
    V<N>O?           measured voltage               -> "<v>V"
    I<N>O?           measured current               -> "<a>A"
    TRIPRST          clear trips (OVP, OCP ...)

    [power]
    type = "cpx400dp"
    host = "10.0.0.5"               # LAN; port 9221 by default

Serial instead of LAN (every interface of the supply is live, nothing to select on it):
    RS-232 (rear 9-pin):  transport = "serial", com = "COM8", baudrate = 9600, xonxoff = true
                          9600 baud is fixed on the supply, 8N1, XON/XOFF; a 1:1 cable (no null modem)
    USB (virtual COM):    transport = "serial", com = "COM9"    (baud rate is ignored; Windows CDC driver / the
                          driver of the supply's CD; the COM number is in the Device Manager)
"""

__author__ = "İsmail Baysal"

import re

from asl_testing.psu.base import Psu, Setting, psu_type
from asl_testing.psu.errors import PsuError

_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def number(answer: str) -> float:
    """The value of an answer: "V1 12.00" -> 12.0, "12.00V" -> 12.0 (the last number in it)."""
    found = _NUMBER.findall(answer)
    if not found:
        raise PsuError(f"no number in the answer {answer!r}")
    return float(found[-1])


@psu_type("cpx400dp")
class Cpx400dp(Psu):
    outputs = 2
    max_voltage = 60.0
    max_current = 20.0
    default_transport = "tcp"
    default_port = 9221

    def _ask(self, command: str) -> str:
        return self.transport.query(command)

    def _send(self, command: str) -> None:
        self.transport.write(command)

    def _identify(self) -> str:
        return self._ask("*IDN?")

    def _set_voltage(self, out, volts):
        self._send(f"V{out} {volts:.3f}")

    def _set_current(self, out, amps):
        self._send(f"I{out} {amps:.3f}")

    def _set_ovp(self, out, volts):
        self._send(f"OVP{out} {volts:.3f}")

    def _output(self, out, on):
        self._send(f"OP{out} {int(on)}")

    def _output_all(self, on):
        self._send(f"OPALL {int(on)}")

    def _is_on(self, out):
        return number(self._ask(f"OP{out}?")) == 1

    def _measure_voltage(self, out):
        return number(self._ask(f"V{out}O?"))

    def _measure_current(self, out):
        return number(self._ask(f"I{out}O?"))

    def _settings(self, out):
        return Setting(number(self._ask(f"V{out}?")), number(self._ask(f"I{out}?")))

    def reset_trips(self) -> None:
        """Clears over-voltage / over-current trips (TRIPRST)."""
        self._send("TRIPRST")
