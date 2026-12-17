"""Bench: the station of a desk, the Comm built on it, its rules; open and close; the scopes of a run.

    bench = Bench("stations/lab1.toml", MyChannels, [ProjectBase], rules=[Periodic(status, 0.1)])
    bench.open()                    # builds nothing new: opens the adapters (through Comm) and the threads
    bench.comm.send(cmd)
    bench.power.on()                # the power supply of [power] (None if the station has none)
    bench.rules.add(...)            # the rules (asl_testing.testing.rules); integrity rules are always there
    bench.node("motor")             # a simulated unit of [nodes] (asl_testing/bench/node.py)
    bench.dut.ensure()              # the device under test of [dut] (asl_testing/bench/dut.py), None without
    bench.close()

    with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
        ...

The adapters and the power are built when the bench is made (a wrong station file fails at once, before anything
opens). open() also writes the values of [power.output.N] but switches nothing on; close() leaves the outputs as they
are.

Scopes: what is added in a scope is taken back at its end, so tests (and suites) do not touch each other.

    run      after open(), before the first suite / test     stays until close()
    suite    bench.begin_suite() ... bench.end_suite()         setUpClass / tearDownClass, a class / module fixture
    test     bench.begin_test(test) ... bench.end_test()       setUp / tearDown, an autouse fixture; with bench.test():

    taken back:  periodic sends started, subscribers added, rules added and allow(), filters changed (written back),
                 power values set (written back), attributes set on a node (node.scenario)
    not:         the power on / off, the state of the DUT, the adapters' buffers (begin_test clears the rx histories and comm.unknown)

begin_test(test) also adds the @rules of the test (test = the unittest TestCase, or the pytest request.node) and
starts the rules again. end_test() ends the rules' checks, takes back what the test added, then raises: rule
violations of severity "error" as RuleError (the test is an ERROR), else the soft failures (soft_verify_*, rule
violations "fail") as one AssertionError (FAILED). With pytest -p asl_testing.testing.pytest_plugin the soft failures
are raised already after the test body. Every step runs; the result is decided at the end.

Without a bench: Comm(Station.load(path).adapters(MyChannels), projects).
"""

__author__ = "İsmail Baysal"

from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Sequence, Union

from asl_testing.adapter.set import AdapterSet
from asl_testing.bench.dut import Dut
from asl_testing.bench.node import Node
from asl_testing.bench.power import PsuPower
from asl_testing.bench.station import Station
from asl_testing.comm import Comm
from asl_testing.message.base import BaseMessageStructure
from asl_testing.testing import verify
from asl_testing.testing.rules import (Crc, ExtraBytes, LinkOk, RuleEngine, RuleError, RxTimeoutWarning,
                                       UnknownPacket, rules_of)


def default_rules() -> list:
    """The rules of every bench: integrity of the lines, and the RX watchdog's timeouts as warnings."""
    return [Crc(), ExtraBytes(), UnknownPacket(), LinkOk(), RxTimeoutWarning()]


class _Scope:
    """What runs when a suite / test starts; revert() takes back what was added since."""

    def __init__(self, bench: "Bench", kind: str):
        self.kind = kind
        self.running = bench.comm.tx.running()
        self.subscribers = bench.comm.bus.subscribers()
        self.rules = bench.rules.state()
        bench.adapters.mark_filters()
        if bench.power is not None:
            bench.power.mark()
        self.nodes = {name: node.values() for name, node in bench.nodes.items()}

    def revert(self, bench: "Bench") -> list:
        comm = bench.comm
        steps = [
            lambda: [comm.stop(m) for m in comm.tx.running() if not any(m is r for r in self.running)],
            lambda: [comm.bus.unsubscribe(s) for s in comm.bus.subscribers() if s not in self.subscribers],
            lambda: bench.rules.restore(self.rules),
            bench.adapters.restore_filters,
            lambda: [bench.nodes[name].put_back(saved) for name, saved in self.nodes.items()],
        ]
        if bench.power is not None:
            steps.append(bench.power.restore)
        return _run(steps)


def _run(steps) -> list:
    """Runs every step; returns the errors."""
    errors = []
    for step in steps:
        try:
            step()
        except Exception as exc:
            errors.append(exc)
    return errors


class Bench:
    def __init__(self, station: Union[str, Path, Station], channels, projects: Sequence[type[BaseMessageStructure]],
                 rules: Sequence = (), logger=None):
        self.station: Station = station if isinstance(station, Station) else Station.load(station)
        self.adapters: AdapterSet = self.station.adapters(channels)
        self.comm = Comm(self.adapters, projects, logger=logger)
        self.power: Optional[PsuPower] = self.station.power()
        self.rules = RuleEngine()
        self.rules.add(*default_rules(), *rules)
        self.nodes: dict[str, Node] = {name: cls(self, name) for name, cls in self.station.node_classes().items()}
        dut_class = self.station.dut_class()
        self.dut: Optional[Dut] = dut_class(self) if dut_class is not None else None
        if self.dut is not None:
            self.rules.add(*self.dut.rules())
        self._scopes: list[_Scope] = []

    def open(self) -> None:
        """Opens Comm (the adapters start reading, the TX and watchdog threads start), the rules, the power values,
        then the nodes (their messages, handlers and periodic sends: for the run)."""
        self.comm.open()
        self.rules.attach(self.comm)
        try:
            if self.power is not None:
                self.power.open()
            for unit in self._units():
                unit.attach()
        except Exception:
            self._close_nodes()
            self.rules.detach(self.comm)
            self.comm.close()
            if self.power is not None:
                self.power.close()
            raise

    def close(self) -> None:
        """Closes the nodes, Comm and the adapters, and the connection to the power supply (its outputs stay)."""
        try:
            self._close_nodes()
            self.rules.detach(self.comm)
            self.comm.close()
        finally:
            if self.power is not None:
                self.power.close()

    def node(self, name: str) -> Node:
        """The node of [nodes] by name; LookupError if the station has no such node."""
        try:
            return self.nodes[name]
        except KeyError:
            where = self.station.path or "the station"
            have = ", ".join(self.nodes) or "none"
            raise LookupError(f"node {name!r} is not in [nodes] of {where} (nodes: {have})") from None

    def _units(self) -> list[Node]:
        return list(self.nodes.values()) + ([self.dut] if self.dut is not None else [])

    def _close_nodes(self) -> None:
        for unit in self._units():
            try:
                unit.close()
            except Exception:
                pass

    # ---------------------------------------------------------------- suite

    def begin_suite(self) -> None:
        """A test group starts: what it adds until end_suite() is taken back then."""
        if self._scopes:
            raise RuntimeError(f"begin_suite() inside a {self._scopes[-1].kind}")
        self._scopes.append(_Scope(self, "suite"))

    def end_suite(self) -> None:
        if not self._scopes or self._scopes[-1].kind != "suite":
            raise RuntimeError("end_suite() without begin_suite() (or inside a test)")
        errors = self._scopes.pop().revert(self)
        if errors:
            raise errors[0]

    @contextmanager
    def suite(self):
        """with bench.suite(): ... = begin_suite(), the body, end_suite()."""
        self.begin_suite()
        try:
            yield self
        finally:
            self.end_suite()

    # ---------------------------------------------------------------- test

    def begin_test(self, test=None) -> None:
        """A test starts; test: the unittest TestCase (self) or the pytest request.node, for its @rules."""
        if self._scopes and self._scopes[-1].kind == "test":
            raise RuntimeError("begin_test() inside a test (end_test() missing)")
        comm = self.comm
        for project in comm.projects:
            for reg in project.families():
                for msg in list(reg.all):
                    if msg.rx_history is not None:
                        msg.rx_history.clear()
        comm.dispatcher.unknown.clear()
        self.rules.sync()                                   # violations of before are not this test's
        verify.take_soft_failures()
        self._scopes.append(_Scope(self, "test"))
        self.rules.begin_test(rules_of(test))

    def end_test(self) -> None:
        """The test ends: see the module doc. Without begin_test() it does nothing."""
        if not self._scopes or self._scopes[-1].kind != "test":
            return
        errors = _run([self.rules.finish])
        rule_errors = self.rules.take_errors()
        errors += self._scopes.pop().revert(self)
        errors += _run([verify.raise_soft])
        if rule_errors:
            raise RuleError(f"{len(rule_errors)} rule violation(s) of severity error:\n"
                            + "\n".join(f"  {e}" for e in rule_errors))
        if errors:
            raise next((e for e in errors if not isinstance(e, AssertionError)), errors[0])

    @contextmanager
    def test(self, test=None):
        """with bench.test(): ... = begin_test(test), the body, end_test() (also when the body fails)."""
        self.begin_test(test)
        try:
            yield self
        finally:
            self.end_test()

    def __enter__(self) -> "Bench":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
