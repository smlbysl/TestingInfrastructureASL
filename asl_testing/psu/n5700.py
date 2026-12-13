"""N5700 series (e.g. N5765A: 30 V / 50 A / 1500 W, one output): LAN, USB and GPIB, SCPI.

The ratings come from the model name ([power] model = "N5765A", the default); a model not in RATINGS takes
max_voltage / max_current. Commands are the SCPI ones of scpi.py (from the user's guide of the series; NOT
yet tried on the real supply): VOLT, CURR, VOLT:PROT:LEV, OUTP ON|OFF (OUTP? -> 1 | 0), MEAS:VOLT?,
MEAS:CURR?, *IDN?. Set commands get no answer.

    [power]
    type = "n5700"
    model = "N5765A"
    host = "10.0.0.7"                   # LAN socket 5025 by default (5024 is the telnet port)

USB or GPIB (or LAN through VISA): transport = "visa", resource = "USB0::...::INSTR" / "GPIB0::5::INSTR" /
"TCPIP::10.0.0.7::INSTR" (the supply's web page and front panel show the address). The series has no RS-232.

The voltage can only be set up to about 5 % below the OVP point: raise the OVP before the voltage.
"""

__author__ = "İsmail Baysal"

from typing import Optional

from asl_testing.psu.base import psu_type
from asl_testing.psu.errors import PsuError
from asl_testing.psu.scpi import ScpiPsu

RATINGS = {"N5765A": (30.0, 50.0)}                      # model -> (V, A); others: max_voltage / max_current


@psu_type("n5700")
class N5700(ScpiPsu):
    keys = ("model", "max_voltage", "max_current")
    default_transport = "tcp"
    default_port = 5025
    OUTPUT = "OUTP"

    @classmethod
    def rated(cls, settings):
        voltage, current = RATINGS.get(str(settings.get("model", "N5765A")).upper(), (float("inf"),) * 2)
        return 1, settings.get("max_voltage", voltage), settings.get("max_current", current)

    def __init__(self, transport=None, verify: bool = True, model: str = "N5765A",
                 max_voltage: Optional[float] = None, max_current: Optional[float] = None):
        rated = RATINGS.get(str(model).upper())
        if rated is None and (max_voltage is None or max_current is None):
            raise PsuError(f"n5700: model {model!r} unknown ({', '.join(RATINGS)}): give max_voltage and "
                           "max_current")
        voltage, current = rated or (max_voltage, max_current)
        super().__init__(transport, verify, max_voltage if max_voltage is not None else voltage,
                         max_current if max_current is not None else current)
        self.model = model
