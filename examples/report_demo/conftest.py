"""The bench of the example project, and a step / soft_step as a project has them in its own conftest.

A project that uses the step of pytest-reporter-html (or a soft_step made with it) needs nothing here: the pytest
plugin follows those steps. A step written by hand tells its begin and end with log.step_begin() / log.step_end().
"""

__author__ = "İsmail Baysal"

from contextlib import contextmanager

import pytest

from asl_testing import log
from asl_testing.testing import verify
from projects.example_project.tests.conftest import bench, each_class, each_test  # noqa: F401  (fixtures)


@contextmanager
def _step(title, soft):
    error = ""
    log.step_begin(title)
    try:
        yield
    except AssertionError as e:
        error = str(e)
        if not soft:
            raise
        verify.add_soft(log.Check(title, "step", "", "", False, True, error))
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        raise
    finally:
        log.step_end(error)


@pytest.fixture
def step():
    return lambda title: _step(title, soft=False)


@pytest.fixture
def soft_step():
    return lambda title: _step(title, soft=True)
