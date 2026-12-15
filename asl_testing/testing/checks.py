"""Checks of a test: recorded comparisons. A failed check does not stop the test; the test FAILs at the end with
every failed check listed.

    check(what, expected, actual, logic, tolerance, fatal)    the comparison itself (fatal=True: stops at once)
    expect(...)        the same, soft: a value now                       -> FAIL at the end
    require(...)       the same, a precondition: stops the test at once  -> ERROR (the tested behaviour was not reached)
    verify(what, msg, field, expected, within=, since=)   waits up to `within` s for a packet of msg whose field
                       meets expected; since= also looks back in the history:
                           None (default)   only packets from the call on
                           THIS_CASE        from the start of this test case
                           a message        from its last send (verify after a command: since=mode_cmd)
                           a float          from that host time (time.time())
                           an int           from that history mark (msg.rx_history.mark())
    measure(what, value, low=, high=, unit=)   a measured value and its limits in the report; soft

    from asl_testing import Logic, check, step

    with step(requirements=["SRS-101"]):
        comm.send(mode_cmd(mode=2))
        status = comm.wait_new(dev_status, timeout=0.5)
        check(what="Motor Mode", expected=2, actual=status.mode)
        check(what="Supply Voltage", expected=28.0, actual=status.voltage, logic=Logic.IS_APPROX_EQUAL,
              tolerance=0.5)
        check(what="Response Time", expected=(0.0, 0.2), actual=elapsed_s, logic=Logic.IS_BETWEEN)

expected and actual are of the same type: bool, int, float, str and every Enum are different types (1 is not
True, 50 is not 50.0). A wrong type, tolerance without IS_APPROX_EQUAL, an empty what are script errors
(CheckError): the test stops. Strict mode (asl_testing.testing.strict): check only inside a step.

Record in the trace (kind "check"): what, logic ("IS_APPROX_EQUAL(tol=0.5)"), expected, actual, result,
passed, timestamp_utc, step; the report puts them under their steps. Log line:
    [EXPECTED] Motor Mode is equal to 2   PASSED  [SRS-101]

The verdict: the pytest plugin after the body; unittest: a base class of CheckedTestCase (tests/base.py).
"""

__author__ = "İsmail Baysal"

import inspect
import logging
import math
import unittest
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Optional, Union

from asl_testing.testing import trace
from asl_testing.testing.marks import PreconditionFailed
from asl_testing.testing.spec import report_id, spec_of
from asl_testing.testing.trace import StepError

log = logging.getLogger("asl_testing.check")


class Logic(Enum):
    IS_EQUAL = "is equal to"
    IS_NOT_EQUAL = "is not equal to"
    IS_BETWEEN = "is between"                   # expected = (low, high), closed
    IS_NOT_BETWEEN = "is not between"
    IS_IN_LIST = "is in"                        # expected = a list
    IS_NOT_IN_LIST = "is not in"
    IS_GREATER = "is greater than"
    IS_LESS = "is less than"
    IS_GREATER_OR_EQUAL = "is greater than or equal to"
    IS_LESS_OR_EQUAL = "is less than or equal to"
    IS_APPROX_EQUAL = "is approximately"        # abs(actual - expected) <= tolerance


class CheckError(StepError):
    """check() written wrong (type mismatch, tolerance with another logic ...): a script error, the test stops."""


class CheckFailed(AssertionError):
    """The checks of the test failed (raised by the verdict, or at once by fatal=True)."""


_RANGE = (Logic.IS_BETWEEN, Logic.IS_NOT_BETWEEN)
_LIST = (Logic.IS_IN_LIST, Logic.IS_NOT_IN_LIST)
_ORDER = (Logic.IS_GREATER, Logic.IS_LESS, Logic.IS_GREATER_OR_EQUAL, Logic.IS_LESS_OR_EQUAL, Logic.IS_APPROX_EQUAL)


def check(*, what: str, expected: Any, actual: Any, logic: Logic = Logic.IS_EQUAL,
          tolerance: Optional[float] = None, fatal: bool = False) -> bool:
    """Compares actual with expected by logic, records it, returns True if it passed.

    Failed: the test goes on and FAILs at the end; fatal=True: fails the test now (later steps are pointless).
    """
    from asl_testing.testing import strict
    if not isinstance(what, str) or not what.strip():
        raise CheckError("check(what=...): name the checked quantity as in the requirement")
    current = trace.current()
    if strict.enabled and (current is None or current.step_open is None):
        raise CheckError(f"check {what!r}: only inside `with step(requirements=[...])`")
    logic = Logic[logic] if isinstance(logic, str) else logic
    actual = _plain(actual)
    _validate(what, expected, actual, logic, tolerance)
    passed = _evaluate(expected, actual, logic, tolerance)
    logic_text = logic.name if tolerance is None else f"{logic.name}(tol={tolerance})"
    step_info = current.step_open if current is not None else None
    requirements = list((step_info or {}).get("requirements") or (current.requirements if current else ()))
    record = {"what": what, "logic": logic_text, "expected": _text(expected), "actual": _text(actual),
              "passed": passed, "timestamp_utc": datetime.now(timezone.utc).isoformat()}
    trace.check(what, passed, "" if passed else f"expected {logic.value} {_text(expected)}, actual {_text(actual)}",
                **{k: v for k, v in record.items() if k not in ("what", "passed")})
    log.log(logging.INFO if passed else logging.ERROR, "[EXPECTED] %s %s %s   %s%s",
            what, logic.value, _text(expected) + (f" ± {tolerance}" if tolerance is not None else ""),
            "PASSED" if passed else f"FAILED (actual: {_text(actual)})",
            f"  [{', '.join(requirements)}]" if requirements else "")
    if not passed and current is not None:
        current.failures.append({**record, "step": (step_info or {}).get("title", "")})
    if fatal and not passed:
        raise CheckFailed(summary(take_failures()) if current is not None else
                          f"{what}: expected={_text(expected)} ({logic_text}) actual={_text(actual)}")
    return passed


class _ThisCase:
    def __repr__(self) -> str:
        return "THIS_CASE"


THIS_CASE = _ThisCase()             # since=THIS_CASE: from the start of this test case


def expect(*, what: str, expected: Any, actual: Any, logic: Logic = Logic.IS_EQUAL,
           tolerance: Optional[float] = None) -> bool:
    """A value now meets expected; soft (the test goes on, FAILs at the end)."""
    return check(what=what, expected=expected, actual=actual, logic=logic, tolerance=tolerance)


def require(*, what: str, expected: Any, actual: Any, logic: Logic = Logic.IS_EQUAL,
            tolerance: Optional[float] = None) -> None:
    """A precondition of the test: recorded; not met -> PreconditionFailed now, the test is an ERROR (not a FAIL:
    the tested behaviour was not reached)."""
    if check(what=what, expected=expected, actual=actual, logic=logic, tolerance=tolerance):
        return
    current = trace.current()
    failed = current.failures.pop() if current is not None and current.failures else None
    detail = (f"{failed['what']}: expected={failed['expected']} ({failed['logic']}) actual={failed['actual']}"
              if failed else what)
    raise PreconditionFailed(f"precondition not met: {detail}")


def verify(*, what: str, msg, field: Union[str, Callable[[Any], Any]], expected: Any,
           logic: Logic = Logic.IS_EQUAL, tolerance: Optional[float] = None, within: float = 1.0,
           since: Any = None, fatal: bool = False):
    """Waits up to `within` seconds for a packet of msg whose field meets expected (by logic); since= looks back in
    the history too (see the module docstring). Recorded like check(): actual is the matching value, or the last
    value seen. Returns the values of the matching packet (snapshot), or None.

        comm.send(mode_cmd)
        verify(what="Motor Mode", msg=status, field="mode", expected=2, within=0.5, since=mode_cmd)
        verify(what="Latitude", msg=status, field="nav.lat", expected=(39.0, 40.0), logic=Logic.IS_BETWEEN,
               since=THIS_CASE)
    """
    history = getattr(msg, "rx_history", None)
    if history is None:
        raise CheckError(f"verify {what!r}: {type(msg).__name__} is not received (no RX history)")
    logic = Logic[logic] if isinstance(logic, str) else logic
    read = field if callable(field) else (lambda values: _path(values, field))
    seen: list = []

    def meets(values) -> bool:
        actual = _plain(read(values))
        if not seen:
            _validate(what, expected, actual, logic, tolerance)
        seen[:] = [actual]
        return _evaluate(expected, actual, logic, tolerance)

    found = None
    start = _since(what, history, since)
    if isinstance(start, float):                            # a time: the records from then, then the new ones
        mark = history.mark()
        for record in history.since(0):
            if record.host_time >= start and meets(record.snapshot()):
                found = record
                break
    else:
        mark = start
    if found is None:
        found = history.wait_for(meets, mark, within)
    trace.note(f"verify {what}: waited up to {within} s", since=repr(since) if since is not None else "call")
    if found is not None:
        check(what=what, expected=expected, actual=_plain(read(found.snapshot())), logic=logic,
              tolerance=tolerance, fatal=fatal)
        return found.snapshot()
    if seen:
        check(what=what, expected=expected, actual=seen[0], logic=logic, tolerance=tolerance, fatal=fatal)
    else:
        last = history.last()
        shown = f" (last before: {_text(_plain(read(last.snapshot())))})" if last is not None else ""
        _no_packet(what, expected, logic, tolerance, within, type(msg).__name__, fatal, shown)
    return None


def measure(*, what: str, value: Union[int, float], low: Optional[float] = None, high: Optional[float] = None,
            unit: str = "") -> bool:
    """A measured value in the report with its limits (low <= value <= high; either may be left out); soft."""
    if isinstance(value, bool) or not isinstance(_plain(value), (int, float)):
        raise CheckError(f"measure {what!r}: value is a number, not {_kind(value)}")
    if low is None and high is None:
        raise CheckError(f"measure {what!r}: give low and / or high")
    value = float(_plain(value))
    label = f"{what} [{unit}]" if unit else what
    if low is not None and high is not None:
        return check(what=label, expected=(float(low), float(high)), actual=value, logic=Logic.IS_BETWEEN)
    if low is not None:
        return check(what=label, expected=float(low), actual=value, logic=Logic.IS_GREATER_OR_EQUAL)
    return check(what=label, expected=float(high), actual=value, logic=Logic.IS_LESS_OR_EQUAL)


def take_failures() -> list[dict]:
    """Failed checks of the current test not yet reported (they are reported once)."""
    current = trace.current()
    if current is None:
        return []
    failures, current.failures = current.failures, []
    return failures


def summary(failures: list[dict]) -> str:
    """"DEV_MODES-TC001: 2 checks FAILED" and one line per check: [step] what: expected=X (LOGIC) actual=Y."""
    current = trace.current()
    name = current.tc_id if current is not None else "test"
    lines = [f"{name}: {len(failures)} check{'s' if len(failures) != 1 else ''} FAILED"]
    for f in failures:
        where = f"[{f['step']}] " if f.get("step") else ""
        lines.append(f"  {where}{f['what']}: expected={f['expected']} ({f['logic']}) actual={f['actual']}")
    return "\n".join(lines)


def verdict() -> None:
    """Raises CheckFailed with the failed checks of the test (none: nothing)."""
    failures = take_failures()
    if failures:
        raise CheckFailed(summary(failures))


class CheckedTestCase(unittest.TestCase):
    """unittest base: the test gets a trace (if no runner gave one) and FAILs after its body when a check
    failed, like under pytest. A project's base class derives from it (tests/base.py CommTestCase does)."""

    def run(self, result=None):
        if trace.current() is not None:                         # pytest: the plugin's trace
            return super().run(result)
        info = spec_of(getattr(self, self._testMethodName, None))
        file = inspect.getsourcefile(type(self)) or ""
        trace.begin(self.id(), report_id(info, file, self._testMethodName, self.id()),
                    info.requirements if info else ())
        try:
            return super().run(result)
        finally:
            trace.end()

    def _callTestMethod(self, method):
        out = method()
        verdict()
        return out


# ---------------------------------------------------------------- helpers

def _since(what: str, history, since):
    """Start of the look of verify: a history mark (int) or a host time (float)."""
    if since is None:
        return history.mark()
    if since is THIS_CASE:
        current = trace.current()
        if current is None:
            raise CheckError(f"verify {what!r}: since=THIS_CASE needs a running test case")
        return float(current.started)
    if isinstance(since, bool):
        raise CheckError(f"verify {what!r}: since is None, THIS_CASE, a message, a time or a mark")
    if isinstance(since, int):
        return since
    if isinstance(since, float):
        return since
    sent = getattr(since, "tx_host_time", None)
    if hasattr(since, "tx_host_time"):
        if sent is None:
            raise CheckError(f"verify {what!r}: since={type(since).__name__}, which was not sent yet")
        return float(sent)
    raise CheckError(f"verify {what!r}: since is None, THIS_CASE, a message, a time or a mark, "
                     f"not {_kind(since)}")


def _path(values, field: str):
    value = values
    for part in field.split("."):
        value = getattr(value, part)
    return value


def _no_packet(what, expected, logic, tolerance, within, name, fatal, last: str = "") -> None:
    """verify found no packet at all: a failed check with actual "no packet"."""
    logic_text = logic.name if tolerance is None else f"{logic.name}(tol={tolerance})"
    current = trace.current()
    step_info = current.step_open if current is not None else None
    record = {"what": what, "logic": logic_text, "expected": _text(expected), "actual": f"no new {name} packet{last}",
              "passed": False, "timestamp_utc": datetime.now(timezone.utc).isoformat()}
    trace.check(what, False, f"no new {name} packet within {within} s",
                **{k: v for k, v in record.items() if k not in ("what", "passed")})
    log.error("[EXPECTED] %s %s %s   FAILED (no new %s packet within %s s)", what, logic.value, _text(expected),
              name, within)
    if current is not None:
        current.failures.append({**record, "step": (step_info or {}).get("title", "")})
    if fatal:
        raise CheckFailed(summary(take_failures()) if current is not None else f"{what}: no {name} packet")


def _plain(value):
    """A field object with .val (special field types) -> its value."""
    if not isinstance(value, (Enum, bool, int, float, str)) and hasattr(value, "val"):
        return value.val
    return value


def _kind(value) -> str:
    return type(value).__qualname__


def _same(expected, actual, what: str) -> None:
    if type(expected) is not type(actual):
        raise CheckError(f"check {what!r}: expected is {_kind(expected)} ({expected!r}), actual is "
                         f"{_kind(actual)} ({actual!r}); write the expected value with the type of the actual one")


def _validate(what, expected, actual, logic: Logic, tolerance) -> None:
    if tolerance is not None and logic is not Logic.IS_APPROX_EQUAL:
        raise CheckError(f"check {what!r}: tolerance only with Logic.IS_APPROX_EQUAL")
    if logic is Logic.IS_APPROX_EQUAL:
        if tolerance is None or isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or tolerance < 0:
            raise CheckError(f"check {what!r}: IS_APPROX_EQUAL needs tolerance >= 0 (from the requirement)")
    if logic in _RANGE:
        if not isinstance(expected, (tuple, list)) or len(expected) != 2:
            raise CheckError(f"check {what!r}: {logic.name} needs expected=(low, high)")
        for bound in expected:
            _same(bound, actual, what)
        return
    if logic in _LIST:
        if not isinstance(expected, (tuple, list, set, frozenset)) or not expected:
            raise CheckError(f"check {what!r}: {logic.name} needs expected=[...] (not empty)")
        for item in expected:
            _same(item, actual, what)
        return
    _same(expected, actual, what)
    if logic in _ORDER and (isinstance(actual, (bool, Enum)) or not isinstance(actual, (int, float, str))):
        raise CheckError(f"check {what!r}: {logic.name} compares numbers, not {_kind(actual)}")
    if logic is Logic.IS_APPROX_EQUAL and isinstance(actual, str):
        raise CheckError(f"check {what!r}: IS_APPROX_EQUAL compares numbers, not str")


def _evaluate(expected, actual, logic: Logic, tolerance) -> bool:
    if logic is Logic.IS_EQUAL:
        return actual == expected
    if logic is Logic.IS_NOT_EQUAL:
        return actual != expected
    if logic is Logic.IS_BETWEEN:
        return expected[0] <= actual <= expected[1]
    if logic is Logic.IS_NOT_BETWEEN:
        return not expected[0] <= actual <= expected[1]
    if logic is Logic.IS_IN_LIST:
        return actual in expected
    if logic is Logic.IS_NOT_IN_LIST:
        return actual not in expected
    if logic is Logic.IS_GREATER:
        return actual > expected
    if logic is Logic.IS_LESS:
        return actual < expected
    if logic is Logic.IS_GREATER_OR_EQUAL:
        return actual >= expected
    if logic is Logic.IS_LESS_OR_EQUAL:
        return actual <= expected
    return math.isfinite(actual) and abs(actual - expected) <= tolerance     # IS_APPROX_EQUAL


def _text(value) -> str:
    if isinstance(value, Enum):
        return f"{type(value).__name__}.{value.name}"
    if isinstance(value, (tuple, list, set, frozenset)):
        return "[" + ", ".join(_text(v) for v in value) + "]"
    return repr(value) if isinstance(value, str) else str(value)
