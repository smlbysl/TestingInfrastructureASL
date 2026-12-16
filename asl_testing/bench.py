"""Bench: the station of a desk and the Comm built on it; open and close.

    bench = Bench("stations/lab1.toml", MyChannels, [ProjectBase])
    bench.open()                    # builds nothing new: opens the adapters (through Comm) and the threads
    bench.comm.send(cmd)
    bench.close()

    with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
        ...

The adapters are built when the bench is made (a wrong station file fails at once, before anything opens).
Nothing else is on the bench for now (no power supply, DUT, rules, report or reset per test).
Without a bench: Comm(Station.load(path).adapters(MyChannels), projects).
"""

__author__ = "İsmail Baysal"

from pathlib import Path
from typing import Sequence, Union

from asl_testing.adapter.set import AdapterSet
from asl_testing.comm import Comm
from asl_testing.message.base import BaseMessageStructure
from asl_testing.station import Station


class Bench:
    def __init__(self, station: Union[str, Path, Station], channels, projects: Sequence[type[BaseMessageStructure]],
                 logger=None):
        self.station: Station = station if isinstance(station, Station) else Station.load(station)
        self.adapters: AdapterSet = self.station.adapters(channels)
        self.comm = Comm(self.adapters, projects, logger=logger)

    def open(self) -> None:
        """Opens Comm: the adapters start reading, the TX and watchdog threads start."""
        self.comm.open()

    def close(self) -> None:
        """Closes Comm and the adapters."""
        self.comm.close()

    def __enter__(self) -> "Bench":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
