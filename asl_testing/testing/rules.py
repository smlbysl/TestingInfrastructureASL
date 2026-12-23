"""Rules: conditions checked in the background while a test runs (like CANoe constraints).

A rule never stops the test and never touches a step: a violation is one log line (asl_testing.testing.log), which
falls inside the step open at the time, and the result is decided when the test ends, by severity:

    "fail"      the test is FAILED        (a soft failure: raised after the test body / in bench.end_test)
    "error"     the test is an ERROR      (RuleError, not an AssertionError, raised by bench.end_test: teardown)
    "warn"      only the line             (the result does not change)

Groups (the line shows group/name: RULE timing/periodic: ...):

    integrity   Crc, ExtraBytes, UnknownPacket, LinkOk      on in every test (the bench adds them)
    timing      Periodic, NotReceived, ReceivedWithin, RxTimeoutWarning (on, warn)
    content     Counter, Range, InList, your own @rule
    dut         transition, time                            the state manager of the DUT (asl_testing/bench/dut.py)

On the bench (bench.rules, a RuleEngine):

    Bench(station, channels, projects, rules=[Periodic(status, 0.1)])        every test, beside integrity
    @rules(NotReceived(fault_report), Counter(status, "messageCounter", wrap=256))   on a test or its class
    bench.rules.add(Range(status, "speed", 0, 100))                          in a test: this test only
    bench.rules.allow("crc")              this test: the rule (or a whole group: "integrity", or "dut/time") only warns
    bench.rules.expect_violation("crc", count=1)    this test must see it (count times; None: at least once)
    with bench.rules.suspended("periodic"):         off inside the block (a rule or a group)
        ...
    Periodic(status, 0.1).when(lambda: status.mode == 2)    checked only while the condition holds
    Periodic(status, 0.1, severity="warn")                  every rule takes severity= and name=

Scope: rules added in a test (and those of @rules) go at its end; added in a suite (bench.begin_suite, setUpClass)
at its end; added before (Bench(rules=...), after bench.open) stay. The same for allow().

A message rule names a message object (the object a test makes: comut(DEST, SRC, 0x20)) or a message class (every
object of it). An object is matched by class, channel and signature, so a rule made at import time still sees the
packets; if no object of it is registered, the rule registers it (else its packets would be unknown).

A signal of bench.signals is given by name; the rule is then the same on every variant of the device:

    Range("status", "mode", 0, 7), Periodic("status", 0.1), Periodic("status.mode", 0.1), NotReceived("fault")

"status" counts once when every message of the group has come, "status.mode" (and the value of Range, InList, Counter)
when its message has. On a variant without the signal the rule is not checked; a name no variant has is an error.

Own rule, one function (event -> reason or None):

    @rule
    def speed_limit(event):
        if is_packet_of(event, status) and status_of(event).speed > 100:
            return f"speed {status_of(event).speed} > 100"

This module does not know pytest; the bench and the plugin use it.
"""

__author__ = "İsmail Baysal"

import logging
import threading
import time
import unittest
from contextlib import contextmanager
from typing import Callable, Iterable, Optional

from asl_testing.events.types import (InvalidReceived, LinkError, MessageReceived, RxTimeout, UnknownReceived)
from asl_testing.testing import log, verify
from asl_testing.testing.log import Check

SEVERITIES = ("fail", "error", "warn")
GROUPS = ("integrity", "timing", "content", "dut")
RULES_ATTR = "__asl_rules__"


RUN_LOG = logging.getLogger("asl_testing.errors")          # errors.log of the run (services.errors.ErrorLog)


class RuleError(Exception):
    """Rule violations of severity "error": the test is an ERROR (not an AssertionError on purpose)."""


# ---------------------------------------------------------------- rule base

class Rule:
    group = "content"
    severity = "fail"
    events: tuple = (MessageReceived,)

    def __init__(self, name: Optional[str] = None, severity: Optional[str] = None):
        if severity is not None and severity not in SEVERITIES:
            raise ValueError(f"severity {severity!r}: one of {SEVERITIES}")
        self.name = name or type(self).__name__.lower()
        if severity is not None:
            self.severity = severity
        self._when: Optional[Callable[[], bool]] = None
        self.absent = False                             # about a signal this variant does not have: not checked

    @property
    def key(self) -> str:
        return f"{self.group}/{self.name}"

    def when(self, condition: Callable[[], bool]) -> "Rule":
        """Checks the rule only while condition() is true; returns the rule."""
        self._when = condition
        return self

    def active(self) -> bool:
        if self._when is None:
            return True
        try:
            return bool(self._when())
        except Exception:
            logging.getLogger(__name__).exception("condition of rule %s failed", self.key)
            return False

    def bind(self, signals) -> bool:
        """The bench has its signals (bench.signals): a rule that names one looks for it; False: this variant does not
        have it. ValueError for a name no variant has."""
        return True

    def start(self) -> None:
        """A test starts (also when the rule is added)."""

    def idle(self) -> None:
        """An event came while the condition was false."""

    def on_event(self, event) -> Optional[str]:
        """The reason of a violation, or None."""
        return None

    def finish(self) -> list[str]:
        """The test ends: violations found only now (a message that stopped, never came)."""
        return []

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.key} {self.severity}>"


def _key(msg):
    return type(msg), msg._channel, msg._signature_id


def same_message(m, target) -> bool:
    """m (the message of an event) is target: the object, one like it (class, channel, signature) or its class."""
    if m is None:
        return False
    if isinstance(target, type):
        return isinstance(m, target)
    return m is target or _key(m) == _key(target)


def ensure_received(msg) -> None:
    """If no object like msg is registered, registers msg (else its packets would be unknown)."""
    if isinstance(msg, type) or msg._registered or msg._rx is None:
        return
    registry = type(msg)._registry
    if registry._find_same(msg) is None:
        registry.add(msg)


def rule_list(rules) -> list:
    """rules as a list: None, a list, or a function that returns one (called once per bench)."""
    if rules is None:
        return []
    if callable(rules) and not hasattr(rules, "on_event"):     # a function, not a single rule
        rules = rules()
    return list(rules)


class MessageRule(Rule):
    """A rule about one message object (matched by class, channel, signature), a message class, or a signal of
    bench.signals by name: "status" (a group), "status.mode" (one value of it)."""

    whole = True                                        # a signal: when all its messages have come

    def __init__(self, msg, name: Optional[str] = None, severity: Optional[str] = None):
        super().__init__(name, severity)
        self.msg = msg
        self.field: Optional[str] = None
        self._arrivals = None                           # of a signal, once the bench has bound it

    def need_field(self, field: str) -> None:
        """field is a field of the message: a typo fails when the rule is made, not silently at run time."""
        if isinstance(self.msg, str):                   # looked for when the bench opens (bind)
            if "." in self.msg:
                raise ValueError(f"{type(self).__name__}: write the group and the value apart: "
                                 f"{self.msg.partition('.')[0]!r}, {field!r}")
            return
        cls = self.msg if isinstance(self.msg, type) else type(self.msg)
        if not isinstance(field, str) or not field or not hasattr(cls, field):
            raise ValueError(f"{type(self).__name__}: {cls.__name__} has no field {field!r}")

    def bind(self, signals) -> bool:
        if not isinstance(self.msg, str):
            return True
        path = f"{self.msg}.{self.field}" if self.field else self.msg
        if signals is None:
            raise ValueError(f"{self!r}: {path!r} is a signal, the bench has no signals (Variant(signals=...))")
        self._arrivals = signals.arrivals(path, self.whole)
        return self._arrivals is not None

    @property
    def msg_name(self) -> str:
        if isinstance(self.msg, str):
            return self.msg
        return self.msg.__name__ if isinstance(self.msg, type) else type(self.msg).__name__

    def seen(self, event):
        """The values, if the event is about the message / completes the signal; else None."""
        if isinstance(self.msg, str):
            return self._arrivals.see(event) if self._arrivals is not None else None
        return event.snapshot() if same_message(getattr(event, "message", None), self.msg) else None

    def matches(self, event) -> bool:
        return self.seen(event) is not None

    def start(self) -> None:
        if isinstance(self.msg, str):
            if self._arrivals is not None:
                self._arrivals.start()
            return
        ensure_received(self.msg)                       # nobody receives it now: register the rule's object


def value_of(event, field: str):
    """A field of the packet of an event (its own copy: later packets do not change it)."""
    return _value(event.snapshot(), field)


def _value(values, field: str):
    value = getattr(values, field)
    return getattr(value, "val", value)


def _on(channel, event) -> bool:
    return channel is None or getattr(event, "channel", None) == channel


# ---------------------------------------------------------------- integrity

class Crc(Rule):
    """No invalid packet (checksum, length, size) on the channel (None: every channel)."""
    group = "integrity"
    events = (InvalidReceived,)

    def __init__(self, channel=None, **kw):
        super().__init__(**kw)
        self.channel = channel

    def on_event(self, event):
        if _on(self.channel, event):
            return f"invalid {type(event.message).__name__} on {event.channel}: {event.raw.hex(' ')}"


class ExtraBytes(Rule):
    """A packet accepted with bytes after it. Default "warn": the packet is used; severity="fail" to fail."""
    group = "integrity"
    severity = "warn"

    def __init__(self, channel=None, **kw):
        super().__init__(**kw)
        self.channel = channel

    def on_event(self, event):
        if event.extra and _on(self.channel, event):
            return (f"{type(event.message).__name__} on {event.channel}: {event.extra} extra bytes "
                    f"({event.raw[-event.extra:].hex(' ')})")


class UnknownPacket(Rule):
    """No packet that matches no message."""
    group = "integrity"
    events = (UnknownReceived,)

    def __init__(self, channel=None, **kw):
        super().__init__(**kw)
        self.channel = channel

    def on_event(self, event):
        if _on(self.channel, event):
            return f"unknown packet on {event.channel}: {event.raw.hex(' ')}"


class LinkOk(Rule):
    """No failed request of an adapter (send / read). Default "error": the environment broke, not the device."""
    group = "integrity"
    severity = "error"
    events = (LinkError,)

    def on_event(self, event):
        return f"{event.operation} on {event.channel}: {event.error}"


# ---------------------------------------------------------------- timing

class Periodic(MessageRule):
    """A packet at least every period * (1 + tolerance) s while the rule is active (also checked at the end)."""
    group = "timing"

    def __init__(self, msg, period: float, tolerance: float = 0.2, **kw):
        super().__init__(msg, **kw)
        self.period, self.tolerance = period, tolerance
        self.limit = period * (1 + tolerance)
        self.last: Optional[float] = None
        self.since: Optional[float] = None

    def start(self):
        super().start()
        self.last, self.since = None, time.time()

    def idle(self):
        self.last, self.since = None, None

    def on_event(self, event):
        if not self.matches(event):
            return None
        t = event.host_time
        ref = self.last if self.last is not None else self.since
        self.last = t
        if self.since is None:
            self.since = t
        if ref is not None and t - ref > self.limit:
            return f"{self.msg_name}: {t - ref:.3f} s between packets > {self.limit:.3f} s"

    def finish(self):
        ref = self.last if self.last is not None else self.since
        gap = time.time() - ref if ref is not None else 0.0
        if gap > self.limit:
            return [f"{self.msg_name}: no packet for {gap:.3f} s at the end > {self.limit:.3f} s"]
        return []


class NotReceived(MessageRule):
    """The message must not come during the test (a signal: none of its messages)."""
    group = "timing"
    whole = False

    def on_event(self, event):
        if self.matches(event):
            return f"{self.msg_name} received"


class ReceivedWithin(MessageRule):
    """The message comes within `seconds` of the test start."""
    group = "timing"

    def __init__(self, msg, seconds: float, **kw):
        super().__init__(msg, **kw)
        self.seconds = seconds
        self.started = 0.0
        self.first: Optional[float] = None

    def start(self):
        super().start()
        self.started, self.first = time.time(), None

    def on_event(self, event):
        if self.matches(event) and self.first is None:
            self.first = event.host_time
            if self.first - self.started > self.seconds:
                return f"{self.msg_name}: first packet after {self.first - self.started:.3f} s > {self.seconds} s"

    def finish(self):
        if self.first is None:
            return [f"{self.msg_name}: not received (within {self.seconds} s)"]
        return []


class RxTimeoutWarning(Rule):
    """The RX watchdog saw a periodic message stop (the message's own rx timing). Default "warn"."""
    group = "timing"
    severity = "warn"
    events = (RxTimeout,)

    def __init__(self, **kw):
        super().__init__(name=kw.pop("name", "rxtimeout"), **kw)

    def on_event(self, event):
        return f"{type(event.message).__name__}: no packet for {event.age:.3f} s"


# ---------------------------------------------------------------- content

class Counter(MessageRule):
    """A field counts up by `step` from packet to packet; wrap: where it starts again from 0 (e.g. 256)."""

    def __init__(self, msg, field: str, step: int = 1, wrap: Optional[int] = None, **kw):
        super().__init__(msg, **kw)
        self.need_field(field)
        self.field, self.step, self.wrap = field, step, wrap
        self.last = None

    def start(self):
        super().start()
        self.last = None

    def idle(self):
        self.last = None

    def on_event(self, event):
        values = self.seen(event)
        if values is None:
            return None
        value = _value(values, self.field)
        last, self.last = self.last, value
        if last is None:
            return None
        expected = last + self.step
        if self.wrap:
            expected %= self.wrap
        if value != expected:
            return f"{self.msg_name}.{self.field}: {last} -> {value}, expected {expected}"


class Range(MessageRule):
    """low <= field <= high in every packet."""

    def __init__(self, msg, field: str, low, high, **kw):
        super().__init__(msg, **kw)
        self.need_field(field)
        self.field, self.low, self.high = field, low, high

    def on_event(self, event):
        values = self.seen(event)
        if values is not None:
            value = _value(values, self.field)
            if not self.low <= value <= self.high:
                return f"{self.msg_name}.{self.field} = {value}, expected {self.low}..{self.high}"


class InList(MessageRule):
    """The field has one of the values in every packet."""

    def __init__(self, msg, field: str, values: Iterable, **kw):
        super().__init__(msg, **kw)
        self.need_field(field)
        self.field, self.values = field, tuple(values)

    def on_event(self, event):
        values = self.seen(event)
        if values is not None:
            value = _value(values, self.field)
            if value not in self.values:
                return f"{self.msg_name}.{self.field} = {value}, expected one of {list(self.values)}"


class FunctionRule(Rule):
    def __init__(self, fn: Callable, name=None, severity=None, events=(MessageReceived,), group="content"):
        super().__init__(name or fn.__name__, severity)
        self.fn, self.events, self.group = fn, tuple(events), group

    def on_event(self, event):
        return self.fn(event)


def rule(fn=None, *, name=None, severity=None, events=(MessageReceived,), group="content"):
    """A function event -> reason (or None) as a rule: @rule, or @rule(severity="warn", events=(...))."""
    def make(f):
        return FunctionRule(f, name, severity, events, group)
    return make(fn) if fn is not None else make


def rules(*items: Rule):
    """On a test function, method or class: these rules are added for the test (every test of the class)."""
    def mark(target):
        setattr(target, RULES_ATTR, list(target.__dict__.get(RULES_ATTR, ())) + list(items))
        return target
    return mark


def rules_of(test) -> list[Rule]:
    """The @rules of a test: a unittest.TestCase (self), a pytest item (request.node) or a function."""
    if test is None:
        return []
    if isinstance(test, unittest.TestCase):
        fn, cls = getattr(test, test._testMethodName, None), type(test)
    else:
        fn, cls = getattr(test, "function", test), getattr(test, "cls", None)
    found: list[Rule] = []
    for klass in (reversed(cls.__mro__) if cls is not None else ()):
        found += klass.__dict__.get(RULES_ATTR, [])
    found += getattr(getattr(fn, "__func__", fn), RULES_ATTR, [])
    return found


# ---------------------------------------------------------------- the engine of the bench

class _Sync:
    def __init__(self):
        self.done = threading.Event()


class RuleEngine:
    """bench.rules: the rules, what a test allows / expects, the violations of the test."""

    def __init__(self, log_=None):
        self.log = log_ or logging.getLogger(__name__)
        self._lock = threading.Lock()
        self._rules: list[Rule] = []
        self._allowed: set[str] = set()
        self._suspended: dict[str, int] = {}
        self._expected: dict[str, Optional[int]] = {}
        self._seen: dict[str, int] = {}
        self._errors: list[str] = []
        self._in_test = False
        self._finished = False
        self._sub = None
        self._bound = False                             # bind() was called: the signals are known
        self._signals = None

    # ---------------------------------------------------------------- what is checked

    def bind(self, signals) -> None:
        """The bench opened with these signals (None: it has none)."""
        self._bound, self._signals = True, signals
        for r in self.all:
            self._bind(r)

    def _bind(self, r: Rule) -> None:
        r.absent = not r.bind(self._signals)
        if r.absent:
            self.log.info("rule %s %s: variant %s does not have the signal, not checked", r.key,
                          getattr(r, "msg_name", ""), self._signals.variant)

    def add(self, *items: Rule) -> None:
        for r in items:
            if not isinstance(r, Rule):
                raise TypeError(f"{r!r} is not a rule")
            if self._bound:
                self._bind(r)
            r.start()
            with self._lock:
                self._rules.append(r)

    def remove(self, name: str) -> None:
        """Removes the rules of a name or group (in the scope it is called in; e.g. after open: for the run)."""
        with self._lock:
            self._rules = [r for r in self._rules if name not in (r.name, r.group, r.key)]

    @property
    def all(self) -> list[Rule]:
        with self._lock:
            return list(self._rules)

    def allow(self, *names: str) -> None:
        """These rules / groups only warn (in the scope it is called in)."""
        with self._lock:
            self._allowed.update(names)

    def disallow(self, *names: str) -> None:
        """Takes back allow(...): the rules / groups count again with their own severity."""
        with self._lock:
            self._allowed.difference_update(names)

    def expect_violation(self, name: str, count: Optional[int] = None) -> None:
        """This test must see a violation of the rule / group: count times (None: at least once)."""
        with self._lock:
            self._expected[name] = count
            self._seen.setdefault(name, 0)

    @contextmanager
    def suspended(self, *names: str):
        """The rules / groups are off inside the block."""
        with self._lock:
            for n in names:
                self._suspended[n] = self._suspended.get(n, 0) + 1
        try:
            yield
        finally:
            with self._lock:
                for n in names:
                    self._suspended[n] -= 1
                    if not self._suspended[n]:
                        del self._suspended[n]

    # ---------------------------------------------------------------- scopes (the bench)

    def state(self):
        with self._lock:
            return list(self._rules), set(self._allowed)

    def restore(self, state) -> None:
        with self._lock:
            self._rules, self._allowed = list(state[0]), set(state[1])

    def attach(self, comm) -> None:
        self._sub = comm.subscribe(object, self.on_event)
        verify.add_finisher(self.finish)

    def detach(self, comm) -> None:
        verify.remove_finisher(self.finish)
        if self._sub is not None:
            comm.bus.unsubscribe(self._sub)
            self._sub = None

    def begin_test(self, extra: Iterable[Rule] = ()) -> None:
        self.sync()
        with self._lock:
            self._expected.clear()
            self._seen.clear()
            self._errors.clear()
            rules_now = list(self._rules)
        for r in rules_now:
            r.start()
        self.add(*extra)
        with self._lock:
            self._in_test, self._finished = True, False

    def finish(self) -> None:
        """The checks of the test end (once): pending events, finish() of the rules, the expectations."""
        with self._lock:
            if not self._in_test or self._finished:
                return
        self.sync()
        for r in self.all:
            if self._off(r) or not r.active():
                continue
            try:
                reasons = r.finish()
            except Exception as e:
                self._broken(r, "failed at the end of the test", e)
                continue
            for reason in reasons:
                self._violate(r, reason)
        with self._lock:
            expected = dict(self._expected)
            seen = dict(self._seen)
            self._finished = True
        for name, count in expected.items():
            n = seen.get(name, 0)
            if (count is None and n == 0) or (count is not None and n != count):
                want = "at least 1" if count is None else str(count)
                detail = f"expected violation of {name}: {want}, seen {n}"
                log.error(f"RULE {detail}")
                verify.add_soft(Check(f"RULE {name}", "expected", want, n, False, True, detail))

    def take_errors(self) -> list[str]:
        with self._lock:
            errors, self._errors = self._errors, []
            self._in_test = False
        return errors

    def end_test(self) -> None:
        """After finish(): the test is over (violations from now on are only written)."""
        with self._lock:
            self._in_test = False

    def sync(self, timeout: float = 2.0) -> None:
        """Waits until the events published so far are checked."""
        sub = self._sub
        if sub is None or not sub.is_alive():
            return
        marker = _Sync()
        sub.queue.put(marker)
        marker.done.wait(timeout)

    # ---------------------------------------------------------------- events

    def on_event(self, event) -> None:
        if isinstance(event, _Sync):
            event.done.set()
            return
        for r in self.all:
            if not isinstance(event, r.events) or self._off(r):
                continue
            if not r.active():
                r.idle()
                continue
            try:
                reason = r.on_event(event)
            except Exception as e:
                self._broken(r, f"failed on {type(event).__name__}", e)
                continue
            if reason:
                self._violate(r, reason)

    def _broken(self, r: Rule, what: str, e: Exception) -> None:
        """The rule itself raised (a wrong field, a bug in an @rule): the test is ERROR, not a silent PASS."""
        self.log.error("rule %s %s", r.key, what, exc_info=(type(e), e, e.__traceback__))
        RUN_LOG.error("RULE %s: %s: %s: %s (error)", r.key, what, type(e).__name__, e)
        with self._lock:
            if self._in_test and not self._finished:
                self._errors.append(f"{r.key} {what}: {type(e).__name__}: {e}")

    def _off(self, r: Rule) -> bool:
        if r.absent:
            return True
        with self._lock:
            return any(n in self._suspended for n in (r.name, r.group, r.key))

    def _violate(self, r: Rule, reason: str) -> None:
        with self._lock:
            expected = next((n for n in (r.key, r.name, r.group) if n in self._expected), None)
            if expected is not None and self._in_test:
                self._seen[expected] = self._seen.get(expected, 0) + 1
                severity = "expected"
            elif any(n in self._allowed for n in (r.name, r.group, r.key)):
                severity = "warn"
            else:
                severity = r.severity
            counts = self._in_test and not self._finished
            if counts and severity == "error":
                self._errors.append(f"{r.key}: {reason}")
        line = f"RULE {r.key}: {reason}"
        log.rule(r.key, reason, severity)
        if counts and severity == "fail":
            verify.add_soft(Check(f"RULE {r.key}", "rule", "", "", False, True, reason))
        level = logging.INFO if severity == "expected" else logging.WARNING if severity == "warn" else logging.ERROR
        RUN_LOG.log(level, "%s (%s)", line, severity)       # errors.log of the run: the Rules tab reads it
