"""pytest: one Bench for the whole run, from the station file written here.

Change STATION to run the same tests on another desk (stations/lab1.toml for the real one).
"""

__author__ = "İsmail Baysal"

from pathlib import Path

import pytest

from asl_testing import Bench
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
    with Bench(STATION, MyChannels, PROJECTS) as b:
        yield b
