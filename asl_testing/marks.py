"""Decorators of a test that work the same in pytest and unittest: rules, allowed rules, preconditions, variant.

    @use_rules(speed_in_range, Counter(comut, "messageCounter"))     # a class: every test of it
    class TestMotor(CommTestCase):                                  # (a pytest class or function the same)

        @allow("integrity")                                         # this rule only warns in the test
        @precondition(dut_operational)                              # runs before the body; fails -> ERROR
        def test_bad_crc(self): ...

The decorators only write lists on the function / class; the runner reads them (tests/base.py CommTestCase,
the comm fixture of asl_testing/pytest_plugin.py) with of(test, cls). A precondition is a function of the
bench: fn(bench) -> None / True (fine), False or an exception (not fine: the test is an ERROR, not a FAIL).
"""

__author__ = "İsmail Baysal"

from typing import Callable

from asl_testing import trace

import unittest

RULES, ALLOW, PRECONDITIONS = "__asl_rules__", "__asl_allow__", "__asl_preconditions__"
VARIANTS = "__asl_variants__"


class PreconditionFailed(Exception):
    """A precondition of the test did not hold: the test is an ERROR (the tested behaviour was not reached)."""


def _add(key: str, items):
    def mark(target):
        setattr(target, key, list(target.__dict__.get(key, ())) + list(items))
        return target
    return mark


def use_rules(*rules):
    """Rules checked while the test runs (on a class: every test of it). Rule objects (ready rules, @rule)."""
    return _add(RULES, rules)


def allow(*names: str):
    """These rules only warn in the test (the violations stay in the report)."""
    return _add(ALLOW, names)


def precondition(*fns: Callable):
    """Functions fn(bench) run before the test body, in order; the first that fails makes the test an ERROR."""
    return _add(PRECONDITIONS, fns)


def variant(*names: str):
    """The test (or every test of the class) runs only on these variants of the DUT; on another one it is
    skipped ("variant A"). The variant is the station's (variant = "B") or the bench's."""
    return _add(VARIANTS, names)


def variants_of(test, cls=None) -> list[str]:
    """Variants a test is limited to ([]: every variant)."""
    found = []
    for target in (list(reversed(cls.__mro__)) if cls is not None else []) + [getattr(test, "__func__", test)]:
        found.extend(getattr(target, "__dict__", {}).get(VARIANTS, ()))
    return found


def skip_variant(bench, test, cls=None) -> None:
    """unittest.SkipTest (a skip in pytest too) when the bench's variant is not one of the test's."""
    names = variants_of(test, cls)
    current = getattr(bench, "variant", "") or ""
    if names and current not in names:
        raise unittest.SkipTest(f"variant {current or '(none)'}; the test is for {', '.join(names)}")


def of(test, cls=None) -> tuple[list, list, list]:
    """(rules, allowed names, preconditions) of a test function and its class (class first)."""
    found = ([], [], [])
    targets = list(reversed(cls.__mro__)) if cls is not None else []      # base classes first
    targets.append(getattr(test, "__func__", test))
    for target in targets:
        attrs = getattr(target, "__dict__", {})
        for i, key in enumerate((RULES, ALLOW, PRECONDITIONS)):
            found[i].extend(attrs.get(key, ()))
    return found


def apply(bench, test, cls=None) -> None:
    """Adds the rules and allows of the test to bench.rules, then runs its preconditions (PreconditionFailed)."""
    skip_variant(bench, test, cls)
    rules, allowed, preconditions = of(test, cls)
    if rules:
        bench.rules.add(*rules)
    if allowed:
        bench.rules.allow(*allowed)
    for fn in preconditions:
        name = getattr(fn, "__name__", repr(fn))
        try:
            ok = fn(bench) is not False
            detail = "" if ok else "returned False"
        except Exception as error:
            ok, detail = False, f"{type(error).__name__}: {error}"
        trace.check(f"precondition {name}", ok, detail)
        if not ok:
            raise PreconditionFailed(f"precondition {name} not met: {detail}")
