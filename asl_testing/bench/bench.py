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
are. Nothing else is on the bench for now (no DUT, rules or report).

Per test: what a test adds is taken back at its end, so tests do not touch each other.

    with bench.test():              # = bench.begin_test() ... bench.end_test()
        bench.comm.start(heartbeat)
        bench.comm.on_receive(status, handler)

    begin_test()    notes the periodic sends and the subscribers running now; clears the rx history of every
                    message and comm.unknown; from now on filters and power values are noted before a change;
                    a packet that fails its check (checksum, length, size) is a soft check failure (verify.record),
                    an RX timeout a warning (asl_testing.testing.log)
    end_test()      stops the periodic sends started in the test, removes the subscribers added in the test,
                    puts back the filters of the channels changed in the test and the power values set in the test;
                    last, the soft failures left raise one AssertionError (verify.raise_soft: unittest tearDown =
                    FAIL; with pytest -p asl_testing.testing.pytest_plugin they are raised already after the test body)

Only the test scope: what runs before begin_test (setUpClass, a fixture) stays. Not put back: the adapters' buffers
(the history is cleared instead), the power on / off, a DUT.
Without a bench: Comm(Station.load(path).adapters(MyChannels), projects).
"""

__author__ = "İsmail Baysal"

from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Sequence, Union

from asl_testing.adapter.set import AdapterSet
from asl_testing.testing import log, verify
from asl_testing.comm import Comm
from asl_testing.events.types import InvalidReceived, RxTimeout
from asl_testing.message.base import BaseMessageStructure
from asl_testing.bench.power import PsuPower
from asl_testing.bench.station import Station


class Bench:
    def __init__(self, station: Union[str, Path, Station], channels, projects: Sequence[type[BaseMessageStructure]],
                 logger=None):
        self.station: Station = station if isinstance(station, Station) else Station.load(station)
        self.adapters: AdapterSet = self.station.adapters(channels)
        self.comm = Comm(self.adapters, projects, logger=logger)
        self.power: Optional[PsuPower] = self.station.power()
        self._running: list = []                    # periodic sends before the test
        self._subscribers: list = []                # subscribers before the test
        self._checks: list = []                     # the bad packet / RX timeout subscribers of the test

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

    # ---------------------------------------------------------------- per test

    def begin_test(self) -> None:
        """Notes what runs now and clears the received history; see the module doc."""
        comm = self.comm
        self._running = comm.tx.running()
        self._subscribers = comm.bus.subscribers()
        for project in comm.projects:
            for reg in project.families():
                for msg in list(reg.all):
                    if msg.rx_history is not None:
                        msg.rx_history.clear()
        comm.dispatcher.unknown.clear()
        self.adapters.mark_filters()
        if self.power is not None:
            self.power.begin_test()
        verify.take_soft_failures()                         # not this test's
        self._checks = [comm.subscribe(InvalidReceived, self._bad_packet),   # after the note: end_test removes them
                        comm.subscribe(RxTimeout, self._rx_timeout)]

    def end_test(self) -> None:
        """Takes back what the test added; every step runs, the first error is raised at the end."""
        comm = self.comm
        steps = [
            self._stop_checks,
            lambda: [comm.stop(m) for m in comm.tx.running() if not any(m is r for r in self._running)],
            lambda: [comm.bus.unsubscribe(s) for s in comm.bus.subscribers() if s not in self._subscribers],
            self.adapters.restore_filters,
        ]
        if self.power is not None:
            steps.append(self.power.end_test)
        steps.append(verify.raise_soft)
        error = None
        for step in steps:
            try:
                step()
            except Exception as exc:
                error = error or exc
        self._running, self._subscribers = [], []
        if error is not None:
            raise error

    def _stop_checks(self) -> None:
        """Removes the packet / timeout subscribers after the events they have queued (so none is lost)."""
        checks, self._checks = self._checks, []
        for sub in checks:
            self.comm.bus.unsubscribe(sub)
        for sub in checks:
            sub.join(timeout=1.0)

    @staticmethod
    def _bad_packet(event: InvalidReceived) -> None:
        verify.record(f"Packet check {type(event.message).__name__} on {event.channel}", "valid packet",
                      event.raw.hex(" "), False, op="is", soft=True)

    @staticmethod
    def _rx_timeout(event: RxTimeout) -> None:
        log.warning(f"RX timeout {type(event.message).__name__}: no packet for {event.age:.3f} s")

    @contextmanager
    def test(self):
        """with bench.test(): ... = begin_test(), the body, end_test() (also when the body fails)."""
        self.begin_test()
        try:
            yield self
        finally:
            self.end_test()

    def __enter__(self) -> "Bench":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
