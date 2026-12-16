"""Bench: the station of a desk and the Comm built on it; open and close.

    bench = Bench("stations/lab1.toml", MyChannels, [ProjectBase])
    bench.open()                    # builds nothing new: opens the adapters (through Comm) and the threads
    bench.comm.send(cmd)
    bench.power.on()                # the power supply of [power] (None if the station has none)
    bench.close()

    with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
        ...

The adapters and the power are built when the bench is made (a wrong station file fails at once, before anything
opens). open() also writes the values of [power.output.N] but switches nothing on; close() leaves the outputs as they
are. Nothing else is on the bench for now (no DUT, rules, report or reset per test).
Without a bench: Comm(Station.load(path).adapters(MyChannels), projects).
"""

__author__ = "İsmail Baysal"

from pathlib import Path
from typing import Optional, Sequence, Union

from asl_testing.adapter.set import AdapterSet
from asl_testing.comm import Comm
from asl_testing.message.base import BaseMessageStructure
from asl_testing.power import PsuPower
from asl_testing.station import Station


class Bench:
    def __init__(self, station: Union[str, Path, Station], channels, projects: Sequence[type[BaseMessageStructure]],
                 logger=None):
        self.station: Station = station if isinstance(station, Station) else Station.load(station)
        self.adapters: AdapterSet = self.station.adapters(channels)
        self.comm = Comm(self.adapters, projects, logger=logger)
        self.power: Optional[PsuPower] = self.station.power()

    def open(self) -> None:
        """Opens Comm (the adapters start reading, the TX and watchdog threads start), then writes the power values."""
        self.comm.open()
        if self.power is not None:
            try:
                self.power.open()
            except Exception:
                self.comm.close()
                raise

    def close(self) -> None:
        """Closes Comm and the adapters, and the connection to the power supply (its outputs stay as they are)."""
        try:
            self.comm.close()
        finally:
            if self.power is not None:
                self.power.close()

    def __enter__(self) -> "Bench":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
