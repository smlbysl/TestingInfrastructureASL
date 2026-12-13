"""Kullanım örnekleri demo bench'te koşar (simülasyon + motor düğümü); --station başka bir istasyon / bench verirse o kullanılır.

Bir pytest koşusu tek bench açar. Bu klasör başka testlerle birlikte koşulursa (ör. `pytest tests examples/usage`)
bench'i bütün koşu için değiştirmez: örnekler o zaman atlanır ("pytest examples/usage" ile ayrı koşun).
"""

from pathlib import Path

import pytest

from asl_testing.bench import use_bench

HERE = Path(__file__).resolve().parent


def _only_here(config) -> bool:
    """True if every path of the command line is in this folder (the demo bench may be the bench of the run)."""
    paths = [Path(str(a).split("::")[0]).resolve() for a in (config.args or [])]
    return bool(paths) and all(p == HERE or HERE in p.parents for p in paths)


def _default_bench(config) -> bool:
    return config.getoption("--station") in (None, "sim")


@pytest.hookimpl(trylast=True)              # asl_testing eklentisinden sonra: [tool.asl] station (sim) yerine demo
def pytest_configure(config):
    if _default_bench(config) and _only_here(config):
        use_bench("demo", ["benches.sim", "benches.demo"])


def pytest_collection_modifyitems(config, items):
    if not _default_bench(config) or _only_here(config):
        return
    skip = pytest.mark.skip(reason="usage examples run on the demo bench: pytest examples/usage")
    for item in items:
        if HERE in Path(str(item.fspath)).resolve().parents:
            item.add_marker(skip)
