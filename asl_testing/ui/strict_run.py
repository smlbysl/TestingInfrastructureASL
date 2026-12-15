"""Strict mode for one run started from asl-ui (its "strict" box): pytest -p asl_testing.ui.strict_run.
Other runs take it from the settings ([tool.asl] strict / the station file)."""

from asl_testing.testing import strict


def pytest_configure(config):
    strict.enable()                         # before the test files are imported (@spec)
