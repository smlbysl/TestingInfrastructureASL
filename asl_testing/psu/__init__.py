"""Power supplies: one interface for every model, a driver per model, a transport per connection.

    psu/base.py         Psu (interface), Reading, Setting, @psu_type registry, make_psu([power] settings)
    psu/transport.py    TcpTransport (LAN), SerialTransport (USB / RS-232), VisaTransport; @transport registry
    psu/cpx400dp.py     CPX400DP (2 outputs, LAN socket 9221)
    psu/scpi.py         ScpiPsu (type = "scpi"): the common SCPI commands, one output; base of the SCPI models
    psu/genesys.py      Genesys GEN<V>-<A> (type = "genesys", model = "GEN60-40"): LAN SCPI 8003, serial protocol
    psu/n5700.py        N5700 series (type = "n5700", model = "N5765A"): LAN 5025 / USB / GPIB, SCPI
    psu/sim.py          SimPsu (type = "sim"), LineEmulator (base of the emulators), CpxEmulator

A new model is one file with one @psu_type("name") class: asl_testing/psu/<name>.py is found by the station
file's type = "name" without being imported anywhere. A model outside the library: type = "module:Class".
bench.power (asl_testing/bench/power.py, PsuPower) switches the outputs of the DUT and writes their settings.
"""

__author__ = "İsmail Baysal"

from asl_testing.psu.base import (PSU_TYPES, Psu, Reading, Setting, check_power, defaults, make_psu, psu_type,
                                  switched)
from asl_testing.psu.cpx400dp import Cpx400dp
from asl_testing.psu.errors import PsuError
from asl_testing.psu.genesys import Genesys, GenesysEmulator
from asl_testing.psu.n5700 import N5700
from asl_testing.psu.scpi import ScpiEmulator, ScpiPsu
from asl_testing.psu.sim import CpxEmulator, EmulatorTransport, LineEmulator, SimPsu
from asl_testing.psu.transport import TRANSPORTS, SerialTransport, TcpTransport, Transport, VisaTransport, transport

__all__ = ["PSU_TYPES", "Psu", "Reading", "Setting", "check_power", "defaults", "make_psu", "psu_type", "switched",
           "Cpx400dp", "Genesys", "GenesysEmulator", "N5700", "ScpiPsu", "ScpiEmulator", "PsuError",
           "CpxEmulator", "EmulatorTransport", "LineEmulator", "SimPsu", "TRANSPORTS", "SerialTransport",
           "TcpTransport", "Transport", "VisaTransport", "transport"]
