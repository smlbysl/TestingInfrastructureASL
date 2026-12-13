"""Fixture'lar asl_testing eklentisinden: bench, comm, adapter, rules, dut. Burada yalnızca 'sim' işareti."""

import pytest


@pytest.fixture
def sim(bench):
    """Simüle DUT'u olan bench (sim istasyonu, hand-sim); gerçek istasyonda bu testler atlanır."""
    if bench.device is None:
        pytest.skip("simüle DUT yok: --station=sim ya da --station=hand-sim")
    return bench.device
