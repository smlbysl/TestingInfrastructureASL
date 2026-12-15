"""Trace: what a test did, recorded without code in the test.

The bench connects Comm to the trace once (Bench.open): sends, periodic start / stop and waits come from
comm.action_listeners, link problems and RX timeouts from the event bus, rule violations from the rule engine.
Checks come from asl_testing.testing.checks.check() and the expect_* helpers (trace.check()). A test may group its
records with step(); the records under it belong to that step.

    trace.begin("tests/test_motor.py::test_tc001_mode", tc_id="MOTOR-TC001", requirements=["SRS-101"])
    ...                                               # test: comm.send(cmd), check(...)
    with step("Motor mod 2'ye alınır", requirements=["SRS-101"]):     # title and requirements optional
        comm.send(cmd)
        check(what="Motor Mode", expected=2, actual=status.mode)
    records = trace.end()                             # list of dicts, oldest first

A step's requirements are a subset of the test's (@spec) requirements (else StepError). In strict mode
(asl_testing.testing.strict) a step must name its requirements and hold at least one check.

Only one test records at a time (tests run one by one). With no test recording, nothing is kept.
This module does not know pytest; the pytest plugin and the unittest base use it.
"""

__author__ = "İsmail Baysal"

import logging
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Optional

from asl_testing.events.types import (DutStateChanged, InvalidReceived, LinkError, RxOverflow, RxRestored,
                                      RxTimeout)

EVENTS = (LinkError, RxOverflow, RxTimeout, RxRestored, InvalidReceived, DutStateChanged)   # events it records

# Called with (trace, record) for every record as it is added (asl_testing.report.live writes live.jsonl).
# A listener must be quick and must not raise; an exception is logged and the record is kept.
listeners: list = []


class StepError(TypeError):
    """A step or a check is written wrong (a script error, not a failed check): the test stops."""


class Trace:
    """Records of one test."""

    def __init__(self, name: str, tc_id: str = "", requirements=()):
        self.name = name
        self.started = time.time()              # host time the test case began (since=THIS_CASE)
        self.tc_id = tc_id or name
        self.requirements = tuple(requirements)
        self.records: list[dict] = []
        self.failures: list[dict] = []          # failed soft checks not yet given to the verdict
        self._steps: list[dict] = []            # open steps: no, title, requirements, checks
        self._count = 0
        self._lock = threading.Lock()

    @property
    def step_open(self) -> Optional[dict]:
        return self._steps[-1] if self._steps else None

    def add(self, kind: str, **fields) -> dict:
        record = {"time": _clock(time.time()), "kind": kind}
        if self._steps:
            record["step"] = self._steps[-1]["title"]
            record["step_no"] = self._steps[-1]["no"]
            if kind == "check":
                self._steps[-1]["checks"] += 1
        record.update(fields)
        with self._lock:
            self.records.append(record)
        for listener in list(listeners):
            try:
                listener(self, record)
            except Exception:                   # the live view must never break a test
                logging.getLogger(__name__).exception("trace listener failed")
        return record

    def snapshot(self) -> list[dict]:
        with self._lock:
            return list(self.records)


_current: Optional[Trace] = None
_guard = threading.Lock()


def begin(name: str, tc_id: str = "", requirements=()) -> Trace:
    """Starts the trace of a test; records go to it until end(). requirements: of its @spec (steps are checked
    against them)."""
    global _current
    with _guard:
        _current = Trace(name, tc_id, requirements)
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
def step(title: str = "", requirements=()):
    """A step of the test: the records inside belong to it; an exception inside is recorded as failed.

    requirements: the requirements this step verifies, a subset of the test's @spec requirements (StepError
    if not); empty: those of the test. Strict mode: requirements required, at least one check inside.
    """
    from asl_testing.testing import strict
    requirements = (requirements,) if isinstance(requirements, str) else tuple(requirements)
    trace = _current
    if strict.enabled and not requirements:
        raise StepError(f"step {title!r}: give its requirements: step(requirements=[...])")
    if trace is not None and trace.requirements:
        extra = [r for r in requirements if r not in trace.requirements]
        if extra:
            raise StepError(f"step {title!r}: {extra} not in the requirements of the test {list(trace.requirements)}")
    if trace is None:
        yield
        return
    trace._count += 1
    info = {"no": trace._count, "title": title, "requirements": requirements, "checks": 0}
    trace.add("step", no=info["no"], title=title, requirements=list(requirements))
    trace._steps.append(info)
    try:
        yield
    except BaseException as exc:
        trace._steps.pop()
        trace.add("step_end", no=info["no"], title=title, result="fail", detail=_short(exc), checks=info["checks"])
        raise
    trace._steps.pop()
    trace.add("step_end", no=info["no"], title=title, result="pass", checks=info["checks"])
    if strict.enabled and not info["checks"]:
        raise StepError(f"step {title!r}: no check inside (a step proves its requirements with a check)")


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
    """RuleEngine.on_violation entry: a rule was violated (asl_testing/testing/rules.py)."""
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
