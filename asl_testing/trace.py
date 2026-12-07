"""Trace: what a test did, recorded without code in the test.

The bench connects Comm to the trace once (Bench.open): sends, periodic start / stop and waits come from
comm.action_listeners, link problems and RX timeouts from the event bus, rule violations from the rule engine. Checks come from the expect_*
helpers (check()). A test may add a heading with step(); the records under it belong to that step.

    trace.begin("tests/test_motor.py::test_mode")     # the runner (pytest plugin) per test
    ...                                               # test: comm.send(cmd), expect_value(...)
    with step("Motor mod 2'ye alınır"):               # optional
        comm.send(cmd)
    records = trace.end()                             # list of dicts, oldest first

Only one test records at a time (tests run one by one). With no test recording, nothing is kept.
This module does not know pytest; the pytest plugin and the unittest base use it.
"""

__author__ = "İsmail Baysal"

import threading
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Optional

from asl_testing.events.types import (DutStateChanged, InvalidReceived, LinkError, RxOverflow, RxRestored,
                                      RxTimeout)

EVENTS = (LinkError, RxOverflow, RxTimeout, RxRestored, InvalidReceived, DutStateChanged)   # events it records


class Trace:
    """Records of one test."""

    def __init__(self, name: str):
        self.name = name
        self.records: list[dict] = []
        self._steps: list[str] = []
        self._lock = threading.Lock()

    def add(self, kind: str, **fields) -> dict:
        record = {"time": _clock(time.time()), "kind": kind}
        if self._steps:
            record["step"] = self._steps[-1]
        record.update(fields)
        with self._lock:
            self.records.append(record)
        return record

    def snapshot(self) -> list[dict]:
        with self._lock:
            return list(self.records)


_current: Optional[Trace] = None
_guard = threading.Lock()


def begin(name: str) -> Trace:
    """Starts the trace of a test; records go to it until end()."""
    global _current
    with _guard:
        _current = Trace(name)
        return _current


def end() -> list[dict]:
    """Ends the trace of the test; returns its records."""
    global _current
    with _guard:
        trace, _current = _current, None
    return trace.snapshot() if trace else []


def current() -> Optional[Trace]:
    return _current


def _add(kind: str, **fields) -> None:
    trace = _current
    if trace is not None:
        trace.add(kind, **fields)


# ---------------------------------------------------------------- for test code

@contextmanager
def step(title: str):
    """Optional heading: the records inside belong to this step; an exception inside is recorded as failed."""
    trace = _current
    if trace is None:
        yield
        return
    trace.add("step", title=title)
    trace._steps.append(title)
    try:
        yield
    except BaseException as exc:
        trace._steps.pop()
        trace.add("step_end", title=title, result="fail", detail=_short(exc))
        raise
    trace._steps.pop()
    trace.add("step_end", title=title, result="pass")


def check(what: str, passed: bool, detail: str = "", **fields) -> None:
    """A check of the test (expect_* helpers call it): pass / fail with a short reason."""
    _add("check", what=what, result="pass" if passed else "fail", detail=detail, **fields)


def note(text: str, **fields) -> None:
    """Free text in the trace (e.g. a measured value)."""
    _add("note", text=text, **fields)


# ---------------------------------------------------------------- connected by the bench

def on_action(kind: str, msg, info: dict) -> None:
    """comm.action_listeners entry: send / start / stop / wait_new / wait_sent / wait_for."""
    if _current is None:
        return
    fields = {"message": type(msg).__name__, "channel": str(getattr(msg, "_channel", ""))}
    if kind == "send":
        fields["result"] = "pass" if info.get("ok") else "fail"
        fields["values"] = values(msg)
    elif kind.startswith("wait"):
        fields["result"] = "found" if info.get("found") else "timeout"
        fields["waited_s"] = round(info.get("elapsed", 0.0), 4)
        fields["timeout_s"] = info.get("timeout")
    elif kind == "start":
        timing = getattr(getattr(msg, "_tx", None), "timing", None)
        fields["period_s"] = getattr(timing, "period", None)
        fields["values"] = values(msg)
    _add(kind, **fields)


def on_event(event) -> None:
    """Event bus subscriber: link problems, RX timeouts, invalid packets, DUT state changes."""
    if _current is None:
        return
    if isinstance(event, DutStateChanged):
        fields = {"old": event.old, "new": event.new, "reason": event.reason}
        if event.boot:
            fields["boot"] = event.boot
        _add("state", **fields)
        return
    fields = {"event": type(event).__name__}
    msg = getattr(event, "message", None)
    if msg is not None:
        fields["message"] = type(msg).__name__
    channel = getattr(event, "channel", None)
    if channel is not None:
        fields["channel"] = str(channel)
    if isinstance(event, LinkError):
        fields.update(operation=event.operation, detail=_short(event.error))
    elif isinstance(event, RxTimeout):
        fields["age_s"] = round(event.age, 4)
    elif isinstance(event, InvalidReceived):
        fields["raw"] = event.raw.hex()
    _add("info" if isinstance(event, RxRestored) else "error", **fields)


def on_violation(violation) -> None:
    """RuleEngine.on_violation entry: a rule was violated (asl_testing/rules.py)."""
    fields = {"rule": violation.rule, "severity": violation.severity, "reason": violation.reason}
    if violation.message:
        fields["message"] = violation.message
    _add("violation", **fields)


# ---------------------------------------------------------------- helpers

def values(msg) -> dict:
    """Values of the plain fields of a message (numbers; special field types by their value)."""
    out = {}
    for cls in reversed(type(msg).__mro__):
        for entry in cls.__dict__.get("_fields_", ()):
            name = entry[0]
            try:
                value = getattr(msg, name)
            except Exception:
                continue
            value = getattr(value, "val", value)
            if isinstance(value, (int, float, bool, str)):
                out[name] = value
    return out


def _clock(t: float) -> str:
    return datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-3]


def _short(exc: BaseException, limit: int = 300) -> str:
    text = f"{type(exc).__name__}: {exc}"
    return text if len(text) <= limit else text[:limit] + "..."
