"""pytest: one Bench for the whole run, from the station file written here.

Change STATION to run the same tests on another desk (stations/lab1.toml for the real one).
Every test runs in bench.test(): what it starts, subscribes, filters or sets on the power is taken back at its end.
Checks (asl_testing.testing.verify) are logged by asl_testing.testing.log; to write them in another format, one line here:
    log.use(ExpansionSink(logger))              # EXPECTED / ACTUAL / RESULT on your logger
Soft failures make a test FAILED through the plugin in pytest.ini (-p asl_testing.testing.pytest_plugin).
"""

__author__ = "İsmail Baysal"

from pathlib import Path

import pytest

from asl_testing import Bench
import projects.example_project.conditions  # noqa: F401  (@precondition_def / @event_def of the project)
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase

ROOT = Path(__file__).resolve().parents[3]
STATION = ROOT / "stations" / "sim.toml"
PROJECTS = [ProjectBase]


@pytest.fixture(scope="session")
def bench():
    """Opened bench (adapters + Comm); closed when the run ends."""
    for project in PROJECTS:
        project.clear_registry()
    # log_dir: one folder per run, logs/runs/<date_time>_<station>/traffic.csv + errors.log
    with Bench(STATION, MyChannels, PROJECTS, log_dir=ROOT / "logs" / "runs") as b:   # rules=[...]: every test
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
