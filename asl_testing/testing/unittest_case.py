"""BenchTestCase: unittest with the bench, the same as the pytest fixtures do.

    class TestCommands(BenchTestCase):
        station, channels, projects = "stations/sim.toml", MyChannels, [ProjectBase]

        def test_speed(self):
            self.bench.comm.send(speed_cmd)

The registered message objects stay as they are when the bench opens (e.g. those of lib/icd/instances.py), as in the
pytest fixture; a project that wants a clean registry calls clear_registry() itself.
One bench per station for the whole run (opened by the first class, closed when Python exits, or by close_benches(),
e.g. in tearDownModule of a module), like the session fixture of pytest. setUpClass: bench.begin_suite(cls) (its @after_event happens here); setUp: bench.begin_test(self)
(its @rules, its @precondition); tearDown / tearDownClass end them. Put the three settings in one base class of the
project, and the test classes inherit them.
"""

__author__ = "İsmail Baysal"

import atexit
import unittest
from pathlib import Path

_benches: dict = {}


def shared_bench(station, channels, projects, log_dir=None, rules=None, variants=None):
    """The open bench of a station (opened once; closed at exit). log_dir: the run files (Bench).
    rules: the rules of every test, a list or a function that returns one (Bench(rules=...)).
    variants: the variants of the device (Bench(variants=...))."""
    from asl_testing.bench.bench import Bench
    from asl_testing.ui.inbench import current_bench

    inside = current_bench()                    # asl-ui: the run is inside the bench open in the interface
    if inside is not None:
        return inside
    key = str(Path(station).resolve()) if isinstance(station, (str, Path)) else id(station)
    bench = _benches.get(key)
    if bench is None:
        bench = Bench(station, channels, projects, rules=rule_list(rules), log_dir=log_dir, variants=variants)
        bench.open()
        atexit.register(bench.close)
        _benches[key] = bench
    return bench


def rule_list(rules) -> list:
    """rules as a list: None, a list, or a function that returns one (called once per bench)."""
    if rules is None:
        return []
    if callable(rules) and not hasattr(rules, "on_event"):     # a function, not a single rule
        rules = rules()
    return list(rules)


def close_benches() -> None:
    """Closes the shared benches (the next BenchTestCase opens a new one)."""
    while _benches:
        _, bench = _benches.popitem()
        atexit.unregister(bench.close)
        bench.close()


class BenchTestCase(unittest.TestCase):
    station = None
    channels = None
    projects: list = []
    log_dir = None                      # e.g. "logs/runs": one folder per run, traffic.csv + errors.log
    rules = None                        # the rules of every test: a list, or a function that returns one
    variants = None                     # name -> "module:Class" for a device with variants (Bench(variants=...))
    bench = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.station is None:
            raise TypeError(f"{cls.__name__}: give station, channels and projects (class attributes)")
        # the attribute as written (a function given as `rules = project_rules` would be a method on cls)
        rules = next((k.__dict__["rules"] for k in cls.__mro__ if "rules" in k.__dict__), None)
        rules = rules.__func__ if isinstance(rules, staticmethod) else rules
        cls.bench = shared_bench(cls.station, cls.channels, cls.projects, cls.log_dir, rules, cls.variants)
        # In the bench of asl-ui the pytest fixtures of the project may have begun the suite / test already
        # (the same bench): then they end it too.
        cls._own_suite = not _inside(cls.bench, "suite")
        if cls._own_suite:
            cls.bench.begin_suite(cls)

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "_own_suite", True):
                cls.bench.end_suite()
        finally:
            super().tearDownClass()

    def setUp(self):
        super().setUp()
        self._own_test = not _inside(self.bench, "test")
        if self._own_test:
            self.bench.begin_test(self)

    def tearDown(self):
        try:
            if getattr(self, "_own_test", True):
                self.bench.end_test()
        finally:
            super().tearDown()


def _inside(bench, kind: str) -> bool:
    """A suite / test of the bench has begun already (and not ended)."""
    scopes = getattr(bench, "_scopes", None) or []
    return bool(scopes) and scopes[-1].kind == kind
