"""Shared bench of a test run (the pytest plugin and the unittest base use the same one) and the station of the run.

    use_station("lab2")                                  # pytest --station; else ASL_STATION
    shared_bench()                                       # opened at the first call
    close_shared_bench()
    use_bench(Lab2Bench)                                 # Python: a Bench class (or a name of [tool.asl] benches)

What is selected (one selector, asl_testing/station/settings.py): use_bench(...) from Python; else pytest --station /
ASL_STATION; else [tool.asl] station. The name is a station file (stations/<name>.toml or a path): its bench or a
plain Bench; or else the name of a Bench class of [tool.asl] benches (registered by name on import).

The state of the run is kept here, apart from the Bench class (asl_testing/bench/bench.py), which re-exports these.
"""

__author__ = "İsmail Baysal"

import atexit
import os
from typing import TYPE_CHECKING, Callable, Iterable, Optional

from asl_testing.station.file import default_station

if TYPE_CHECKING:
    from asl_testing.bench.bench import Bench


_shared: Optional["Bench"] = None
_choice: Optional[tuple] = None
_on_open: list = []                                        # when_opened() functions
_run = {"station": None}                                   # use_station() of the run (pytest --station)


def use_station(name=None) -> None:
    """Station (or bench name) of the run, from pytest --station; without a name ASL_STATION decides."""
    _run.update(station=name)


def run_station():
    """Selection of the run: use_station(), else ASL_STATION, else None (then [tool.asl] station)."""
    return _run["station"] or os.environ.get("ASL_STATION") or None


def selected_name():
    """Name of the run's station or bench: use_station() / ASL_STATION, else [tool.asl] station."""
    return run_station() or default_station()


def run_station_file():
    """The selected name if it is a station file (else None: a bench name or nothing)."""
    from asl_testing.station.settings import is_station_file
    name = selected_name()
    return name if name and is_station_file(name) else None


def use_bench(name, modules: Iterable[str] = (), default: bool = False) -> None:
    """Selects the bench of the run from Python (before the first shared_bench()): a name (the modules are
    imported) or a Bench class (unittest: use_bench(Lab2Bench); its station: ASL_STATION or its class default).

    default=True: only if nothing selected it yet (use_bench, pytest --station, ASL_STATION), e.g. the default
    of a project for plain unittest runs.
    """
    global _choice
    if default and (_choice is not None or run_station()):
        return
    _choice = (name, tuple(modules))


def shared_bench() -> "Bench":
    """The opened bench of the run: opened at the first call (closed by close_shared_bench or at exit).

    Selected by: use_bench(BenchClass); else the name of pytest --station / ASL_STATION / use_bench(name) /
    [tool.asl] station: a station file (its bench or a plain Bench) or a Bench name of [tool.asl] benches.
    """
    from asl_testing.bench.bench import Bench
    global _shared
    if _shared is None:
        _shared = _open_selected(Bench)
        atexit.register(close_shared_bench)
        for fn in list(_on_open):
            fn(_shared)
    return _shared


def _open_selected(Bench) -> "Bench":
    from asl_testing.station.settings import check_environment, project_settings, station_file
    check_environment()
    benches = tuple(project_settings()["benches"])
    name, modules = _choice or ("", ())
    if isinstance(name, type):                              # use_bench(Lab2Bench)
        return name().open()
    name = run_station() or name or default_station()
    if not name:
        raise RuntimeError("no station selected: pytest --station=<name>, ASL_STATION=<name> or [tool.asl] station")
    Bench.load((*benches, *modules))
    station = station_file(name)
    if station is not None:                                 # a station file: its bench (or a plain Bench)
        return Bench.for_station(station).open()
    return Bench.find(name)().open()                        # a Bench class by name


def when_opened(fn: Callable[["Bench"], None]) -> None:
    """fn(bench) right after the shared bench is opened (at once if it is open already), e.g. a run report that
    adds its traffic logger (asl_testing.report.unittest_runner)."""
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
