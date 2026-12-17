"""verify: named checks for tests. verify_* stops the test when it fails; soft_verify_* notes it and goes on.

    from asl_testing.testing.verify import verify_equal, verify_in, soft_verify_equal

    verify_equal(ret, WriteSuccess, "Status")               # fails: AssertionError, the test stops
    verify_in(vals[1], ("KKK", "ADOP"), "CAMNAME")
    soft_verify_equal(vals[3], "100", "Serial Number")      # fails: noted, the test goes on, FAILED at its end

    verify_equal(actual, expected, name)        actual == expected
    verify_not_equal(actual, expected, name)    actual != expected
    verify_in(actual, values, name)             actual in values
    verify_approx(actual, expected, tol, name)  abs(actual - expected) <= tol
    verify_between(actual, low, high, name)     low <= actual <= high
    verify_less / verify_greater                actual < / > expected
    verify_true / verify_false(actual, name)    bool(actual)
    (each with a soft_verify_* twin)

Every call, passed or failed, is written by asl_testing.testing.log (format: the sinks there). Steps are not here: the
step / soft_step of the project (conftest) are used; the records fall inside the open step.

Soft failures: kept until the end of the test. raise_soft() raises one AssertionError for all of them (and forgets
them): pytest -p asl_testing.testing.pytest_plugin calls it after the test body, bench.end_test() calls it (unittest
tearDown). The infrastructure adds its own: the bench's rules (asl_testing.testing.rules) add a violation with
add_soft(), and a finisher (add_finisher) runs first in raise_soft() / discard_soft(), so the checks made at the end
of a test (a periodic message that stopped, an expected violation that did not come) are in too.
"""

__author__ = "İsmail Baysal"

import threading
from typing import Any, Iterable, Optional

from asl_testing.testing import log
from asl_testing.testing.log import Check

_lock = threading.Lock()
_soft: list[Check] = []


def record(name: str, expected: Any, actual: Any, passed: bool, op: str = "==", soft: bool = False) -> Check:
    """Writes a check; a failed hard one raises AssertionError, a failed soft one is kept."""
    result = Check(name or "value", op, expected, actual, bool(passed), soft)
    log.check(result)
    if not result.passed:
        if soft:
            with _lock:
                _soft.append(result)
        else:
            raise AssertionError(result.text())
    return result


def add_soft(check: Check) -> None:
    """Keeps a soft failure written elsewhere (a rule writes its own line)."""
    with _lock:
        _soft.append(check)


_finishers: list = []


def add_finisher(fn) -> None:
    """fn() runs before the soft failures are raised or dropped (once per test is the finisher's own care)."""
    with _lock:
        if fn not in _finishers:
            _finishers.append(fn)


def remove_finisher(fn) -> None:
    with _lock:
        if fn in _finishers:
            _finishers.remove(fn)


def _finish() -> None:
    with _lock:
        finishers = list(_finishers)
    for fn in finishers:
        fn()


def soft_failures() -> list[Check]:
    """The soft failures kept so far (a copy)."""
    with _lock:
        return list(_soft)


def take_soft_failures() -> list[Check]:
    """The soft failures kept so far; they are forgotten."""
    global _soft
    with _lock:
        taken, _soft = _soft, []
    return taken


def discard_soft() -> None:
    """Runs the finishers and forgets the soft failures (the test failed already; they are in the log)."""
    _finish()
    take_soft_failures()


def raise_soft() -> None:
    """Runs the finishers, then AssertionError listing the soft failures (then forgotten); nothing if none."""
    _finish()
    failures = take_soft_failures()
    if failures:
        lines = "\n".join(f"  {c.text()}" for c in failures)
        raise AssertionError(f"{len(failures)} soft check(s) failed:\n{lines}")


# ---------------------------------------------------------------- the checks

def _equal(a, e, name="", soft=False):
    return record(name, e, a, a == e, "==", soft)


def _not_equal(a, e, name="", soft=False):
    return record(name, e, a, a != e, "!=", soft)


def _in(a, values: Iterable, name="", soft=False):
    values = tuple(values)
    return record(name, values, a, a in values, "in", soft)


def _approx(a, e, tol, name="", soft=False):
    return record(name, f"{e!r} ± {tol!r}", a, abs(a - e) <= tol, "~=", soft)


def _between(a, low, high, name="", soft=False):
    return record(name, (low, high), a, low <= a <= high, "between", soft)


def _less(a, e, name="", soft=False):
    return record(name, e, a, a < e, "<", soft)


def _greater(a, e, name="", soft=False):
    return record(name, e, a, a > e, ">", soft)


def _true(a, name="", soft=False):
    return record(name, True, a, bool(a), "is", soft)


def _false(a, name="", soft=False):
    return record(name, False, a, not a, "is", soft)


def verify_equal(actual, expected, name: str = "") -> Check:
    return _equal(actual, expected, name)


def verify_not_equal(actual, expected, name: str = "") -> Check:
    return _not_equal(actual, expected, name)


def verify_in(actual, values: Iterable, name: str = "") -> Check:
    return _in(actual, values, name)


def verify_approx(actual, expected, tol, name: str = "") -> Check:
    return _approx(actual, expected, tol, name)


def verify_between(actual, low, high, name: str = "") -> Check:
    return _between(actual, low, high, name)


def verify_less(actual, expected, name: str = "") -> Check:
    return _less(actual, expected, name)


def verify_greater(actual, expected, name: str = "") -> Check:
    return _greater(actual, expected, name)


def verify_true(actual, name: str = "") -> Check:
    return _true(actual, name)


def verify_false(actual, name: str = "") -> Check:
    return _false(actual, name)


def soft_verify_equal(actual, expected, name: str = "") -> Check:
    return _equal(actual, expected, name, soft=True)


def soft_verify_not_equal(actual, expected, name: str = "") -> Check:
    return _not_equal(actual, expected, name, soft=True)


def soft_verify_in(actual, values: Iterable, name: str = "") -> Check:
    return _in(actual, values, name, soft=True)


def soft_verify_approx(actual, expected, tol, name: str = "") -> Check:
    return _approx(actual, expected, tol, name, soft=True)


def soft_verify_between(actual, low, high, name: str = "") -> Check:
    return _between(actual, low, high, name, soft=True)


def soft_verify_less(actual, expected, name: str = "") -> Check:
    return _less(actual, expected, name, soft=True)


def soft_verify_greater(actual, expected, name: str = "") -> Check:
    return _greater(actual, expected, name, soft=True)


def soft_verify_true(actual, name: str = "") -> Check:
    return _true(actual, name, soft=True)


def soft_verify_false(actual, name: str = "") -> Check:
    return _false(actual, name, soft=True)
