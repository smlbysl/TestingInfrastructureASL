"""Rules: conditions that must hold in the background while a test runs (like CANoe constraints).

A rule watches events of the event bus (packets, invalid packets, link errors). A violation does not stop the
test; the violations are collected and decide the result at the end of the test:

    severity "fail"     the test FAILs (even if its body passed)
    severity "error"    the test is an ERROR (environment: the link broke)
    severity "warn"     only in the report

    engine = RuleEngine(comm.bus, defaults=[Integrity(), ExtraBytes(), NoUnknown(), LinkOk()])
    comm.subscribe(object, engine.on_event)          # the bench does this once
    engine.begin()                                   # test starts (bench.reset)
    engine.add(Counter(status, "counter", wrap=256), Periodic(status, 0.1))
    with engine.suspended("counter"):                # off only inside the block
        ...
    engine.allow("integrity")                        # the test breaks CRC on purpose: the rule only warns
    engine.expect_violation("integrity", count=1)    # this violation must happen (FAIL if not)
    result = engine.finish()                         # test ends: RuleResult (failures, errors, violations)

Rules come from three places: the bench (Bench.default_rules(), every test), the module / test
(pytest.mark.rules(...), engine.add) and conditions on the DUT (when(lambda: ...).then(rule)).
A rule is found by its name (default: class name in lower case, e.g. "counter"); name= gives another one.

This module does not know pytest; the pytest plugin and the unittest base use it.
"""

__author__ = "İsmail Baysal"

import logging
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Callable, Iterable, Optional, Sequence

from asl_testing.events.types import (InvalidReceived, LinkError, MessageReceived, MessageSent, RxOverflow,
                                      UnknownReceived)

SEVERITIES = ("fail", "error", "warn")
_log = logging.getLogger(__name__)


# ---------------------------------------------------------------- results

@dataclass(frozen=True)
class Violation:
    rule: str
    severity: str                       # effective: fail / error / warn / expected
    reason: str
    host_time: float
    message: str = ""                   # message class name, if the event had one

    def as_dict(self) -> dict:
        d = {"rule": self.rule, "severity": self.severity, "reason": self.reason,
             "time": datetime.fromtimestamp(self.host_time).strftime("%H:%M:%S.%f")[:-3]}
        if self.message:
            d["message"] = self.message
        return d


@dataclass
class RuleResult:
    """Rules of one test: what was active, what was allowed / suspended, the violations and the verdict."""
    active: list[str]
    allowed: list[str]
    suspended: list[str]
    violations: list[Violation]
    failures: list[str] = field(default_factory=list)          # reasons that FAIL the test
    errors: list[str] = field(default_factory=list)            # reasons that make it an ERROR

    def as_dict(self) -> dict:
        return {"active": self.active, "allowed": self.allowed, "suspended": self.suspended,
                "violations": [v.as_dict() for v in self.violations]}


# ---------------------------------------------------------------- rule base

class Rule:
    """A rule: on_event() gives the reason of a violation (or None); finish() the reasons at the end."""
    severity: str = "fail"
    events: tuple = (MessageReceived,)

    def __init__(self, name: Optional[str] = None, severity: Optional[str] = None):
        self.name = name or type(self).__name__.lower()
        if severity is not None:
            if severity not in SEVERITIES:
                raise ValueError(f"severity {severity!r}: one of {SEVERITIES}")
            self.severity = severity
        self.started = time.time()

    def start(self) -> None:
        """A test (or the rule after a suspension) starts: forget the state. Subclasses call super()."""
        self.started = time.time()

    def on_event(self, event) -> Optional[str]:
        return None

    def finish(self) -> list[str]:
        return []

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"


class MessageRule(Rule):
    """A rule about one message: an object (that object) or a class (every object of it)."""

    def __init__(self, msg, name: Optional[str] = None, severity: Optional[str] = None):
        super().__init__(name, severity)
        self.msg = msg

    def matches(self, event) -> bool:
        m = getattr(event, "message", None)
        return m is self.msg or (isinstance(self.msg, type) and isinstance(m, self.msg))

    @property
    def msg_name(self) -> str:
        return self.msg.__name__ if isinstance(self.msg, type) else type(self.msg).__name__


def _value(event, field_name: str):
    value = getattr(event.snapshot(), field_name)
    return getattr(value, "val", value)


def _on(channel, event) -> bool:
    return channel is None or getattr(event, "channel", None) == channel


# ---------------------------------------------------------------- line and environment

class Integrity(Rule):
    """No invalid packet (CRC, length, size) on the channel (None: on every channel)."""
    events = (InvalidReceived,)

    def __init__(self, channel=None, **kw):
        super().__init__(**kw)
        self.channel = channel

    def on_event(self, event):
        if _on(self.channel, event):
            return f"invalid {type(event.message).__name__} on {event.channel}: {event.raw.hex(' ')}"


class ExtraBytes(Rule):
    """A packet accepted with bytes after it (its signature matched, the packet is longer than the message).

    Default severity "warn": the packet is used, the report shows it; ExtraBytes(severity="fail") fails the test.
    """
    severity = "warn"
    events = (MessageReceived,)

    def __init__(self, channel=None, **kw):
        super().__init__(**kw)
        self.channel = channel

    def on_event(self, event):
        if event.extra and _on(self.channel, event):
            return (f"{type(event.message).__name__} on {event.channel}: {event.extra} extra bytes after the "
                    f"packet ({event.raw[-event.extra:].hex(' ')})")


class NoUnknown(Rule):
    """No packet that matches no message."""
    events = (UnknownReceived,)

    def __init__(self, channel=None, **kw):
        super().__init__(**kw)
        self.channel = channel

    def on_event(self, event):
        if _on(self.channel, event):
            return f"unknown packet on {event.channel}: {event.raw.hex(' ')}"


class LinkOk(Rule):
    """No failed HttpCom request and no receive buffer overflow (an environment problem: ERROR)."""
    severity = "error"
    events = (LinkError, RxOverflow)

    def on_event(self, event):
        if isinstance(event, LinkError):
            return f"HttpCom {event.operation} failed on {event.channel}: {event.error!r}"
        return f"receive buffer of {event.channel} overflowed"


# ---------------------------------------------------------------- timing

class Periodic(MessageRule):
    """Time between two packets is period * (1 ± tolerance); at the end: the packets did not stop."""

    def __init__(self, msg, period: float, tolerance: float = 0.2, **kw):
        super().__init__(msg, **kw)
        self.period = period
        self.low, self.high = period * (1 - tolerance), period * (1 + tolerance)
        self.last: Optional[float] = None

    @classmethod
    def from_definitions(cls, project, tolerance: float = 0.2) -> list["Periodic"]:
        """One rule per registered periodic RX message of the project (the RX Timing of its definition)."""
        return [cls(m, m._rx.timing.period, tolerance, name=f"periodic.{type(m).__name__}")
                for reg in project.families() for m in reg.periodic_rx]

    def start(self):
        super().start()
        self.last = None

    def on_event(self, event):
        if not self.matches(event):
            return None
        now = event.timestamp if event.timestamp is not None else event.host_time
        last, self.last = self.last, now
        if last is not None and not self.low <= now - last <= self.high:
            return f"{self.msg_name}: {now - last:.4f} s between packets, expected {self.low:.4f}..{self.high:.4f}"

    def finish(self):
        if self.last is None:
            waited = time.time() - self.started
            return [f"{self.msg_name}: no packet in {waited:.3f} s"] if waited > self.high else []
        return []


class Received(MessageRule):
    """The message arrives within `within` seconds from the start of the test."""

    def __init__(self, msg, within: float, **kw):
        super().__init__(msg, **kw)
        self.within = within
        self.seen = False

    def start(self):
        super().start()
        self.seen = False

    def on_event(self, event):
        if self.matches(event) and not self.seen:
            self.seen = True
            if event.host_time - self.started > self.within:
                return f"{self.msg_name}: first packet after {event.host_time - self.started:.3f} s (> {self.within} s)"

    def finish(self):
        return [] if self.seen else [f"{self.msg_name}: not received"]


class NotReceived(MessageRule):
    """The message does not arrive (during: only in the first `during` seconds; None: the whole test)."""

    def __init__(self, msg, during: Optional[float] = None, **kw):
        super().__init__(msg, **kw)
        self.during = during

    def on_event(self, event):
        if self.matches(event) and (self.during is None or event.host_time - self.started <= self.during):
            return f"{self.msg_name}: received, expected none"


class Sent(MessageRule):
    """The message is sent during the test."""
    events = (MessageSent,)
    seen = False

    def start(self):
        super().start()
        self.seen = False

    def on_event(self, event):
        if self.matches(event):
            self.seen = True

    def finish(self):
        return [] if self.seen else [f"{self.msg_name}: not sent"]


class NotSent(MessageRule):
    """The message is not sent during the test."""
    events = (MessageSent,)

    def on_event(self, event):
        if self.matches(event):
            return f"{self.msg_name}: sent, expected not to be"


# ---------------------------------------------------------------- values

class Counter(MessageRule):
    """A field counts up by `step` from packet to packet; wrap: the value it starts again from 0 (e.g. 256)."""

    def __init__(self, msg, field: str, step: int = 1, wrap: Optional[int] = None, **kw):
        super().__init__(msg, **kw)
        self.field, self.step, self.wrap = field, step, wrap
        self.last = None

    def start(self):
        super().start()
        self.last = None

    def on_event(self, event):
        if not self.matches(event):
            return None
        value = _value(event, self.field)
        last, self.last = self.last, value
        if last is None:
            return None
        expected = last + self.step
        if self.wrap:
            expected %= self.wrap
        if value != expected:
            return f"{self.msg_name}.{self.field}: {last} -> {value}, expected {expected}"


class Range(MessageRule):
    """lo <= field <= hi in every packet."""

    def __init__(self, msg, field: str, lo, hi, **kw):
        super().__init__(msg, **kw)
        self.field, self.lo, self.hi = field, lo, hi

    def on_event(self, event):
        if self.matches(event):
            value = _value(event, self.field)
            if not self.lo <= value <= self.hi:
                return f"{self.msg_name}.{self.field} = {value}, expected {self.lo}..{self.hi}"


class InList(MessageRule):
    """The field has one of the values in every packet."""

    def __init__(self, msg, field: str, values: Iterable, **kw):
        super().__init__(msg, **kw)
        self.field, self.values = field, tuple(values)

    def on_event(self, event):
        if self.matches(event):
            value = _value(event, self.field)
            if value not in self.values:
                return f"{self.msg_name}.{self.field} = {value}, expected one of {list(self.values)}"


class NotInList(InList):
    """The field has none of the values in any packet."""

    def on_event(self, event):
        if self.matches(event):
            value = _value(event, self.field)
            if value in self.values:
                return f"{self.msg_name}.{self.field} = {value}, forbidden"


class Invariant(MessageRule):
    """condition(values) holds for every packet of the message."""

    def __init__(self, msg, condition: Callable[[object], bool], **kw):
        super().__init__(msg, **kw)
        self.condition = condition

    def on_event(self, event):
        if self.matches(event) and not self.condition(event.snapshot()):
            return f"{self.msg_name}: condition does not hold"


class Forbid(Invariant):
    """condition(values) never holds."""

    def on_event(self, event):
        if self.matches(event) and self.condition(event.snapshot()):
            return f"{self.msg_name}: forbidden condition"


class Custom(Rule):
    """A rule of the project: fn(event) -> reason of a violation or None."""

    def __init__(self, name: str, fn: Callable[[object], Optional[str]], events: Sequence[type] = (MessageReceived,),
                 severity: Optional[str] = None):
        super().__init__(name, severity)
        self.fn, self.events = fn, tuple(events)

    def on_event(self, event):
        return self.fn(event)


class FunctionRule(MessageRule):
    """A rule written as a function (see rule()): fn(values) of every packet of msg -> reason or None."""

    def __init__(self, fn: Callable, msg=None, events: Sequence[type] = (MessageReceived,), **kw):
        super().__init__(msg, name=kw.pop("name", None) or fn.__name__, **kw)
        self.fn, self.events = fn, tuple(events)
        self.__doc__ = fn.__doc__

    def on_event(self, event):
        if self.msg is not None and not self.matches(event):
            return None
        reason = self.fn(event.snapshot() if self.msg is not None else event)
        if reason is False:
            return f"{self.fn.__name__}: condition does not hold"
        return reason or None


def rule(msg=None, *, events: Sequence[type] = (MessageReceived,), name: Optional[str] = None,
         severity: Optional[str] = None):
    """Defines a rule with a function; the function returns the reason of a violation (or None / True: fine).

        @rule(comut)                                # every valid packet of comut (class: every object of it)
        def speed_in_range(values):
            if not 0 <= values.speed <= 100:
                return f"speed {values.speed}"

        @rule(events=[InvalidReceived], severity="warn")   # no message: fn gets the event
        def no_bad_packet(event):
            return f"invalid on {event.channel}"

    The result is a Rule (its name is the function's name): rules.add(speed_in_range), @use_rules(speed_in_range).
    """
    def make(fn: Callable) -> FunctionRule:
        return FunctionRule(fn, msg, events, name=name, severity=severity)
    return make


class _When(Rule):
    """The rule is active only while condition() is true; it starts again each time the condition turns on."""

    def __init__(self, condition: Callable[[], bool], rule: Rule):
        super().__init__(rule.name, rule.severity)
        self.condition, self.rule, self.events = condition, rule, rule.events
        self.on = False

    def start(self):
        super().start()
        self.on = False

    def on_event(self, event):
        if not self.condition():
            self.on = False
            return None
        if not self.on:
            self.on = True
            self.rule.start()
        return self.rule.on_event(event)

    def finish(self):
        return self.rule.finish() if self.on else []


class when:
    """Conditional rule: when(lambda: dut.state is State.OPERATIONAL).then(Periodic(status, 0.1))."""

    def __init__(self, condition: Callable[[], bool]):
        self.condition = condition

    def then(self, rule: Rule) -> Rule:
        return _When(self.condition, rule)


# ---------------------------------------------------------------- engine

class RuleEngine:
    """Gives the events to the active rules; collects the violations of a test (begin .. finish)."""

    flush_timeout = 5.0                                 # seconds finish() waits for the events of the test

    def __init__(self, bus=None, defaults: Sequence[Rule] = ()):
        self.bus = bus                                  # flushed before a suspension and at finish
        self.defaults: list[Rule] = list(defaults)      # every test (the bench's)
        self.on_violation: list[Callable[[Violation], None]] = []   # e.g. trace.on_violation
        self._lock = threading.Lock()
        self._running = False
        self.last: Optional[RuleResult] = None          # result of the last finish (None after begin)
        self._clear()

    def _clear(self) -> None:
        self._rules: list[Rule] = []
        self._allowed: set[str] = set()
        self._suspended: set[str] = set()
        self._ever_suspended: set[str] = set()
        self._expected: dict[str, Optional[int]] = {}
        self._violations: list[Violation] = []
        self._fixed: list[Violation] = []               # violations whose severity stays "error" (rule crashed)

    # ---------------------------------------------------------------- test

    def begin(self) -> None:
        """A test starts: the defaults only, nothing allowed, suspended or expected."""
        with self._lock:
            self._clear()
            self.last = None
            self._rules = list(self.defaults)
            for rule in self._rules:
                rule.start()
            self._running = True

    def add(self, *rules: Rule) -> None:
        """Rules of this test (until finish)."""
        with self._lock:
            for rule in rules:
                rule.start()
                self._rules.append(rule)

    def allow(self, *names: str) -> None:
        """These rules only warn in this test (the violations stay in the report)."""
        with self._lock:
            self._allowed.update(self._known(names))

    @contextmanager
    def suspended(self, *names: str):
        """These rules see no event inside the block; they start again after it."""
        names = self._known(names)
        self._flush()
        with self._lock:
            self._suspended.update(names)
            self._ever_suspended.update(names)
        try:
            yield
        finally:
            self._flush()
            with self._lock:
                self._suspended.difference_update(names)
                for rule in self._rules:
                    if rule.name in names:
                        rule.start()

    def expect_violation(self, name: str, count: Optional[int] = None) -> None:
        """The rule must be violated in this test (exactly count times if given); its violations do not fail."""
        self._known([name])
        with self._lock:
            self._expected[name] = count

    def violations(self, name: Optional[str] = None) -> list[Violation]:
        """Violations so far (of one rule)."""
        self._flush()
        with self._lock:
            return [v for v in self._violations if name is None or v.rule == name]

    def finish(self) -> Optional[RuleResult]:
        """The test ends: finish() of every rule, the verdict. None if no test is running (called already).

        If the events of the test did not reach the rules within flush_timeout (a busy run), the verdict is
        incomplete: an "error" violation says so (no silent PASS)."""
        flushed = self._flush()
        with self._lock:
            if not self._running:
                return None
            self._running = False
            if not flushed:
                _log.error("events of the test not handled within %s s: rule verdict incomplete", self.flush_timeout)
                self._fix(Violation("rules", "error", f"events of the test not handled within "
                                    f"{self.flush_timeout} s: verdict incomplete", time.time()))
            for rule in self._rules:
                if rule.name not in self._suspended:
                    try:
                        reasons = rule.finish()
                    except Exception as error:
                        self._crashed(rule, error, "finish")
                        continue
                    for reason in reasons:
                        self._record(rule, reason, time.time(), "")
            severity = {r.name: r.severity for r in self._rules}     # allow / expect may come after a violation
            self._violations = [v if any(v is f for f in self._fixed)
                                else replace(v, severity=self._severity(v.rule, severity[v.rule]))
                                for v in self._violations]
            result = RuleResult(active=[r.name for r in self._rules], allowed=sorted(self._allowed),
                                suspended=sorted(self._ever_suspended), violations=list(self._violations))
            for v in self._violations:
                if v.severity == "fail":
                    result.failures.append(f"rule {v.rule}: {v.reason}")
                elif v.severity == "error":
                    result.errors.append(f"rule {v.rule}: {v.reason}")
            for name, count in self._expected.items():
                got = sum(1 for v in self._violations if v.rule == name)
                if got == 0 or (count is not None and got != count):
                    result.failures.append(f"rule {name}: expected {count or 'a'} violation(s), got {got}")
            self.last = result
            return result

    # ---------------------------------------------------------------- event bus

    def on_event(self, event) -> None:
        """Subscriber of every event (the bench subscribes it once)."""
        with self._lock:
            if not self._running:
                return
            for rule in self._rules:
                if rule.name in self._suspended or not isinstance(event, rule.events):
                    continue
                try:
                    reason = rule.on_event(event)
                except Exception as error:          # a broken rule must not hide the others or pass the test
                    self._crashed(rule, error, "on_event")
                    continue
                if reason:
                    msg = getattr(event, "message", None)
                    self._record(rule, reason, getattr(event, "host_time", time.time()),
                                 type(msg).__name__ if msg is not None else "")

    # ---------------------------------------------------------------- internals

    def _severity(self, name: str, severity: str) -> str:
        if name in self._expected:
            return "expected"
        if name in self._allowed:
            return "warn"
        return severity

    def _crashed(self, rule: Rule, error: Exception, where: str) -> None:
        """A rule raised: logged, and an "error" violation (the test is an ERROR, not a silent PASS)."""
        _log.exception("rule %s failed in %s", rule.name, where)
        self._fix(Violation(rule.name, "error", f"rule crashed in {where}: {error!r}", time.time()))

    def _fix(self, violation: Violation) -> None:
        self._violations.append(violation)
        self._fixed.append(violation)
        for listener in self.on_violation:
            listener(violation)

    def _record(self, rule: Rule, reason: str, host_time: float, message: str) -> None:
        violation = Violation(rule.name, self._severity(rule.name, rule.severity), reason, host_time, message)
        self._violations.append(violation)
        for listener in self.on_violation:
            listener(violation)

    def _known(self, names: Iterable[str]) -> set[str]:
        names = set(names)
        unknown = names - {r.name for r in self._rules}
        if unknown:
            raise KeyError(f"no active rule {sorted(unknown)}; active: {[r.name for r in self._rules]}")
        return names

    def _flush(self) -> bool:
        """Waits until the events so far reached the rules; False if they did not within flush_timeout."""
        if self.bus is None:
            return True
        return self.bus.flush(self.flush_timeout)
