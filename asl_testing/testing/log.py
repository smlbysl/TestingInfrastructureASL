"""log: the one logging point of the test layer (verify results and test notes); sinks decide the format.

    from asl_testing import log
    log.info("RET CAMINFO:DAY", vals)               # a note in the test
    log.warning("no answer yet")
    log.use(ExpansionSink(logger))                   # conftest: write in the format of an existing report
    log.use(DefaultSink(), ExpansionSink(logger))    # several sinks at once

Every verify_* / soft_verify_* gives a Check to log.check(); every sink writes it in its own format. A sink is a
class with two methods (write_check, write_note); nothing else of the infrastructure knows the sinks.

    DefaultSink     one line per check on the "asl.verify" logger:
                        CHECK Serial Number: expected == '100', actual '100' -> PASSED
    ExpansionSink   the EXPECTED / ACTUAL / RESULT lines, on a logger you give:
                        EXPECTED  Serial Number == '100'
                        ACTUAL    Serial Number = '100'
                        RESULT    PASSED

Both write through standard logging, so whatever collects the logs of a test (pytest log_cli, pytest-reporter-html,
a file handler) gets them, inside the step that is open at the time. Without log.use() the DefaultSink is used.
"""

__author__ = "İsmail Baysal"

import logging
import threading
from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class Check:
    """The result of one verification."""
    name: str
    op: str                     # "==", "!=", "in", "~=", "between", "<", ">", "is", "" (expected and actual are texts)
    expected: Any
    actual: Any
    passed: bool
    soft: bool = False
    detail: str = ""            # a ready text (a rule violation): text() gives "name: detail"

    @property
    def result(self) -> str:
        return "PASSED" if self.passed else "FAILED"

    def text(self) -> str:
        """One line: Serial Number: expected == '100', actual '100'."""
        if self.detail:
            return f"{self.name}: {self.detail}"
        if not self.op:                 # ready texts (verify_wait)
            return f"{self.name}: expected {self.expected}, actual {self.actual}"
        return f"{self.name}: expected {self.op} {self.expected!r}, actual {self.actual!r}"


class Sink:
    """Where log writes; override both methods."""

    def write_check(self, check: Check) -> None:
        raise NotImplementedError

    def write_note(self, level: int, text: str) -> None:
        raise NotImplementedError


class DefaultSink(Sink):
    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = logger or logging.getLogger("asl.verify")
        if self.logger.level == logging.NOTSET:
            # Python's default (root WARNING) would drop the INFO lines of passed checks before any handler
            # (pytest log_cli, pytest-reporter-html, a file) sees them; a level set by the project stays.
            self.logger.setLevel(logging.INFO)

    def write_check(self, check: Check) -> None:
        level = logging.INFO if check.passed else logging.ERROR
        self.logger.log(level, "CHECK %s -> %s", check.text(), check.result)

    def write_note(self, level: int, text: str) -> None:
        self.logger.log(level, "%s", text)


class ExpansionSink(Sink):
    """The EXPECTED / ACTUAL / RESULT format. The exact text of the existing module is set here (local AI task)."""

    def __init__(self, logger: logging.Logger):
        self.logger = logger
        if self.logger.level == logging.NOTSET:
            self.logger.setLevel(logging.INFO)

    def write_check(self, check: Check) -> None:
        self.logger.info("EXPECTED  %s %s %r", check.name, check.op, check.expected)
        self.logger.info("ACTUAL    %s = %r", check.name, check.actual)
        self.logger.log(logging.INFO if check.passed else logging.ERROR, "RESULT    %s", check.result)

    def write_note(self, level: int, text: str) -> None:
        self.logger.log(level, "%s", text)


_lock = threading.Lock()
_sinks: list[Sink] = [DefaultSink()]


def use(*sinks: Sink) -> None:
    """Sets the sinks (one or more); use() with none goes back to the DefaultSink."""
    global _sinks
    with _lock:
        _sinks = list(sinks) or [DefaultSink()]


def sinks() -> list[Sink]:
    with _lock:
        return list(_sinks)


class Listener:
    """Gets what is logged as data, not as text (the run record: asl_testing/report/record.py). Override what is
    needed. Sinks decide how a line looks; a listener never writes a line."""

    def on_check(self, check: Check) -> None: ...
    def on_note(self, level: int, text: str) -> None: ...
    def on_rule(self, key: str, reason: str, severity: str) -> None: ...
    def on_step_begin(self, title: str) -> None: ...
    def on_step_end(self, error: str) -> None: ...


_listeners: list[Listener] = []
_writing = threading.local()


def add_listener(listener: Listener) -> None:
    with _lock:
        _listeners.append(listener)


def remove_listener(listener: Listener) -> None:
    with _lock:
        if listener in _listeners:
            _listeners.remove(listener)


def _tell(method: str, *args) -> None:
    with _lock:
        listeners = list(_listeners)
    for listener in listeners:
        getattr(listener, method)(*args)


def writing() -> bool:
    """A sink is writing in this thread: the logging record is one of ours (the listeners have it as data)."""
    return getattr(_writing, "on", False)


def _write(method: str, *args) -> None:
    _writing.on = True
    try:
        for sink in sinks():
            getattr(sink, method)(*args)
    finally:
        _writing.on = False


def check(result: Check) -> None:
    _tell("on_check", result)
    _write("write_check", result)


def note(level: int, text: str, *values: Any) -> None:
    line = " ".join([text, *map(str, values)])
    _tell("on_note", level, line)
    _write("write_note", level, line)


def rule(key: str, reason: str, severity: str) -> None:
    """A rule violation (severity: fail, error, warn, expected)."""
    _tell("on_rule", key, reason, severity)
    level = {"expected": logging.INFO, "warn": logging.WARNING}.get(severity, logging.ERROR)
    _write("write_note", level, f"RULE {key}: {reason} ({severity})")


def step_begin(title: str) -> None:
    """The step of the project opened. The step of pytest-reporter-html is followed by the pytest plugin; another
    step / soft_step calls step_begin() and step_end() itself."""
    _tell("on_step_begin", title)


def step_end(error: str = "") -> None:
    """The open step closed; error: the text of the exception that ended it."""
    _tell("on_step_end", error)


def info(text: str, *values: Any) -> None:
    note(logging.INFO, text, *values)


def warning(text: str, *values: Any) -> None:
    note(logging.WARNING, text, *values)


def error(text: str, *values: Any) -> None:
    note(logging.ERROR, text, *values)
