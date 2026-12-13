"""Shared bench of a test run (the pytest plugin and the unittest base use the same one) and the station of the run.

    use_bench("lab1", ["benches.sim", "benches.lab1"])   # pytest: from --bench and asl_benches
    shared_bench()                                       # opened at the first call; ASL_BENCH / ASL_BENCHES
    close_shared_bench()                                 # if use_bench was not called
    use_station("lab2")                                  # pytest --station; else ASL_STATION

The state of the run is kept here, apart from the Bench class (asl_testing/bench.py), which re-exports these.
"""

__author__ = "İsmail Baysal"

import atexit
import os
from typing import TYPE_CHECKING, Callable, Iterable, Optional

from asl_testing.station.file import default_station

if TYPE_CHECKING:
    from asl_testing.bench import Bench


_shared: Optional["Bench"] = None
_choice: Optional[tuple] = None
_on_open: list = []                                        # when_opened() functions
_run = {"station": None, "folder": None, "check": True}     # use_station() of the run (pytest --station ...)


def use_station(name=None, folder=None, check: bool = True) -> None:
    """Station file of the run (pytest --station, --stations-dir, --no-station-check); without a name the
    environment decides (ASL_STATION, ASL_STATIONS, ASL_STATION_CHECK=0)."""
    _run.update(station=name, folder=folder, check=check)


def run_station():
    """Station of the run: use_station(), else ASL_STATION, else None."""
    return _run["station"] or os.environ.get("ASL_STATION") or None


def use_bench(name, modules: Iterable[str] = (), default: bool = False) -> None:
    """Selects the bench of the run (before the first shared_bench()): a name (the modules are imported) or a
    Bench class (unittest: use_bench(Lab2Bench); its station: ASL_STATION or its class default).

    default=True: only if nothing selected it yet (pytest --bench, ASL_BENCH), e.g. the default of a project
    for plain unittest runs.
    """
    global _choice
    if default and (_choice is not None or os.environ.get("ASL_BENCH")):
        return
    _choice = (name, tuple(modules))


def shared_bench() -> "Bench":
    """The opened bench of the run: opened at the first call (closed by close_shared_bench or at exit).

    Selected by: use_bench(BenchClass); else a station file (pytest --station, ASL_STATION): its bench or a
    plain Bench; else use_bench(name) / ASL_BENCH (name), ASL_BENCHES (modules, separated by spaces or commas).
    """
    from asl_testing.bench import Bench
    global _shared
    if _shared is None:
        _shared = _open_selected(Bench)
        atexit.register(close_shared_bench)
        for fn in list(_on_open):
            fn(_shared)
    return _shared


def _open_selected(Bench) -> "Bench":
    name, modules = _choice or (os.environ.get("ASL_BENCH", ""),
                                tuple(os.environ.get("ASL_BENCHES", "").replace(",", " ").split()))
    if isinstance(name, type):                              # use_bench(Lab2Bench)
        return name().open()
    station = run_station()
    if station:                                             # a station file: its bench (or a plain Bench)
        Bench.load(modules)
        return Bench.for_station(station).open()
    station = default_station()                             # [tool.asl] station of pyproject.toml
    if station and not name:
        Bench.load(modules)
        return Bench.for_station(station).open()
    if not name:
        raise RuntimeError("no bench selected: pytest --bench=<name> / --station=<name>, or ASL_BENCH=<name> "
                           "(and ASL_BENCHES)")
    Bench.load(modules)
    return Bench.find(name)().open()


def when_opened(fn: Callable[["Bench"], None]) -> None:
    """fn(bench) right after the shared bench is opened (at once if it is open already), e.g. a run report that
    adds its traffic logger (asl_testing.unittest_report)."""
    _on_open.append(fn)
    if _shared is not None:
        fn(_shared)


def forget_when_opened(fn) -> None:
    if fn in _on_open:
        _on_open.remove(fn)


def opened_bench() -> Optional["Bench"]:
    """The shared bench if it is opened, else None (does not open it)."""
    return _shared


def close_shared_bench() -> None:
    global _shared
    if _shared is not None:
        _shared.close()
        _shared = None
