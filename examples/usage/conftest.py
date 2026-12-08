"""Kullanım örnekleri demo bench'te koşar (simülasyon + motor düğümü); --bench başka bir bench verirse o kullanılır."""

import pytest

from asl_testing.bench import use_bench


@pytest.hookimpl(trylast=True)              # asl_testing eklentisinden sonra: --bench=sim (pytest.ini) yerine demo
def pytest_configure(config):
    if config.getoption("--bench") in (None, "sim"):
        use_bench("demo", ["benches.sim", "benches.demo"])
