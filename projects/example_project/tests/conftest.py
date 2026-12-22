"""pytest: one Bench for the whole run, from the station file written here.

Change STATION to run the same tests on another desk (stations/lab1.toml for the real one).
Every test runs in bench.test(): what it starts, subscribes, filters or sets on the power is taken back at its end.
Checks (asl_testing.testing.verify) are logged by asl_testing.testing.log; to write them in another format, one line here:
    log.use(ExpansionSink(logger))              # EXPECTED / ACTUAL / RESULT on your logger
Soft failures make a test FAILED through the plugin in pytest.ini (-p asl_testing.testing.pytest_plugin).
"""

__author__ = "İsmail Baysal"

import os
from pathlib import Path

import pytest

from asl_testing import Bench
from asl_testing.ui.inbench import current_bench
import projects.example_project.conditions  # noqa: F401  (@precondition_def / @event_def of the project)
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.rules import project_rules

ROOT = Path(__file__).resolve().parents[3]
# ASL_STATION / ASL_LOG_DIR: given by asl-ui when it starts the run (the station selected there); else these.
STATION = Path(os.environ.get("ASL_STATION") or ROOT / "stations" / "sim.toml")
LOG_DIR = Path(os.environ.get("ASL_LOG_DIR") or ROOT / "logs" / "runs")
PROJECTS = [ProjectBase]


@pytest.fixture(scope="session")
def bench():
    """Opened bench (adapters + Comm); closed when the run ends. Run from asl-ui while its bench is open: that bench."""
    shared = current_bench()
    if shared is not None:
        yield shared                                # it belongs to the interface: not closed here
        return
    for project in PROJECTS:
        project.clear_registry()
    # log_dir: one folder per run, logs/runs/<date_time>_<station>/traffic.csv + errors.log
    # rules: every test; the same list as [tool.asl] rules, so the bench of asl-ui checks them too
    with Bench(STATION, MyChannels, PROJECTS, rules=project_rules(), log_dir=LOG_DIR) as b:
        yield b


@pytest.fixture(scope="class", autouse=True)
def each_class(bench, request):
    """Per test class (or module, for function tests): its @after_event happens here, once; what the class sets up
    is taken back at its end."""
    with bench.suite(request.cls):
        yield


@pytest.fixture(autouse=True)
def each_test(bench, each_class, request):
    """Per test: bench.begin_test(test) before (its @rules and @precondition too), bench.end_test() after."""
    with bench.test(request.node):
        yield
