"""check(): a recorded comparison of the test. A failed check does not stop the test; the test FAILs at the end
with every failed check listed (fatal=True: stops at once).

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
(CheckError): the test stops. Strict mode (asl_testing.strict): check only inside a step.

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
from typing import Any, Optional

from asl_testing import trace
from asl_testing.spec import report_id, spec_of
from asl_testing.trace import StepError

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
    from asl_testing import strict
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
