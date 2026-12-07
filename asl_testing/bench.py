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
periodic sends stopped, registry of the projects cleared, subscribers of the previous test removed, unknown
frames and RX timeout marks dropped, on_reset() of the bench (e.g. the fake UTS forgets what it holds).

Which subscribers belong to a test: the ones added between reset() and end_test(). Everything set up outside
a test (a session fixture, setUpClass, conftest: CommLogger, ErrorLog, Monitor) stays for the run. A test that
starts a service for the whole run registers it: bench.service(CommLogger(comm, path)) (closed by close()).

    bench.reset()                                   # test starts: subscribers from now on belong to it
    ...                                             # test
    bench.end_test()                                # test ends: its subscribers are removed

Benches are registered by name when their module is imported (Bench.find("sim")); load(modules) imports
them. One adapter per bench for now; several adapters come with the routing of channels to adapters
(DESIGN.md design 7 step 3). Instruments and DUT: design 8, later.

The bench connects Comm to the trace (asl_testing/trace.py) once at open: actions and link problems of a
test are recorded without code in the test.

Shared bench of a test run (pytest plugin and the unittest base use the same one):
    use_bench("lab1", ["benches.sim", "benches.lab1"])   # pytest: from --bench and asl_benches
    shared_bench()                                       # opened at the first call; ASL_BENCH / ASL_BENCHES
    close_shared_bench()                                 # if use_bench was not called
"""

__author__ = "İsmail Baysal"

import atexit
import importlib
import logging
import os
import threading
import warnings
from typing import Iterable, Optional, Sequence

from asl_testing import trace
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
            raise KeyError(f"no bench {name!r}; known: {', '.join(sorted(Bench._registry)) or 'none'} "
                           f"(benches are known once their module is imported: Bench.load)") from None

    @staticmethod
    def load(modules: Iterable[str]) -> None:
        """Imports the modules of the benches (e.g. "benches.sim"), so they are registered by name."""
        for module in modules:
            importlib.import_module(module)

    def __init__(self, logger=None):
        self.log = logger or logging.getLogger(__name__)
        self.logger = logger
        self.comm: Optional[Comm] = None
        self.adapters_by_name: dict[str, Adapter] = {}
        self._problems: list = []
        self._lock = threading.Lock()
        self._own: set = set()                              # subscribers kept by reset (bench, keep, service)
        self._before_test: Optional[set] = None             # subscribers at reset(); None: no test running
        self._services: list = []                           # closed by close() (bench.service)
        self.threads: set = set()                           # threads started by open() (reading, watchdog)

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
        before = set(threading.enumerate())
        comm.open()
        self.threads = set(threading.enumerate()) - before
        self.comm = comm
        self._own = {comm.subscribe(LinkError, self._problem), comm.subscribe(RxOverflow, self._problem)}
        self._own |= {comm.subscribe(kind, trace.on_event) for kind in trace.EVENTS}
        comm.action_listeners.append(trace.on_action)
        self.log.info("bench %s opened: %s", self.name or type(self).__name__, ", ".join(self.adapters_by_name))
        return self

    def close(self) -> None:
        """Stops the periodic sends and closes Comm (and the adapter)."""
        if self.comm is None:
            return
        self.comm.stop_all()
        self.comm.close()
        self.comm = None
        for svc in reversed(self._services):                # after comm.close(): queued events are written
            svc.close()
        self._services.clear()
        self.log.info("bench %s closed", self.name or type(self).__name__)

    def __enter__(self) -> "Bench":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------------------------------------------------------- between tests

    def reset(self) -> None:
        """Clean state for the next test on the same opened Comm (see the module docstring)."""
        comm = self.comm
        self.end_test()                                     # the previous test did not call it: do it now
        comm.stop_all()
        for project in self.projects:
            project.clear_registry()
        comm.dispatcher.unknown.clear()
        comm.rx.reset()
        self.on_reset()
        with self._lock:
            self._problems.clear()
        self._before_test = set(comm.bus.subscribers())

    def end_test(self) -> None:
        """Removes the subscribers added since reset() (the test's own); the ones from before stay.
        No test running (no reset since the last end_test): nothing."""
        if self._before_test is None or self.comm is None:
            return
        bus = self.comm.bus
        for sub in bus.subscribers():
            if sub not in self._before_test and sub not in self._own:
                bus.unsubscribe(sub)
        self._before_test = None

    def keep(self, subscriber) -> None:
        """A subscriber that end_test() does not remove, even if a test added it."""
        self._own.add(subscriber)

    def service(self, svc):
        """A service for the whole run (CommLogger, ErrorLog ...): its subscriptions are kept, close() closes it
        after Comm. Returns svc: log = bench.service(CommLogger(bench.comm, "traffic.csv"))."""
        for sub in getattr(svc, "subscriptions", ()):
            self.keep(sub)
        self._services.append(svc)
        return svc

    def flush(self, timeout: float = 1.0) -> bool:
        """Waits until the subscribers have handled the events so far (before the records of a test are read)."""
        return self.comm.bus.flush(timeout) if self.comm is not None else True

    def warn_problems(self, test_name: str) -> None:
        """A warning for the LinkError / RxOverflow events since reset() (they do not fail the test)."""
        problems = self.problems()
        if problems:
            names = ", ".join(f"{type(ev).__name__} {getattr(ev, 'channel', '')}" for ev in problems[:5])
            warnings.warn(f"{test_name}: {len(problems)} link problems during the test: {names}", stacklevel=2)

    def problems(self) -> list:
        """LinkError and RxOverflow events since the last reset(), oldest first."""
        with self._lock:
            return list(self._problems)

    def _problem(self, event) -> None:
        with self._lock:
            self._problems.append(event)


# ---------------------------------------------------------------- shared bench of a test run

_shared: Optional[Bench] = None
_choice: Optional[tuple[str, tuple[str, ...]]] = None


def use_bench(name: str, modules: Iterable[str] = (), default: bool = False) -> None:
    """Selects the bench of the run (before the first shared_bench()); the modules are imported.

    default=True: only if nothing selected it yet (pytest --bench, ASL_BENCH), e.g. the default of a project
    for plain unittest runs.
    """
    global _choice
    if default and (_choice is not None or os.environ.get("ASL_BENCH")):
        return
    _choice = (name, tuple(modules))


def shared_bench() -> Bench:
    """The opened bench of the run: opened at the first call (closed by close_shared_bench or at exit).

    Selected by use_bench(); otherwise by the environment: ASL_BENCH (name), ASL_BENCHES (modules, separated
    by spaces or commas).
    """
    global _shared
    if _shared is None:
        name, modules = _choice or (os.environ.get("ASL_BENCH", ""),
                                    tuple(os.environ.get("ASL_BENCHES", "").replace(",", " ").split()))
        if not name:
            raise RuntimeError("no bench selected: pytest --bench=<name>, or ASL_BENCH=<name> (and ASL_BENCHES)")
        Bench.load(modules)
        _shared = Bench.find(name)().open()
        atexit.register(close_shared_bench)
    return _shared


def opened_bench() -> Optional[Bench]:
    """The shared bench if it is opened, else None (does not open it)."""
    return _shared


def close_shared_bench() -> None:
    global _shared
    if _shared is not None:
        _shared.close()
        _shared = None
