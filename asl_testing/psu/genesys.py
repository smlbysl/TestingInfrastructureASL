"""Genesys (GEN<V>-<A>, e.g. GEN60-40: 60 V / 40 A / 2400 W, one output): LAN (SCPI) or RS-232 / RS-485.

The ratings come from the model name ([power] model = "GEN60-40", the default). Two command sets, chosen by
the transport (from the user manual and the LAN interface manual of the series; NOT yet tried on the real
supply):

LAN (transport = "tcp", the default): SCPI on TCP socket 8003 (scpi.py ScpiPsu); set commands get no answer,
OUTP:STAT? answers "ON" / "OFF".

    [power]
    type = "genesys"
    model = "GEN60-40"
    host = "10.0.0.6"                   # port 8003 by default (VISA: transport = "visa",
                                        # resource = "TCPIP::10.0.0.6::INSTR")

RS-232 / RS-485 (transport = "serial"): the Genesys protocol. Every line ends with a carriage return, every
command is answered ("OK" or an error code: C01 illegal command, C03 illegal parameter, E01 voltage above the
OVP margin, E04 OVP below the voltage margin ...), and the supply must first be addressed:

    ADR <n>         select the supply at address n (0..30, front panel; 6 from the factory)    -> "OK"
    IDN?            identity                -> "LAMBDA,GEN60-40"
    PV <v>          set voltage             PV?  -> "<v>"
    PC <a>          set current limit       PC?  -> "<a>"
    OVP <v>         over-voltage trip       OVP? -> "<v>"
    OUT 1|0         output on / off         OUT? -> "ON" | "OFF"
    MV?             measured voltage        MC?  measured current

    [power]
    type = "genesys"
    model = "GEN60-40"
    transport = "serial"
    com = "COM7"
    baudrate = 9600                     # as set on the front panel: 1200 / 2400 / 4800 / 9600 / 19200
    address = 6

    8 data bits, no parity, 1 stop bit, no handshake. RS-232 or RS-485 is chosen on the front panel; the
    RS-232 cable is the series' own (DB-9 to RJ-45), not a plain one.

The voltage can only be set up to about 5 % below the OVP point, and the OVP only from about 5 % above the set
voltage: lower the voltage before the OVP, raise the OVP before the voltage.
"""

__author__ = "İsmail Baysal"

import re
from typing import Optional

from asl_testing.psu.base import Setting, psu_type
from asl_testing.psu.cpx400dp import number
from asl_testing.psu.errors import PsuError
from asl_testing.psu.scpi import ScpiPsu, on_off
from asl_testing.psu.sim import LineEmulator, Output, measured


def ratings(model: str) -> tuple[float, float]:
    """"GEN60-40" -> (60.0, 40.0)."""
    found = re.fullmatch(r"\s*GEN\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\s*", str(model), re.IGNORECASE)
    if not found:
        raise PsuError(f"genesys: model {model!r} is not GEN<V>-<A> (e.g. GEN60-40)")
    return float(found.group(1)), float(found.group(2))


@psu_type("genesys")
class Genesys(ScpiPsu):
    keys = ("model", "address", "protocol")
    default_transport = "tcp"
    default_port = 8003

    def __init__(self, transport=None, verify: bool = True, model: str = "GEN60-40", address: int = 6,
                 protocol: Optional[str] = None):
        super().__init__(transport, verify)
        self.model = model
        self.max_voltage, self.max_current = ratings(model)
        self.address = int(address)
        if protocol is None:                            # serial: the Genesys protocol; LAN / VISA: SCPI
            protocol = "gen" if getattr(transport, "kind", "") == "serial" else "scpi"
        if protocol not in ("gen", "scpi"):
            raise PsuError(f"genesys: protocol {protocol!r}: 'gen' or 'scpi'")
        self.protocol = protocol
        self._addressed = False

    @classmethod
    def rated(cls, settings):
        return (1, *ratings(settings.get("model", "GEN60-40")))

    @classmethod
    def terminator_for(cls, kind):
        return "\r" if kind == "serial" else "\n"

    # ---------------------------------------------------------------- the Genesys protocol (serial)

    def _gen(self, command: str) -> str:
        """A command of the Genesys protocol; a set command must be answered "OK"."""
        if not self._addressed:
            self._ok(f"ADR {self.address}")
            self._addressed = True
        if command.endswith("?"):
            return self.transport.query(command)
        return self._ok(command)

    def _ok(self, command: str) -> str:
        answer = self.transport.query(command)
        if answer.strip().upper() != "OK":
            raise PsuError(f"{self}: {command!r} answered {answer!r}")
        return answer

    def _identify(self):
        return self._gen("IDN?") if self.protocol == "gen" else super()._identify()

    def _set_voltage(self, out, volts):
        self._gen(f"PV {volts:.3f}") if self.protocol == "gen" else super()._set_voltage(out, volts)

    def _set_current(self, out, amps):
        self._gen(f"PC {amps:.3f}") if self.protocol == "gen" else super()._set_current(out, amps)

    def _set_ovp(self, out, volts):
        self._gen(f"OVP {volts:.2f}") if self.protocol == "gen" else super()._set_ovp(out, volts)

    def _output(self, out, on):
        self._gen(f"OUT {int(on)}") if self.protocol == "gen" else super()._output(out, on)

    def _is_on(self, out):
        return on_off(self._gen("OUT?")) if self.protocol == "gen" else super()._is_on(out)

    def _measure_voltage(self, out):
        return number(self._gen("MV?")) if self.protocol == "gen" else super()._measure_voltage(out)

    def _measure_current(self, out):
        return number(self._gen("MC?")) if self.protocol == "gen" else super()._measure_current(out)

    def _settings(self, out):
        if self.protocol == "gen":
            return Setting(number(self._gen("PV?")), number(self._gen("PC?")))
        return super()._settings(out)

    def reset_trips(self) -> None:
        """Clears a protection trip: SCPI OUTP:PROT:CLE; on serial the output is switched off (OUT 0), which
        is how the series clears a fault."""
        self._gen("OUT 0") if self.protocol == "gen" else super().reset_trips()

    def close(self) -> None:
        self._addressed = False
        super().close()


class GenesysEmulator(LineEmulator):
    """The Genesys serial protocol answered from memory (for the LAN commands: scpi.ScpiEmulator with
    on_answer=("ON", "OFF")). Commands before ADR <address> are not answered, like a supply not addressed."""
    eol = b"\r"
    separator = None

    def __init__(self, model: str = "GEN60-40", address: int = 6):
        super().__init__()
        self.model, self.address = model, int(address)
        self.max_voltage, _ = ratings(model)
        self.state = Output()
        self.state.ovp = self.max_voltage * 1.1
        self.load: Optional[float] = None               # ohm
        self.selected = False

    def _one(self, c: str) -> Optional[str]:
        m = re.fullmatch(r"ADR\s+(\d+)", c)
        if m:
            self.selected = int(m.group(1)) == self.address
            return "OK" if self.selected else None
        if not self.selected:
            return None
        o = self.state
        if c == "IDN?":
            return f"LAMBDA,{self.model}"
        if c in ("MV?", "MC?"):
            v, a = measured(o, self.load)
            return f"{v:.3f}" if c == "MV?" else f"{a:.3f}"
        if c == "OUT?":
            return "ON" if o.on else "OFF"
        if c in ("PV?", "PC?", "OVP?"):
            return f"{ {'PV?': o.voltage, 'PC?': o.current, 'OVP?': o.ovp}[c]:.3f}"
        m = re.fullmatch(r"(PV|PC|OVP|OUT)\s+(\S+)", c)
        if not m:
            return "C01"                                # illegal command
        what, value = m.groups()
        if what == "OUT":
            if value not in ("1", "0", "ON", "OFF"):
                return "C03"                            # illegal parameter
            o.on = value in ("1", "ON")
            return "OK"
        v = float(value)
        if what == "PV":
            if v > o.ovp / 1.05:
                return "E01"                            # voltage above the OVP margin
            o.voltage = v
        elif what == "PC":
            o.current = v
        else:
            if v < o.voltage * 1.05:
                return "E04"                            # OVP below the voltage margin
            o.ovp = v
        return "OK"
