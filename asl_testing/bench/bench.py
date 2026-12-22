"""Bench: the station of a desk, the Comm built on it, its rules; open and close; the scopes of a run.

    bench = Bench("stations/lab1.toml", MyChannels, [ProjectBase], rules=[Periodic(status, 0.1)])
    bench.open()                    # builds nothing new: opens the adapters (through Comm) and the threads
    bench.comm.send(cmd)
    bench.power.on()                # the power supply of [power] (None if the station has none)
    bench.rules.add(...)            # the rules (asl_testing.testing.rules); integrity rules are always there
    bench.node("motor")             # a simulated unit of [nodes] (asl_testing/bench/node.py)
    bench.dut.ensure()              # the device under test of [dut] (asl_testing/bench/dut.py), None without
    bench.values.boot_time          # the values of the station's variant (asl_testing/bench/variants.py)
    bench.signals.status            # the messages of the station's variant (asl_testing/bench/signals.py), None without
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
                 power values set (written back), attributes set on a node (node.scenario), values written
                 to a group of bench.signals, faults injected (msg.inject)
    not:         the power on / off, the state of the DUT, the adapters' buffers, the rx histories (bench.test_mark: since this test)

begin_test(test) also adds the @rules of the test (test = the unittest TestCase, or the pytest request.node) and
starts the rules again. end_test() ends the rules' checks, takes back what the test added, then raises: rule
violations of severity "error" as RuleError (the test is an ERROR), else the soft failures (soft_verify_*, rule
violations "fail") as one AssertionError (FAILED). With pytest -p asl_testing.testing.pytest_plugin the soft failures
are raised already after the test body. Every step runs; the result is decided at the end.

Without a bench: Comm(Station.load(path).adapters(MyChannels), projects).
"""

__author__ = "İsmail Baysal"

import csv
import time
from datetime import datetime
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Sequence, Union

from asl_testing.adapter.set import AdapterSet
from asl_testing.bench.dut import Dut
from asl_testing.bench.node import Node
from asl_testing.bench.manual import ManualPower
from asl_testing.bench.power import PsuPower
from asl_testing.bench.signals import Signals
from asl_testing.bench.station import Station
from asl_testing.bench.variants import Values, select_variant
from asl_testing.comm import Comm
from asl_testing.events.types import BenchMarker
from asl_testing.message import fault as faults
from asl_testing.message.base import BaseMessageStructure
from asl_testing.message.history import current_seq
from asl_testing.report.record import FILE as RECORD_FILE, RunRecorder
from asl_testing.services.comm_logger import CommLogger
from asl_testing.services.errors import ErrorLog
from asl_testing.testing import log, spec as spec_mod, verify
from asl_testing.testing.conditions import (ConditionFailed, EventRecord, event_of, find_event, find_precondition,
                                            precondition_of, run_event)
from asl_testing.testing.rules import (Crc, ExtraBytes, LinkOk, RuleEngine, RuleError, RxTimeoutWarning,
                                       UnknownPacket, rules_of)
from asl_testing.testing.variant import skip_other_variant


def default_rules() -> list:
    """The rules of every bench: integrity of the lines, and the RX watchdog's timeouts as warnings."""
    return [Crc(), ExtraBytes(), UnknownPacket(), LinkOk(), RxTimeoutWarning()]


def _name_of(item) -> str:
    """A readable name of a test (unittest TestCase, pytest item) or a test class; "" for None."""
    if item is None:
        return ""
    if isinstance(item, type):
        return f"{item.__module__}.{item.__qualname__}"
    for attr in ("nodeid",):
        if hasattr(item, attr):
            return getattr(item, attr)
    if hasattr(item, "id"):
        return item.id()
    return str(item)


def _result_of(test) -> str:
    """The outcome of the test body: the pytest item (asl_result, set by the plugin) or the unittest TestCase in its
    tearDown (what its result holds for it so far); UNKNOWN if neither tells."""
    result = getattr(test, "asl_result", None)
    if result is not None:
        return result
    outcome = getattr(test, "_outcome", None)
    if outcome is None:
        return "UNKNOWN"
    excs = [exc for t, exc in getattr(outcome, "errors", []) if exc is not None]       # Python 3.10
    collector = getattr(outcome, "result", None)
    for name in ("errors", "failures"):                     # Python 3.11+: unittest TestResult
        for t, text in getattr(collector, name, []) or []:
            if t is test:
                return "ERROR" if name == "errors" and "AssertionError" not in text else "FAILED"
    excs += [e._excinfo if hasattr(e, "_excinfo") else e for e in getattr(collector, "_excinfo", None) or []]
    for exc in excs:                                        # (type, value, tb) or a pytest ExceptionInfo
        kind = exc[0] if isinstance(exc, tuple) else getattr(exc, "type", None)
        if kind is not None and not issubclass(kind, AssertionError):
            return "ERROR"
    return "FAILED" if excs else "PASSED"


class _Scope:
    name = ""
    test = None
    spec = None
    """What runs when a suite / test starts; revert() takes back what was added since."""

    def __init__(self, bench: "Bench", kind: str):
        self.kind = kind
        self.running = bench.comm.tx.running()
        self.subscribers = bench.comm.bus.subscribers()
        self.rules = bench.rules.state()
        bench.adapters.mark_filters()
        bench.power.mark()
        self.nodes = {name: node.values() for name, node in bench.nodes.items()}
        groups = bench.signals.groups() if bench.signals is not None else []
        self.faults = faults.state()
        self.written = [(group, group.values_now()) for group in groups]
        self.events: list[str] = []             # event records made in this scope (a suite)

    def revert(self, bench: "Bench") -> list:
        comm = bench.comm
        steps = [
            lambda: [comm.stop(m) for m in comm.tx.running() if not any(m is r for r in self.running)],
            lambda: faults.restore(self.faults),
            lambda: [group.put_back(saved) for group, saved in self.written],
            lambda: [comm.bus.unsubscribe(s) for s in comm.bus.subscribers() if s not in self.subscribers],
            lambda: bench.rules.restore(self.rules),
            bench.adapters.restore_filters,
            lambda: [bench.nodes[name].put_back(saved) for name, saved in self.nodes.items()],
            *[node.on_reset for node in bench.nodes.values()],
            bench.power.restore,
        ]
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
                 rules: Sequence = (), logger=None, log_dir: Union[str, Path, None] = None,
                 variants: Optional[dict] = None):
        """variants: name -> Variant(...), for a device with variants; the station picks one (bench/variants.py)."""
        self.station: Station = station if isinstance(station, Station) else Station.load(station)
        self.variants = dict(variants or {})
        chosen = select_variant(self.station.variant, self.variants, self.station.path or "the station")
        signals = chosen.signals_class() if chosen is not None else None
        self.values = Values(chosen.values, f"variant {self.variant}") if chosen is not None else Values({}, "the bench")
        self.adapters: AdapterSet = self.station.adapters(channels)
        self.comm = Comm(self.adapters, projects, logger=logger)
        self.power: Union[PsuPower, ManualPower] = self.station.power() or ManualPower()   # no [power]: the operator
        self.signals: Optional[Signals] = signals(self, self.station.variant) if signals is not None else None
        self.rules = RuleEngine()
        self.rules.add(*default_rules(), *rules, *(chosen.rule_list() if chosen is not None else ()))
        self.nodes: dict[str, Node] = {name: cls(self, name) for name, cls in self.station.node_classes().items()}
        dut_class = (chosen.dut_class() if chosen is not None else None) or self.station.dut_class()
        self.dut: Optional[Dut] = dut_class(self) if dut_class is not None else None
        if self.dut is not None:
            self.rules.add(*self.dut.rules())
        self._scopes: list[_Scope] = []
        self._faults = faults.state()                       # what is injected for the run goes at close()
        self._gates: dict[str, Exception] = {}              # preconditions failed in this suite
        self._records: dict[str, EventRecord] = {}          # event records of the open suite
        self.test_mark = 0                                  # bench.mark() at the start of the test
        self.log_dir = Path(log_dir) if log_dir is not None else None
        self.run_dir: Optional[Path] = None                 # <log_dir>/<date_time>_<station>/ while open
        self._loggers: list = []
        self._spec_csv = None                               # (file, csv writer) of spec.csv while open
        self.recorder: Optional[RunRecorder] = None         # results.jsonl of the run while open

    def open(self) -> None:
        """Opens Comm (the adapters start reading, the TX and watchdog threads start), the rules, the power values,
        then the nodes (their messages, handlers and periodic sends: for the run). The messages of the variant are
        made first."""
        try:
            if self.signals is not None:
                self.signals.attach()
            self.rules.bind(self.signals)               # the rules that name a signal
            self.comm.open()
        except Exception:
            self._close_signals()
            raise
        self.rules.attach(self.comm)
        try:
            self._open_logs()
            self.power.open()
            for unit in self._units():
                unit.attach()
        except Exception:
            self._close_nodes()
            self.rules.detach(self.comm)
            self.comm.close()
            self._close_signals()
            self._close_logs()
            self.power.close()
            raise

    def close(self) -> None:
        """Closes the nodes, Comm and the adapters, and the connection to the power supply (its outputs stay)."""
        try:
            self._close_nodes()
            self.marker("RUN_END", self._station_name())
            self.rules.detach(self.comm)
            self.comm.close()
        finally:
            faults.restore(self._faults)
            self._close_signals()
            self._close_logs()
            self.power.close()

    # ---------------------------------------------------------------- run files

    def _open_logs(self) -> None:
        """With log_dir: one folder per run, <log_dir>/<YYYY-MM-DD_HH-MM-SS>_<station>/ (_2, _3 ... if it exists),
        traffic.csv (CommLogger, with the boundary lines), errors.log (ErrorLog), spec.csv (one line per test: its
        @spec and result) and results.jsonl (one line per test: its steps, checks, rule violations and log lines)."""
        if self.log_dir is None:
            return
        stem = f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{self._station_name()}"
        run_dir, n = self.log_dir / stem, 1
        while run_dir.exists():
            n += 1
            run_dir = self.log_dir / f"{stem}_{n}"
        run_dir.mkdir(parents=True)
        self.run_dir = run_dir
        self._loggers = [CommLogger(self.comm, str(run_dir / "traffic.csv")),
                         ErrorLog(self.comm, str(run_dir / "errors.log"))]
        file = open(run_dir / "spec.csv", "w", newline="", encoding="utf-8")
        self._spec_csv = (file, csv.writer(file))
        self._spec_csv[1].writerow(spec_mod.CSV_HEADER)
        self.recorder = RunRecorder(run_dir / RECORD_FILE, station=self._station_name(), variant=self.variant)
        log.info(f"RUN files: {run_dir}")
        variant = f" (variant {self.variant})" if self.variant is not None else ""
        self.marker("RUN_BEGIN", self._station_name() + variant)

    def _station_name(self) -> str:
        return self.station.path.stem if self.station.path is not None else "station"

    def _close_logs(self) -> None:
        for logger in self._loggers:                        # after comm.close(): the queued lines are written
            logger.close()
        self._loggers = []
        if self.recorder is not None:
            self.recorder.close()
            self.recorder = None
        if self._spec_csv is not None:
            self._spec_csv[0].close()
            self._spec_csv = None

    def marker(self, kind: str, name: str) -> None:
        """A boundary line in traffic.csv (and to every other subscriber of BenchMarker), in publish order with the
        packets."""
        self.comm.bus.publish(BenchMarker(kind, name, time.time()))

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

    @property
    def variant(self) -> Optional[str]:
        """The variant of the station ("B"), None for a project without variants."""
        return self.station.variant

    def _close_signals(self) -> None:
        if self.signals is not None:
            self.signals.close()

    def _close_nodes(self) -> None:
        for unit in self._units():
            try:
                unit.close()
            except Exception:
                pass

    # ---------------------------------------------------------------- marks, preconditions, events

    def mark(self) -> int:
        """Now, as a mark of the packets (received and sent): msg.rx_history.since(bench.mark()) ..."""
        return current_seq()

    def run_precondition(self, name: str) -> None:
        """Runs a precondition (@precondition_def); ConditionFailed if it cannot be met. Once failed in a suite,
        it fails at once with the same reason until the suite ends."""
        if name in self._gates:
            raise ConditionFailed(f"precondition {name!r} failed before in this group: {self._gates[name]}")
        fn = find_precondition(name)
        t0 = time.time()
        try:
            fn(self)
        except Exception as exc:
            self._gates[name] = exc
            log.error(f"PRECONDITION {name}: failed: {exc}")
            raise ConditionFailed(f"precondition {name!r}: {exc}") from exc
        log.info(f"PRECONDITION {name}: ok ({time.time() - t0:.2f} s)")

    def event_record(self, name: str) -> EventRecord:
        """The record of an event (@after_event of the class)."""
        try:
            return self._records[name]
        except KeyError:
            raise LookupError(f"event {name!r} has not happened in this group: put @after_event({name!r}) on the "
                              f"test class") from None

    # ---------------------------------------------------------------- suite

    def begin_suite(self, test_class=None) -> None:
        """A test group starts (test_class: for its @after_event): what it adds until end_suite() is taken back
        then. The event of the class happens here, once; ConditionFailed if it cannot. A class for another
        @variant is skipped (unittest.SkipTest) before that."""
        if self._scopes:
            raise RuntimeError(f"begin_suite() inside a {self._scopes[-1].kind}")
        skip_other_variant(test_class, self)
        self._gates.clear()
        scope = _Scope(self, "suite")
        self._scopes.append(scope)
        scope.name = _name_of(test_class)
        self.marker("SUITE_BEGIN", scope.name)
        name = event_of(test_class)
        if name is None:
            return
        try:
            record = run_event(self, find_event(name))
        except Exception as exc:
            self._scopes.pop().revert(self)
            log.error(f"EVENT {name}: failed: {exc}")
            if isinstance(exc, ConditionFailed):
                raise
            raise ConditionFailed(f"event {name!r}: {exc}") from exc
        self._records[name] = record
        scope.events.append(name)
        log.info(f"EVENT {name}: {record.duration:.3f} s, states "
                 f"{' -> '.join(a for _, _, a in record.states) or '-'}")

    def end_suite(self) -> None:
        if not self._scopes or self._scopes[-1].kind != "suite":
            raise RuntimeError("end_suite() without begin_suite() (or inside a test)")
        scope = self._scopes.pop()
        self.marker("SUITE_END", scope.name)
        for name in scope.events:
            self._records.pop(name, None)
        self._gates.clear()
        errors = scope.revert(self)
        if errors:
            raise errors[0]

    @contextmanager
    def suite(self, test_class=None):
        """with bench.suite(cls): ... = begin_suite(cls), the body, end_suite()."""
        self.begin_suite(test_class)
        try:
            yield self
        finally:
            self.end_suite()

    # ---------------------------------------------------------------- test

    def begin_test(self, test=None) -> None:
        """A test starts; test: the unittest TestCase (self) or the pytest request.node, for its @rules and
        @precondition. The precondition runs first (ConditionFailed: the test is an ERROR), then the mark of the test
        (bench.test_mark) is set; the histories are kept. A test for another @variant is skipped (unittest.SkipTest)
        before all of that."""
        if self._scopes and self._scopes[-1].kind == "test":
            raise RuntimeError("begin_test() inside a test (end_test() missing)")
        skip_other_variant(test, self)
        self.rules.sync()                                   # violations of before are not this test's
        verify.take_soft_failures()
        pre = precondition_of(test)
        if pre is not None:
            try:
                self.run_precondition(pre)
            except ConditionFailed as exc:
                if self.recorder is not None:
                    self.recorder.outcome(_name_of(test), test, "ERROR", str(exc))
                raise
            self.rules.sync()
            verify.take_soft_failures()
        self.test_mark = self.mark()
        scope = _Scope(self, "test")
        scope.name = _name_of(test)
        scope.test = test
        self._scopes.append(scope)
        self.marker("TEST_BEGIN", scope.name)
        if self.recorder is not None:
            self.recorder.begin_test(scope.name, test)
        self.adapters.begin_test(scope.name)                # ReplayAdapter: the recording of this test starts
        scope.spec = spec_mod.spec_of(test)
        if scope.spec is not None:
            for line in spec_mod.format_lines(scope.spec):
                log.info(line)
        self.rules.begin_test(rules_of(test))

    def end_test(self) -> None:
        """The test ends: see the module doc. Without begin_test() it does nothing."""
        if not self._scopes or self._scopes[-1].kind != "test":
            return
        scope = self._scopes.pop()
        errors = _run([lambda: self.adapters.end_test(scope.name), self.rules.finish])
        rule_errors = self.rules.take_errors()
        errors += scope.revert(self)
        errors += _run([verify.raise_soft])
        result = _result_of(scope.test)
        if rule_errors or any(not isinstance(e, AssertionError) for e in errors):
            result = "ERROR"
        elif errors and result != "ERROR":
            result = "FAILED"
        self.marker("TEST_END", f"{scope.name} {result}")
        if self.recorder is not None:
            self.recorder.end_test(result)
            if rule_errors:
                self.recorder.outcome(scope.name, scope.test, "ERROR", "\n".join(map(str, rule_errors)))
        if self._spec_csv is not None:
            self._spec_csv[1].writerow(spec_mod.csv_row(scope.name, scope.spec, result))
            self._spec_csv[0].flush()
        if rule_errors:
            raise RuleError(f"{len(rule_errors)} rule error(s) (a violation of severity error, or a rule that failed):\n"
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
