"""One Bench for the run; ASL_STATION picks the desk, and with it the variant (default: sim_a)."""

__author__ = "İsmail Baysal"

import os
from pathlib import Path

import pytest

from asl_testing import Bench
from asl_testing.ui.inbench import current_bench
from projects.variant_example import conditions  # noqa: F401  (defines "off" and "powerup")
from projects.variant_example.channels import Channels
from projects.variant_example.header import ProjectBase
from projects.variant_example.rules import project_rules
from projects.variant_example.variants import VARIANTS

STATION = Path(os.environ.get("ASL_STATION") or Path(__file__).resolve().parents[1] / "stations" / "sim_a.toml")
PROJECTS = [ProjectBase]


@pytest.fixture(scope="session")
def bench():
    shared = current_bench()
    if shared is not None:
        yield shared
        return
    with Bench(STATION, Channels, PROJECTS, rules=project_rules(), variants=VARIANTS,
               log_dir=os.environ.get("ASL_LOG_DIR")) as b:
        yield b


@pytest.fixture
def signals(bench):
    return bench.signals


@pytest.fixture(scope="class", autouse=True)
def each_class(bench, request):
    with bench.suite(request.cls):
        yield


@pytest.fixture(autouse=True)
def each_test(bench, each_class, request):
    with bench.test(request.node):
        yield
