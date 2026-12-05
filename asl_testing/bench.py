"""Bench: a test station described in one place: projects, adapters, and how they are set up.

The bench says what the station is and how it is opened; the test says what is done. The same test runs on
another bench (simulation, a lab with the real UTS) without a change. A bench does not know pytest.

    class SimBench(Bench):                          # benches/sim.py
        name = "sim"
        projects = [ProjectBase]
        def adapters(self):
            return {"uts": FakeUtsAdapter(channels=MyChannels)}

    bench = SimBench()
    bench.open()                                    # adapter + Comm (the adapter starts reading)
    bench.reset()                                   # before each test: clean state
    bench.comm.send(...)
    problems = bench.problems()                     # after a test: LinkError / RxOverflow during it
    bench.close()

Opened once for a test run (session); reset() gives every test a clean state on the same opened Comm:
periodic sends stopped, registry of the projects cleared, subscribers of the test removed, unknown frames
and RX timeout marks dropped, on_reset() of the bench (e.g. the fake UTS forgets what it holds).

Benches are registered by name (Bench.find("sim")). One adapter per bench for now; several adapters come with
the routing of channels to adapters (DESIGN.md design 7 step 3). Instruments and DUT: design 8, later.
"""

__author__ = "İsmail Baysal"

import logging
import threading
from typing import Optional, Sequence

from asl_testing.adapter.base import Adapter
from asl_testing.comm import Comm
from asl_testing.events.types import LinkError, RxOverflow
from asl_testing.message.base import BaseMessageStructure


class Bench:
    name: str = ""                                          # name to select the bench with (Bench.find)
    projects: Sequence[type[BaseMessageStructure]] = ()
    check_interval: float = 0.01                            # seconds between two RX timeout checks of Comm

    _registry: dict[str, type["Bench"]] = {}

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.name:
            Bench._registry[cls.name] = cls

    @classmethod
    def find(cls, name: str) -> type["Bench"]:
        """Bench class registered under name; KeyError lists the known names."""
        try:
            return Bench._registry[name]
        except KeyError:
            raise KeyError(f"no bench {name!r}; known: {', '.join(sorted(Bench._registry)) or 'none'}") from None

    def __init__(self, logger=None):
        self.log = logger or logging.getLogger(__name__)
        self.logger = logger
        self.comm: Optional[Comm] = None
        self.adapters_by_name: dict[str, Adapter] = {}
        self._problems: list = []
        self._lock = threading.Lock()
        self._own: set = set()                              # subscribers of the bench (kept by reset)

    # ---------------------------------------------------------------- to be written by a bench

    def adapters(self) -> dict[str, Adapter]:
        """Adapters of the station by name, created here (settings in their constructors)."""
        raise NotImplementedError(f"{type(self).__name__}.adapters()")

    def on_reset(self) -> None:
        """Called by reset() after the common clean up; a bench adds its own (default: nothing)."""

    # ---------------------------------------------------------------- open and close

    @property
    def adapter(self) -> Adapter:
        """The adapter of the bench."""
        return self.comm.adapter

    def open(self) -> "Bench":
        """Creates the adapters and Comm and opens Comm (the adapter starts reading). Opened already: nothing."""
        if self.comm is not None:
            return self
        adapters = self.adapters()
        if len(adapters) != 1:
            raise NotImplementedError(f"{type(self).__name__}: {len(adapters)} adapters; one adapter per bench "
                                      f"until channels are routed to adapters (design 7 step 3)")
        self.adapters_by_name = dict(adapters)
        comm = Comm(next(iter(adapters.values())), self.projects, poll_interval=self.check_interval,
                    logger=self.logger)
        comm.open()
        self.comm = comm
        self._own = {comm.subscribe(LinkError, self._problem), comm.subscribe(RxOverflow, self._problem)}
        self.log.info("bench %s opened: %s", self.name or type(self).__name__, ", ".join(self.adapters_by_name))
        return self

    def close(self) -> None:
        """Stops the periodic sends and closes Comm (and the adapter)."""
        if self.comm is None:
            return
        self.comm.stop_all()
        self.comm.close()
        self.comm = None
        self.log.info("bench %s closed", self.name or type(self).__name__)

    def __enter__(self) -> "Bench":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------------------------------------------------------- between tests

    def reset(self) -> None:
        """Clean state for the next test on the same opened Comm (see the module docstring)."""
        comm = self.comm
        comm.stop_all()
        for project in self.projects:
            project.clear_registry()
        for sub in comm.bus.subscribers():
            if sub not in self._own:
                comm.bus.unsubscribe(sub)
        comm.dispatcher.unknown.clear()
        comm.rx.reset()
        self.on_reset()
        with self._lock:
            self._problems.clear()

    def problems(self) -> list:
        """LinkError and RxOverflow events since the last reset(), oldest first."""
        with self._lock:
            return list(self._problems)

    def _problem(self, event) -> None:
        with self._lock:
            self._problems.append(event)
