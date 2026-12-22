"""Tests run inside the bench open in asl-ui (Bench → Etkileşimli), instead of opening a bench of their own.

The interface's bench (asl_testing.ui.bench_worker) runs pytest in its own process with pytest.main(); while it does,
current_bench() answers that bench. The project's `bench` fixture (and BenchTestCase) take it when there is one:

    @pytest.fixture(scope="session")
    def bench():
        shared = current_bench()            # asl-ui: the run is inside the bench open in the interface
        if shared is not None:
            yield shared                    # not closed here: it belongs to the interface
            return
        with Bench(STATION, Channels, PROJECTS, log_dir=LOG_DIR) as b:
            yield b

From VS Code or a terminal current_bench() is None and nothing changes. Every test still runs in bench.test():
what the test starts is taken back at its end; what the page started before stays (a periodic the test stops stays
stopped). Test files and conftest files are loaded again for every run, the project's modules (messages, channels,
nodes) are not: after changing those, close and open the bench.
"""

from __future__ import annotations

__author__ = "İsmail Baysal"

import os
import sys
import threading
from pathlib import Path
from typing import Optional

_bench = None
_stop = threading.Event()


def current_bench():
    """The bench of asl-ui while a run goes inside it; else None."""
    return _bench


def _is_test_module(module) -> bool:
    name = Path(getattr(module, "__file__", "") or "").name
    return name == "conftest.py" or (name.startswith("test_") and name.endswith(".py")) or name.endswith("_test.py")


def forget_test_modules(root: Path) -> list:
    """Drops the test and conftest modules of the project from sys.modules, so the next run reads them again."""
    root = Path(root).resolve()
    gone = []
    for name, module in list(sys.modules.items()):
        file = getattr(module, "__file__", None)
        if not file or not _is_test_module(module):
            continue
        try:
            if root in Path(file).resolve().parents:
                del sys.modules[name]
                gone.append(name)
        except (OSError, ValueError):
            continue
    return gone


class _StopPlugin:
    """Stops the session after the test that is running when the page asks (teardowns run)."""

    def pytest_runtest_teardown(self, item):
        if _stop.is_set():
            item.session.shouldstop = "stopped from asl-ui"

    def pytest_collection_finish(self, session):
        if _stop.is_set():
            session.shouldstop = "stopped from asl-ui"


def stop() -> None:
    _stop.set()


def run(bench, root: Path, args: list, out) -> int:
    """pytest.main(args) in this process with current_bench() = bench; its output goes to out (a text stream)."""
    global _bench
    import pytest                                           # noqa: PLC0415
    forget_test_modules(root)
    _stop.clear()
    saved_stdout, saved_cwd = sys.stdout, os.getcwd()
    _bench = bench
    try:
        os.chdir(root)
        sys.stdout = out
        return int(pytest.main(["-p", "no:cacheprovider", *args], plugins=[_StopPlugin()]))
    finally:
        sys.stdout = saved_stdout
        os.chdir(saved_cwd)
        _bench = None


__all__ = ["current_bench", "forget_test_modules", "run", "stop"]
