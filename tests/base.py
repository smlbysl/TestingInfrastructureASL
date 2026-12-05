"""Base test classes: every test starts from the same clean state.

CommTestCase      runs everywhere (the bench comes from tests/settings.make_bench)
HardwareTestCase  same, but only runs when ASL_HARDWARE=1 is set; otherwise skipped

The bench is opened once for the whole run (shared_bench) and closed at exit. Each test:
- starts from bench.reset(): registry of the projects cleared (messages of earlier tests are dropped, so
  create messages inside the test or in setUp, not at module level), periodic sends stopped, subscribers of
  earlier tests removed, unknown frames dropped, the fake UTS emptied
- gets self.bench, self.comm (opened) and self.adapter; own_comm() gives a test its own Comm (special adapter,
  or a test that closes Comm), replace() changes an attribute until the end of the test
- stops its periodic messages at the end, even if it fails; a LinkError or RxOverflow during the test gives a
  warning (bench.problems())

Helpers (on self):
    send, start, device_sends                      send once / periodically / (simulation) as the device
    mark(msg)                                      position in the history, for after=
    wait_new, wait_sent, wait_value, find_value,   wait or look; return the values, None or 0, never fail
    values, send_and_wait
    expect_new, expect_sent, expect_value,         same, but fail the test; the message lists what
    expect_in_history, send_and_expect             did arrive (show= picks the field to list)
    expect_no_value, expect_silence,               nothing of that kind for `duration` seconds; fail at the
    expect_not_sent                                first one, the message says what came

Environment:
    ASL_HARDWARE=1     run HardwareTestCase tests
    ASL_TIMEOUT=1.0    default wait time of the expect_* helpers (seconds)
"""

__author__ = "İsmail Baysal"

import atexit
import os
import threading
import unittest
import warnings
from unittest import mock
from typing import Callable, Optional

from asl_testing import Comm
from tests.settings import PROJECTS, make_adapter, make_bench

Condition = Callable[[object], bool]

HARDWARE = os.environ.get("ASL_HARDWARE") == "1"
TIMEOUT = float(os.environ.get("ASL_TIMEOUT", "1.0"))


_bench = None
_bench_threads: set = set()


def shared_bench():
    """The bench of the run: opened at the first call, closed at exit (shared by the base classes and conftest.py)."""
    global _bench, _bench_threads
    if _bench is None:
        before = set(threading.enumerate())
        _bench = make_bench().open()
        _bench_threads = set(threading.enumerate()) - before
        atexit.register(_bench.close)
    return _bench


def running_threads(prefix) -> list[str]:
    """Names of the running threads that start with prefix, without the reading threads of the shared bench
    (for tests that count the threads of their own Comm or adapter)."""
    return sorted(t.name for t in threading.enumerate() if t.name.startswith(prefix) and t not in _bench_threads)


def check_problems(bench, test_name: str) -> None:
    """Warns about the LinkError / RxOverflow events of a test (they do not fail it)."""
    problems = bench.problems()
    if problems:
        names = ", ".join(f"{type(ev).__name__} {getattr(ev, 'channel', '')}" for ev in problems[:5])
        warnings.warn(f"{test_name}: {len(problems)} link problems during the test: {names}", stacklevel=2)


def open_comm(adapter) -> Comm:
    """Clean registry, opened Comm on its own adapter (tests of the infrastructure that need a new Comm)."""
    for project in PROJECTS:
        project.clear_registry()
    comm = Comm(adapter, PROJECTS)
    comm.open()
    return comm


class CommTestCase(unittest.TestCase):
    timeout = TIMEOUT

    def setUp(self):
        self.bench = shared_bench()
        self.bench.reset()
        self.comm = self.bench.comm
        self.adapter = self.bench.adapter
        self.addCleanup(self._end)

    def _end(self) -> None:
        self.comm.stop_all()
        check_problems(self.bench, self.id())

    # ---------------------------------------------------------------- helpers

    def own_comm(self, adapter=None) -> Comm:
        """A Comm of this test only (a special adapter, or a test that closes Comm); closed at the end.

        The shared bench stays open; self.comm and self.adapter point to the new ones.
        """
        self.adapter = adapter if adapter is not None else make_adapter()
        self.comm = open_comm(self.adapter)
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
        self.assertTrue(self.comm.send(msg), f"{type(msg).__name__} could not be sent")

    def expect_new(self, msg, timeout: float = None) -> int:
        """Waits for a new valid packet of msg; fails the test on timeout. Returns the count."""
        timeout = self.timeout if timeout is None else timeout
        count = self.comm.wait_new(msg, timeout=timeout)
        self.assertGreater(count, 0, f"{type(msg).__name__} not received within {timeout} s")
        return count

    def expect_sent(self, msg, timeout: float = None) -> int:
        """Waits for a successful send of msg; fails the test on timeout. Returns the count."""
        timeout = self.timeout if timeout is None else timeout
        count = self.comm.wait_sent(msg, timeout=timeout)
        self.assertGreater(count, 0, f"{type(msg).__name__} not sent within {timeout} s")
        return count

    def device_sends(self, msg) -> None:
        """Simulation only (FakeUtsAdapter): msg arrives as if the device had sent it."""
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

    def find_value(self, msg, condition: Condition, last: bool = False):
        """Values of a packet already in the history that meets condition (the first, or the last), or None."""
        records = msg.rx_history.since(0)
        for rec in (reversed(records) if last else records):
            values = rec.snapshot()
            if condition(values):
                return values
        return None

    def values(self, msg, field: Callable[[object], object], after: int = 0) -> list:
        """One field of every packet in the history: self.values(status, lambda s: s.messageCounter.val)."""
        return [field(rec.snapshot()) for rec in msg.rx_history.since(after)]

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
        if values is None:
            self.fail(self._missing(msg, timeout, show, after))
        return values

    def expect_in_history(self, msg, condition: Condition, show: Callable[[object], object] = None):
        """A packet already in the history meets condition; fails the test otherwise."""
        values = self.find_value(msg, condition)
        if values is None:
            self.fail(self._missing(msg, 0, show, 0))
        return values

    def send_and_expect(self, request, answer, condition: Condition = None, timeout: float = None,
                        retries: int = 0, show: Callable[[object], object] = None):
        """Like send_and_wait, but fails the test when no matching answer comes."""
        values = self.send_and_wait(request, answer, condition, timeout, retries)
        if values is None:
            self.fail(f"no matching answer to {type(request).__name__}: " + self._missing(answer, timeout, show, None))
        return values

    def expect_no_value(self, msg, condition: Condition, duration: float, after: Optional[int] = None,
                        show: Callable[[object], object] = None) -> None:
        """No packet of msg meets condition for `duration` seconds (from now, or from after=mark)."""
        values = self.wait_value(msg, condition, duration, after)
        if values is not None:
            seen = show(values) if show else "it"
            self.fail(f"{type(msg).__name__}: a packet met the condition within {duration} s: {seen}")

    def expect_silence(self, msg, duration: float) -> None:
        """No new valid packet of msg for `duration` seconds (packets before the call are not counted)."""
        mark = msg.rx_history.mark()
        msg.has_new()
        count = self.comm.wait_new(msg, timeout=duration)
        if count:
            self.fail(f"{type(msg).__name__}: {count} packet(s) within {duration} s, expected none")
        self.assertEqual(msg.rx_history.since(mark), [], f"{type(msg).__name__}: a packet came, expected none")

    def expect_not_sent(self, msg, duration: float) -> None:
        """msg is not sent for `duration` seconds (e.g. after stop)."""
        msg.has_sent()
        count = self.comm.wait_sent(msg, timeout=duration)
        if count:
            self.fail(f"{type(msg).__name__}: sent {count} time(s) within {duration} s, expected not to be sent")

    # ---------------------------------------------------------------- internals

    def _timeout(self, timeout: Optional[float]) -> float:
        return self.timeout if timeout is None else timeout

    def _missing(self, msg, timeout, show, after, tail: int = 10) -> str:
        records = msg.rx_history.since(after or 0)[-tail:]
        name = type(msg).__name__
        if not records:
            return f"{name}: no packet in the history (waited {self._timeout(timeout)} s)"
        shown = [show(r.snapshot()) if show else r.seq for r in records]
        dropped = msg.rx_history.dropped
        return (f"{name}: no packet met the condition (waited {self._timeout(timeout)} s); "
                f"last {len(shown)}: {shown}" + (f", {dropped} dropped" if dropped else ""))


@unittest.skipUnless(HARDWARE, "hardware tests: set ASL_HARDWARE=1")
class HardwareTestCase(CommTestCase):
    """Base for tests that run against the real target. Skipped unless ASL_HARDWARE=1."""
