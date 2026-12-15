"""BenchTestCase: unittest base of a project; every test starts from the same clean state.

    from asl_testing import BenchTestCase

    class ModeTests(BenchTestCase):
        phase = "operational"
        def test_tc001_mode(self): ...

The bench: open_bench() (default asl_testing.bench.bench.shared_bench: use_bench(...), ASL_STATION,
[tool.asl] station). A project gives a default in its own base:

    class DevTestCase(BenchTestCase):
        @classmethod
        def open_bench(cls):
            use_bench("sim", ["benches.sim"], default=True)
            return super().open_bench()

The bench is opened once for the whole run (asl_testing.bench.bench.shared_bench, the same one as the pytest
plugin's) and closed at the end. Each test:
- starts from bench.reset(): registry of the projects cleared (messages of earlier tests are dropped, so
  create messages inside the test or in setUp, not at module level), periodic sends stopped, subscribers of
  earlier tests removed, unknown frames dropped, the fake HttpCom emptied
- gets self.bench, self.comm (opened) and self.adapter; own_comm() gives a test its own Comm (special adapter,
  or a test that closes Comm), replace() changes an attribute until the end of the test
- stops its periodic messages at the end, even if it fails
- self.dut: the DUT of the bench; class attribute phase = "operational" makes its start state (like the pytest
  phase marker: powerup -> off, operational -> ensure(OPERATIONAL), malfunction -> same + power cycle after)
- self.rules: the rules of the test (asl_testing/testing/rules.py; the bench's default_rules() always): at the end a
  "fail" violation fails the test, an "error" one (LinkOk: LinkError, RxOverflow) makes it an error
- decorators (asl_testing/testing/marks.py, the same as under pytest): @use_rules(...) on the class or the test,
  @allow("integrity"), @precondition(fn): fn(bench) before the body; not met -> the test is an error
- reset = "class" (class attribute): the bench is reset once in setUpClass (cls.bench, cls.comm, cls.adapter,
  cls.dut ready there); every test only begins its rules (bench.begin_test) and gets back what it started
- self.power (on / off / cycle), self.manual (step / verify), self.node("motor"): parts of the bench

Helpers (on self):
    send, start, device_sends                      send once / periodically / (simulation) as the device
    mark(msg)                                      position in the history, for after=
    wait_new, wait_sent, wait_value, find_value,   wait or look; return the values, None or 0, never fail
    values, send_and_wait
    expect_new, expect_sent, expect_value,         same, but fail the test; the message lists what
    expect_in_history, send_and_expect             did arrive (show= picks the field to list)
    expect_no_value, expect_silence,               nothing of that kind for `duration` seconds; fail at the
    expect_not_sent                                first one, the message says what came

Every expect_* is a check in the trace of the test (pass / fail with the reason); under pytest the trace goes
to report.json. check(what=, expected=, actual=, logic=) (asl_testing.testing.checks) is soft: the test FAILs after its
body with every failed check. Steps: `with step("...", requirements=[...]):`.

Environment: ASL_STATION=lab1 (a station file, or a bench name of [tool.asl] benches). Settings
(asl_testing/station/settings.py): hardware = true (station file or [tool.asl]) runs HardwareTestCase tests;
[tool.asl] timeout = 1.0 is the default wait of the expect_* helpers (seconds).
"""

__author__ = "İsmail Baysal"

import os
import unittest
from typing import Callable, Optional
from unittest import mock

from asl_testing.testing import marks
from asl_testing.testing import trace
from asl_testing.bench.bench import Bench, shared_bench
from asl_testing.message.history import case_mark
from asl_testing.testing.checks import CheckedTestCase
from asl_testing.comm import Comm
from asl_testing.bench.run import run_station_file
from asl_testing.station.settings import project_settings, run_settings

Condition = Callable[[object], bool]



def _timeout() -> float:
    try:
        return float(project_settings()["timeout"])
    except Exception:                       # no project / a wrong setting: the bench open reports it
        return 1.0


TIMEOUT = _timeout()                        # [tool.asl] timeout


class BenchTestCase(CheckedTestCase):
    timeout = TIMEOUT
    phase: Optional[str] = None             # powerup / operational / malfunction: start state of self.dut
    reset: str = "test"                     # "class": one bench reset before the class (setUpClass)

    @classmethod
    def open_bench(cls) -> Bench:
        """The bench of the tests (default: the shared bench of the run, see asl_testing.bench.bench.shared_bench).
        A project overrides it, e.g. to give a default: use_bench("sim", ["benches.sim"], default=True)."""
        return shared_bench()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.reset == "class":
            cls.bench = cls.open_bench()
            cls.bench.reset(cls)
            cls.comm, cls.adapter, cls.dut = cls.bench.comm, cls.bench.adapter, cls.bench.dut

    def setUp(self):
        self.bench = self.open_bench()
        if self.reset == "class":
            self.bench.begin_test(type(self))
        else:
            self.bench.reset(type(self))                # the class is the suite (test group)
        self.comm = self.bench.comm
        self.adapter = self.bench.adapter
        self.rules = self.bench.rules
        self.dut = self.bench.dut
        self.power = self.bench.power
        self.manual = self.bench.manual
        self.node = self.bench.node
        self.addCleanup(self._end)
        marks.apply(self.bench, getattr(self, self._testMethodName), type(self))
        if self.phase is not None:
            if self.dut is None:
                self.skipTest(f"bench {self.bench.name} has no DUT")
            self.dut.enter_phase(self.phase, suite=type(self))
            self.addCleanup(self.dut.leave_phase, self.phase)

    def _end(self) -> None:
        if self.comm is not self.bench.comm:
            self.comm.stop_all()                        # own_comm(); the bench stops what the test started
        self.bench.end_test()
        result = self.rules.finish()
        errors = (list(result.errors) if result is not None else []) + \
            [f"not taken back: {p}" for p in self.bench.end_problems]
        if errors:
            raise RuntimeError("environment: " + "; ".join(errors))
        if result is not None and result.failures:
            self.fail("\n".join(result.failures))

    # ---------------------------------------------------------------- helpers

    def own_comm(self, adapter) -> Comm:
        """A Comm of this test only on adapter (a special adapter, or a test that closes Comm); closed at the end.

        The registry of the bench's projects is cleared first. The shared bench stays open but paused (it does not
        read or send on the lines while this Comm runs; resumed at the end); self.comm and self.adapter point to
        the new ones.
        """
        self.bench.pause()
        self.addCleanup(self.bench.resume)                  # after the Comm below is closed
        for project in self.bench.projects:
            project.clear_registry()
        self.adapter = adapter
        self.comm = Comm(adapter, list(self.bench.projects))
        self.comm.open()
        self.addCleanup(self.comm.close)
        return self.comm

    def replace(self, obj, name: str, value) -> None:
        """obj.name = value until the end of the test (the bench is shared: e.g. a failing adapter.post)."""
        patcher = mock.patch.object(obj, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self, msg) -> None:
        """Starts a periodic message; it is stopped when the test ends."""
        self.comm.start(msg)
        self.addCleanup(self.comm.stop, msg)

    def send(self, msg) -> None:
        """Sends msg once; fails the test if the send fails."""
        self._check(f"send {type(msg).__name__}", self.comm.send(msg), f"{type(msg).__name__} could not be sent")

    def expect_new(self, msg, timeout: float = None) -> int:
        """Waits for a new valid packet of msg; fails the test on timeout. Returns the count."""
        timeout = self.timeout if timeout is None else timeout
        count = self.comm.wait_new(msg, timeout=timeout)
        self._check(f"new {type(msg).__name__}", count > 0, f"{type(msg).__name__} not received within {timeout} s")
        return count

    def expect_sent(self, msg, timeout: float = None) -> int:
        """Waits for a successful send of msg; fails the test on timeout. Returns the count."""
        timeout = self.timeout if timeout is None else timeout
        count = self.comm.wait_sent(msg, timeout=timeout)
        self._check(f"sent {type(msg).__name__}", count > 0, f"{type(msg).__name__} not sent within {timeout} s")
        return count

    def device_sends(self, msg) -> None:
        """Simulation only (FakeHttpComAdapter): msg arrives as if the device had sent it."""
        ch = msg.channel
        self.adapter.inject(ch, ch.framing.envelope.on_send(msg.pack()))

    # ---------------------------------------------------------------- wait and look (no failure)

    def mark(self, msg) -> int:
        """Current position in the history of msg; pass it as after= to look only at later packets."""
        return msg.rx_history.mark()

    def wait_new(self, msg, timeout: float = None) -> int:
        """Number of new valid packets of msg (0 on timeout)."""
        return self.comm.wait_new(msg, timeout=self._timeout(timeout))

    def wait_sent(self, msg, timeout: float = None) -> int:
        """Number of successful sends of msg (0 on timeout)."""
        return self.comm.wait_sent(msg, timeout=self._timeout(timeout))

    def wait_value(self, msg, condition: Condition, timeout: float = None, after: Optional[int] = None):
        """Values of the first packet of msg that meets condition, or None.

        after: a mark; default: only packets from now on. after=0: the whole history too.
        """
        start = msg.rx_history.mark() if after is None else after
        rec = self.comm.wait_for(msg, condition, timeout=self._timeout(timeout), after=start)
        return rec.snapshot() if rec else None

    def find_value(self, msg, condition: Condition, last: bool = False, after: Optional[int] = None):
        """Values of a packet already in the history that meets condition (the first, or the last), or None.

        after: a mark; default: the packets of this test case (case_mark()); after=0: the whole run."""
        records = msg.rx_history.since(case_mark() if after is None else after)
        for rec in (reversed(records) if last else records):
            values = rec.snapshot()
            if condition(values):
                return values
        return None

    def values(self, msg, field: Callable[[object], object], after: Optional[int] = None) -> list:
        """One field of every packet in the history: self.values(status, lambda s: s.messageCounter.val).

        after: a mark; default: the packets of this test case; after=0: the whole run (the history lasts for it)."""
        return [field(rec.snapshot()) for rec in msg.rx_history.since(case_mark() if after is None else after)]

    def send_and_wait(self, request, answer, condition: Condition = None, timeout: float = None,
                      retries: int = 0):
        """Sends request and returns the values of the answer that meets condition, or None.

        The mark is taken before the send, so an answer that comes very fast is not missed.
        """
        condition = condition or (lambda _: True)
        for _ in range(retries + 1):
            mark = answer.rx_history.mark()
            if not self.comm.send(request):
                continue
            rec = self.comm.wait_for(answer, condition, timeout=self._timeout(timeout), after=mark)
            if rec is not None:
                return rec.snapshot()
        return None

    # ---------------------------------------------------------------- expect (fail the test)

    def expect_value(self, msg, condition: Condition, timeout: float = None, after: Optional[int] = None,
                     show: Callable[[object], object] = None):
        """Like wait_value, but fails the test; the message lists the values that did arrive (show=field)."""
        values = self.wait_value(msg, condition, timeout, after)
        self._check(f"value of {type(msg).__name__}", values is not None,
                    lambda: self._missing(msg, timeout, show, after))
        return values

    def expect_in_history(self, msg, condition: Condition, show: Callable[[object], object] = None,
                          after: Optional[int] = None):
        """A packet already in the history meets condition (default: of this test case; after=0: of the run);
        fails the test otherwise."""
        values = self.find_value(msg, condition, after=after)
        self._check(f"{type(msg).__name__} in history", values is not None,
                    lambda: self._missing(msg, 0, show, after))
        return values

    def send_and_expect(self, request, answer, condition: Condition = None, timeout: float = None,
                        retries: int = 0, show: Callable[[object], object] = None):
        """Like send_and_wait, but fails the test when no matching answer comes."""
        values = self.send_and_wait(request, answer, condition, timeout, retries)
        self._check(f"answer {type(answer).__name__} to {type(request).__name__}", values is not None,
                    lambda: f"no matching answer to {type(request).__name__}: "
                            + self._missing(answer, timeout, show, None))
        return values

    def expect_no_value(self, msg, condition: Condition, duration: float, after: Optional[int] = None,
                        show: Callable[[object], object] = None) -> None:
        """No packet of msg meets condition for `duration` seconds (from now, or from after=mark)."""
        values = self.wait_value(msg, condition, duration, after)
        self._check(f"no value of {type(msg).__name__} for {duration} s", values is None,
                    lambda: f"{type(msg).__name__}: a packet met the condition within {duration} s: "
                            f"{show(values) if show else 'it'}")

    def expect_silence(self, msg, duration: float) -> None:
        """No new valid packet of msg for `duration` seconds (packets before the call are not counted)."""
        mark = msg.rx_history.mark()
        msg.has_new()
        count = self.comm.wait_new(msg, timeout=duration)
        late = msg.rx_history.since(mark)
        self._check(f"silence of {type(msg).__name__} for {duration} s", not count and not late,
                    f"{type(msg).__name__}: {count or len(late)} packet(s) within {duration} s, expected none")

    def expect_not_sent(self, msg, duration: float) -> None:
        """msg is not sent for `duration` seconds (e.g. after stop)."""
        msg.has_sent()
        count = self.comm.wait_sent(msg, timeout=duration)
        self._check(f"{type(msg).__name__} not sent for {duration} s", not count,
                    f"{type(msg).__name__}: sent {count} time(s) within {duration} s, expected not to be sent")

    # ---------------------------------------------------------------- internals

    def _check(self, what: str, passed: bool, reason) -> None:
        """Records the check in the trace; fails the test with reason (text, or a function giving it) if not passed."""
        detail = "" if passed else (reason() if callable(reason) else reason)
        trace.check(what, passed, detail)
        if not passed:
            self.fail(detail)

    def _timeout(self, timeout: Optional[float]) -> float:
        return self.timeout if timeout is None else timeout

    def _missing(self, msg, timeout, show, after, tail: int = 10) -> str:
        records = msg.rx_history.since(case_mark() if after is None else after)[-tail:]
        name = type(msg).__name__
        if not records:
            return f"{name}: no packet in the history (waited {self._timeout(timeout)} s)"
        shown = [show(r.snapshot()) if show else r.seq for r in records]
        dropped = msg.rx_history.dropped
        return (f"{name}: no packet met the condition (waited {self._timeout(timeout)} s); "
                f"last {len(shown)}: {shown}" + (f", {dropped} dropped" if dropped else ""))


class HardwareTestCase(BenchTestCase):
    """Base for tests that run against the real target. Skipped unless hardware = true (the selected station
    file or [tool.asl])."""

    @classmethod
    def setUpClass(cls):
        if not run_settings(run_station_file())["hardware"]:
            raise unittest.SkipTest("hardware tests: hardware = true in the station file")
        super().setUpClass()
