"""Power supplies: one interface for every model, a driver per model, a transport per connection.

    psu/base.py         Psu (interface), Reading, Setting, @psu_type registry, make_psu([power] settings)
    psu/transport.py    TcpTransport (LAN), SerialTransport (USB / RS-232), VisaTransport; @transport registry
    psu/cpx400dp.py     CPX400DP (2 outputs, LAN socket 9221)
    psu/sim.py          SimPsu (type = "sim"), CpxEmulator (the CPX400DP command set, for tests)

A new model is one file with one @psu_type class; import it here so that the station file finds it.
bench.power (asl_testing/power.py, PsuPower) switches the outputs of the DUT and keeps their settings.
"""

__author__ = "İsmail Baysal"

from asl_testing.psu.base import (PSU_TYPES, Psu, Reading, Setting, check_power, defaults, make_psu, psu_type,
                                  switched)
from asl_testing.psu.cpx400dp import Cpx400dp
from asl_testing.psu.errors import PsuError
from asl_testing.psu.sim import CpxEmulator, EmulatorTransport, SimPsu
from asl_testing.psu.transport import TRANSPORTS, SerialTransport, TcpTransport, Transport, VisaTransport, transport

__all__ = ["PSU_TYPES", "Psu", "Reading", "Setting", "check_power", "defaults", "make_psu", "psu_type", "switched",
           "Cpx400dp", "PsuError", "CpxEmulator", "EmulatorTransport", "SimPsu", "TRANSPORTS", "SerialTransport",
           "TcpTransport", "Transport", "VisaTransport", "transport"]
