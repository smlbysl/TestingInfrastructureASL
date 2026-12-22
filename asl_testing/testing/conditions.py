"""Preconditions and events: how a test (or a test class) wants the device before it runs.

Defined once in the project (e.g. projects/<project>/conditions.py, imported by the conftest):

    @precondition_def("operational")                # how the device is prepared
    def operational(bench):
        bench.dut.ensure("OPERATIONAL")

    @event_def("fault", requires="operational",      # start from this precondition
               until="MALFUNCTION",                  # end: the DUT reaches this state (or a function of bench)
               timeout=2.0,                          # the end must come within this; else the event is an ERROR
               extra=0.5)                            # record this much longer after the end
    def fault(bench):                                # the body is only the trigger
        bench.comm.send(fault_cmd)

Used on tests:

    @precondition("operational")                     # before EVERY test of the class: the device is prepared again
    class TestCommands: ...                          # (a test that leaves it in STANDBY does not spoil the next)

    @after_event("fault")                            # ONCE for the class: precondition, mark, trigger, end, copy
    class TestFault:
        def test_order(self, bench):
            rec = bench.event_record("fault")
            cmd = rec.sent(fault_cmd).last()         # TX in the window
            rep = rec.history(fault_report).last()   # RX in the window (the same methods as msg.rx_history)
            verify_true(rep.seq > cmd.seq, "Answer after the command")

With variants the record answers under the common names too, like signals.status.history (asl_testing/bench/group.py):

            rec.history(signals.status).first(mode=1)       # when was mode 1 for the first time in the window

The mark belongs to whoever starts the event: in a live test the test starts it (bench.mark() at its start); in an
@after_event class the bench starts it, so the mark is set once, right before the trigger, and every test of the class
reads the same frozen copy (its order does not matter).

The bench runs them (bench.begin_test / begin_suite); a precondition or event that cannot be met raises
ConditionFailed (not an AssertionError): the tests are an ERROR. Once a precondition failed in a suite, the next tests
of the suite that need it fail at once with the same reason (no new attempt). With pytest, tests that need the same
precondition / event run one after another (asl_testing.testing.pytest_plugin).

This module does not know pytest.
"""

__author__ = "İsmail Baysal"

import time
import unittest
from dataclasses import dataclass, field
from typing import Callable, Optional, Union

from asl_testing.message.history import MessageHistory, Record

PRECONDITION_ATTR = "__asl_precondition__"
EVENT_ATTR = "__asl_event__"


class ConditionFailed(Exception):
    """A precondition or event could not be met: the tests that need it are an ERROR (not FAILED)."""


# ---------------------------------------------------------------- definitions

PRECONDITIONS: dict[str, Callable] = {}
EVENTS: dict[str, "EventDef"] = {}


def precondition_def(name: str):
    """Defines a precondition: fn(bench) prepares the device; it raises if it cannot."""
    def register(fn: Callable) -> Callable:
        PRECONDITIONS[name] = fn
        return fn
    return register


@dataclass
class EventDef:
    name: str
    trigger: Callable
    requires: Optional[str] = None
    until: Union[str, Callable, None] = None
    timeout: float = 5.0
    extra: float = 0.0
    messages: Optional[list] = None


def event_def(name: str, requires: Optional[str] = None, until: Union[str, Callable, None] = None,
              timeout: float = 5.0, extra: float = 0.0, messages: Optional[list] = None):
    """Defines an event: the body is its trigger, fn(bench). until: a DUT state or a function of bench (true: the
    end); None: the window is only `extra` seconds. messages: the RX messages to copy, or signal names
    ("status"; one this variant does not have is left out). Default: every one."""
    if requires is not None and not isinstance(requires, str):
        raise TypeError("requires: the name of a precondition")

    def register(fn: Callable) -> Callable:
        EVENTS[name] = EventDef(name, fn, requires, until, timeout, extra, list(messages) if messages else None)
        return fn
    return register


# ---------------------------------------------------------------- marks on tests

def precondition(name: str):
    """On a test (function, method or class): the precondition before every test."""
    def mark(target):
        setattr(target, PRECONDITION_ATTR, name)
        return target
    return mark


def after_event(name: str):
    """On a test class: the event happens once before its tests; they read bench.event_record(name)."""
    def mark(target):
        if not isinstance(target, type):
            raise TypeError("@after_event goes on a test class (the event happens once for its tests)")
        setattr(target, EVENT_ATTR, name)
        return target
    return mark


def _parts(test):
    """(function, class) of a unittest TestCase, a pytest item or a function / class."""
    if test is None:
        return None, None
    if isinstance(test, unittest.TestCase):
        return getattr(test, test._testMethodName, None), type(test)
    if isinstance(test, type):
        return None, test
    return getattr(test, "function", test), getattr(test, "cls", None)


def precondition_of(test) -> Optional[str]:
    fn, cls = _parts(test)
    found = getattr(getattr(fn, "__func__", fn), PRECONDITION_ATTR, None) if fn is not None else None
    return found or (getattr(cls, PRECONDITION_ATTR, None) if cls is not None else None)


def event_of(test) -> Optional[str]:
    _, cls = _parts(test)
    return getattr(cls, EVENT_ATTR, None) if cls is not None else None


def group_of(test) -> str:
    """What a test needs: "event:<name>", "precondition:<name>" or "" (pytest orders by it)."""
    event = event_of(test)
    if event:
        return f"event:{event}"
    pre = precondition_of(test)
    return f"precondition:{pre}" if pre else ""


def find_precondition(name: str) -> Callable:
    try:
        return PRECONDITIONS[name]
    except KeyError:
        raise ConditionFailed(f"precondition {name!r} is not defined (@precondition_def; defined: "
                              f"{', '.join(PRECONDITIONS) or 'none'}); is its module imported?") from None


def find_event(name: str) -> EventDef:
    try:
        return EVENTS[name]
    except KeyError:
        raise ConditionFailed(f"event {name!r} is not defined (@event_def; defined: "
                              f"{', '.join(EVENTS) or 'none'}); is its module imported?") from None


# ---------------------------------------------------------------- the record of an event

def _key(msg):
    return type(msg), msg._channel, msg._signature_id


@dataclass
class EventRecord:
    """What happened in the window of an event: frozen copies, the ring buffers may go on."""
    name: str
    start: int                              # mark (seq) right before the trigger
    end: int                                # mark at the end of the window
    start_time: float                       # host time of the trigger
    end_time: float                         # host time when `until` was met (the trigger's return without until)
    window_end_time: float                  # host time of the end of the window (extra included)
    states: list = field(default_factory=list)          # DUT transitions in the window: (time, before, after)
    _rx: dict = field(default_factory=dict, repr=False)
    _tx: dict = field(default_factory=dict, repr=False)

    @property
    def duration(self) -> float:
        """Seconds from the trigger to the end (until)."""
        return self.end_time - self.start_time

    def history(self, msg):
        """The packets of msg received in the window (the methods of msg.rx_history: all, last, first, since).
        A signal with common names (signals.status): the methods of its history: first(mode=1), where, changes."""
        from asl_testing.bench.group import Group, GroupHistory, RxGroup

        if isinstance(msg, Group):
            if not isinstance(msg, RxGroup):
                raise TypeError(f"{type(msg).__name__} is sent, not received: rec.sent(message) has the sends")
            missing = [type(m).__name__ for m in msg.messages if _key(m) not in self._rx]
            if missing:
                raise LookupError(f"event {self.name!r} did not record {', '.join(missing)} of {type(msg).__name__} "
                                  f"(messages= of its @event_def)")
            return GroupHistory(msg, [self._rx[_key(m)] for m in msg.messages])
        return self._rx.get(_key(msg)) or MessageHistory.frozen([], type(msg).__name__)

    def sent(self, msg) -> MessageHistory:
        """The sends of msg in the window, with the same seq order as the received ones."""
        from asl_testing.bench.group import Group

        if isinstance(msg, Group):
            raise TypeError(f"rec.sent() takes a message, not the group {type(msg).__name__}")
        return self._tx.get(_key(msg)) or MessageHistory.frozen([], type(msg).__name__)


def _wait(until: Callable[[], bool], timeout: float) -> bool:
    end = time.monotonic() + timeout
    while True:
        if until():
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.005)


def run_event(bench, ev: EventDef) -> EventRecord:
    """Precondition, mark, trigger, end, extra, copy. ConditionFailed if the end does not come or a copy is lost."""
    from asl_testing.events.types import MessageSent

    if ev.requires:
        bench.run_precondition(ev.requires)
    sent: list = []
    sub = bench.comm.bus.subscribe(MessageSent, sent.append, name=f"event.{ev.name}")
    try:
        start = bench.mark()
        dut_index = len(bench.dut.history) if bench.dut is not None else 0
        t0 = time.time()
        bench.marker("EVENT_BEGIN", ev.name)
        ev.trigger(bench)
        if isinstance(ev.until, str):
            if bench.dut is None:
                raise ConditionFailed(f"event {ev.name!r}: until={ev.until!r} is a DUT state, the station has no [dut]")
            ok = bench.dut.wait_state(ev.until, ev.timeout)
        elif ev.until is not None:
            ok = _wait(lambda: bool(ev.until(bench)), ev.timeout)
        else:
            ok = True
        t_end = time.time()
        if not ok:
            now = bench.dut.state if bench.dut is not None else "-"
            raise ConditionFailed(f"event {ev.name!r}: {ev.until!r} not reached within {ev.timeout} s "
                                  f"(DUT state {now})")
        if ev.extra:
            time.sleep(ev.extra)
        bench.rules.sync()                                  # the events of the window are handled
        end = bench.mark()
        t_window = time.time()
        bench.marker("EVENT_END", ev.name)
    finally:
        bench.comm.bus.unsubscribe(sub)
    sub.join(timeout=1.0)

    rx: dict = {}
    for msg in _rx_messages(bench, ev):
        history = msg.rx_history
        records = history.since(start, end)
        oldest = history.first()
        if history.dropped and oldest is not None and oldest.seq > start:
            raise ConditionFailed(f"event {ev.name!r}: the start of the window of {type(msg).__name__} fell out of "
                                  f"its history ({history.capacity} records); give a larger history or a shorter "
                                  f"window")
        rx[_key(msg)] = MessageHistory.frozen(records, type(msg).__name__)
    tx: dict = {}
    for e in sent:
        if start < e.seq <= end:
            tx.setdefault(_key(e.message), []).append(Record(e.seq, e.timestamp, e.host_time, e.image,
                                                             type(e.message)))
    tx = {k: MessageHistory.frozen(v, k[0].__name__) for k, v in tx.items()}
    states = list(bench.dut.history[dut_index:]) if bench.dut is not None else []
    return EventRecord(ev.name, start, end, t0, t_end, t_window, states, rx, tx)


def _messages_of(bench, ev: EventDef) -> list:
    """The messages= of the event, a signal name ("status") as its messages; one this variant does not have: none."""
    found = []
    for msg in ev.messages:
        if not isinstance(msg, str):
            found.append(msg)
            continue
        if bench.signals is None:
            raise ConditionFailed(f"event {ev.name!r}: messages has the signal {msg!r}, but the bench has no variants")
        try:
            if bench.signals.has(msg):
                signal = getattr(bench.signals, msg.partition(".")[0])
                found += getattr(signal, "messages", None) or [signal]
        except ValueError as error:
            raise ConditionFailed(f"event {ev.name!r}: {error}") from None
    return found


def _rx_messages(bench, ev: EventDef) -> list:
    if ev.messages is not None:
        found = []
        for msg in _messages_of(bench, ev):
            same = type(msg)._registry._find_same(msg) if not msg._registered else msg
            if same is None or same.rx_history is None:
                raise ConditionFailed(f"event {ev.name!r}: {type(msg).__name__} is not received (not registered)")
            found.append(same)
        return found
    return [msg for project in bench.comm.projects for reg in project.families() for msg in list(reg.all)
            if msg.rx_history is not None]
