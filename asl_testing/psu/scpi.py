"""A single-output supply programmed with the common SCPI power-supply commands (IEEE 488.2 / SCPI).

The base of the SCPI models (genesys.py on LAN, n5700.py); also usable on its own for any supply that takes
these commands ([power] type = "scpi", max_voltage = ..., max_current = ..., port = ...):

    *IDN?                       identity                       "<maker>,<model>,<serial>,<version>"
    VOLT <v>                    set voltage                    VOLT?            -> "<v>"
    CURR <a>                    set current limit              CURR?            -> "<a>"
    VOLT:PROT:LEV <v>           over-voltage trip point        VOLT:PROT:LEV?   -> "<v>"
    OUTP:STAT ON|OFF            output on / off                OUTP:STAT?       -> "1" | "0" | "ON" | "OFF"
    MEAS:VOLT?                  measured voltage               -> "<v>"
    MEAS:CURR?                  measured current               -> "<a>"
    OUTP:PROT:CLE               clear a protection trip (OVP, OCP ...)

A set command gets no answer. A model with other spellings changes the class attributes (VOLTAGE = "SOUR:VOLT",
...) and nothing else.

    ScpiPsu         the driver
    ScpiEmulator    the same commands answered from memory, for tests (in memory or over TCP)
"""

__author__ = "İsmail Baysal"

import re
from typing import Optional

from asl_testing.psu.base import Psu, Setting, psu_type
from asl_testing.psu.cpx400dp import number
from asl_testing.psu.sim import LineEmulator, Output, measured


@psu_type("scpi")
class ScpiPsu(Psu):
    keys = ("max_voltage", "max_current")
    outputs = 1
    default_transport = "tcp"
    default_port = 5025                                 # the usual SCPI socket port; a model gives its own

    VOLTAGE = "VOLT"
    CURRENT = "CURR"
    OVP = "VOLT:PROT:LEV"
    OUTPUT = "OUTP:STAT"
    MEASURE_VOLTAGE = "MEAS:VOLT?"
    MEASURE_CURRENT = "MEAS:CURR?"
    CLEAR = "OUTP:PROT:CLE"

    @classmethod
    def rated(cls, settings):
        return 1, settings.get("max_voltage", cls.max_voltage), settings.get("max_current", cls.max_current)

    def __init__(self, transport=None, verify: bool = True, max_voltage: Optional[float] = None,
                 max_current: Optional[float] = None):
        super().__init__(transport, verify)
        if max_voltage is not None:
            self.max_voltage = float(max_voltage)
        if max_current is not None:
            self.max_current = float(max_current)

    def _ask(self, command: str) -> str:
        return self.transport.query(command)

    def _send(self, command: str) -> None:
        self.transport.write(command)

    def _identify(self):
        return self._ask("*IDN?")

    def _set_voltage(self, out, volts):
        self._send(f"{self.VOLTAGE} {volts:.3f}")

    def _set_current(self, out, amps):
        self._send(f"{self.CURRENT} {amps:.3f}")

    def _set_ovp(self, out, volts):
        self._send(f"{self.OVP} {volts:.3f}")

    def _output(self, out, on):
        self._send(f"{self.OUTPUT} {'ON' if on else 'OFF'}")

    def _is_on(self, out):
        return on_off(self._ask(f"{self.OUTPUT}?"))

    def _measure_voltage(self, out):
        return number(self._ask(self.MEASURE_VOLTAGE))

    def _measure_current(self, out):
        return number(self._ask(self.MEASURE_CURRENT))

    def _settings(self, out):
        return Setting(number(self._ask(f"{self.VOLTAGE}?")), number(self._ask(f"{self.CURRENT}?")))

    def reset_trips(self) -> None:
        """Clears a protection trip (OVP, OCP ...)."""
        self._send(self.CLEAR)


def on_off(answer: str) -> bool:
    """"1" / "ON" -> True, "0" / "OFF" -> False."""
    value = answer.strip().upper()
    if value in ("1", "ON"):
        return True
    if value in ("0", "OFF"):
        return False
    return number(value) == 1


_SHORT = {"VOLTAGE": "VOLT", "CURRENT": "CURR", "OUTPUT": "OUTP", "STATE": "STAT", "PROTECTION": "PROT",
          "LEVEL": "LEV", "MEASURE": "MEAS", "SOURCE": "SOUR", "CLEAR": "CLE"}


class ScpiEmulator(LineEmulator):
    """The commands of ScpiPsu answered from memory (one output). Short and long forms are accepted
    (VOLT / VOLTage, OUTP / OUTPut[:STATe])."""

    def __init__(self, identity: str = "EMULATOR,SCPI,0,1.0", max_voltage: float = 60.0,
                 on_answer: tuple[str, str] = ("1", "0")):
        super().__init__()
        self.identity = identity
        self.max_voltage = max_voltage
        self.on_answer = on_answer                      # what OUTP? answers: ("1", "0") or ("ON", "OFF")
        self.state = Output()
        self.state.ovp = max_voltage * 1.05
        self.load: Optional[float] = None               # ohm

    def _one(self, c: str) -> Optional[str]:
        c = re.sub(r"[A-Z]+", lambda m: _SHORT.get(m.group(0), m.group(0)), c)
        c = re.sub(r"^:?(SOUR:)?", "", c).replace(":LEV", "").replace("OUTP:STAT", "OUTP")
        o = self.state
        if c == "*IDN?":
            return self.identity
        if c in ("*RST", "*CLS", "OUTP:PROT:CLE"):
            return None
        if c in ("MEAS:VOLT?", "MEAS:CURR?"):
            v, a = measured(o, self.load)
            return f"{v:.3f}" if "VOLT" in c else f"{a:.3f}"
        m = re.fullmatch(r"(VOLT:PROT|VOLT|CURR|OUTP)(\?)?(?:\s+(\S+))?", c)
        if not m:
            return None                                 # the supply ignores (and flags) a bad command
        what, query, value = m.groups()
        attr = {"VOLT:PROT": "ovp", "VOLT": "voltage", "CURR": "current", "OUTP": "on"}[what]
        if query:
            if what == "OUTP":
                return self.on_answer[0] if o.on else self.on_answer[1]
            return f"{getattr(o, attr):.3f}"
        if value is not None:
            if what == "OUTP":
                o.on = value in ("1", "ON")
            elif what == "VOLT" and float(value) > o.ovp / 1.05:
                pass                                    # above the OVP margin: refused, the setting stays
            else:
                setattr(o, attr, float(value))
        return None
