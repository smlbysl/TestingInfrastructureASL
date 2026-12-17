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
    op: str                     # "==", "!=", "in", "~=", "between", "<", ">", "is True", "is False", "valid"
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


def check(result: Check) -> None:
    for sink in sinks():
        sink.write_check(result)


def note(level: int, text: str, *values: Any) -> None:
    line = " ".join([text, *map(str, values)])
    for sink in sinks():
        sink.write_note(level, line)


def info(text: str, *values: Any) -> None:
    note(logging.INFO, text, *values)


def warning(text: str, *values: Any) -> None:
    note(logging.WARNING, text, *values)


def error(text: str, *values: Any) -> None:
    note(logging.ERROR, text, *values)
