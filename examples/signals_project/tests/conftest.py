"""Fixture'lar asl_testing eklentisinden: bench, comm, signals, dut, rules. Burada yalnızca 'sim'."""

import pytest


@pytest.fixture
def sim(bench):
    """Simüle DUT'u olan bench (sim_a, sim_b); gerçek istasyonda bu testler atlanır."""
    if bench.device is None:
        pytest.skip("simüle DUT yok: --station=sim_a ya da sim_b")
    return bench.device
