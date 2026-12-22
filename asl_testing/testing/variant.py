"""@variant: a test (or a test class) for some variants of the device only; on the others it is SKIPPED.

    @variant("A")                       # or @variant("A", "C")
    def test_serial_number(bench): ...

The bench skips it before anything of the test happens: no @after_event, no @precondition, no line in traffic.csv or
spec.csv. On a class and on a test of it both must fit. A name that is not a variant of the bench is an error (a
typing mistake would skip the test everywhere). The same for pytest and unittest.
"""

__author__ = "İsmail Baysal"

import unittest

VARIANT_ATTR = "__asl_variant__"


def variant(*names: str):
    """Marks a test function, method or class: only for these variants."""
    if not names or not all(isinstance(n, str) for n in names):
        raise TypeError('@variant needs the names: @variant("A")')

    def mark(target):
        setattr(target, VARIANT_ATTR, tuple(names))
        return target
    return mark


def variants_of(test) -> list:
    """The @variant names on the class and on the test itself (each a tuple); [] if it is for every variant."""
    from asl_testing.testing.conditions import _parts
    fn, cls = _parts(test)
    marks = [getattr(cls, VARIANT_ATTR, None) if cls is not None else None,
             getattr(getattr(fn, "__func__", fn), VARIANT_ATTR, None) if fn is not None else None]
    return [m for m in marks if m]


def skip_other_variant(test, current, known) -> None:
    """unittest.SkipTest (pytest: SKIPPED too) if the test is not for the variant `current`; ValueError for a name
    that is not in `known`."""
    for names in variants_of(test):
        wrong = [n for n in names if n not in known]
        if wrong:
            raise ValueError(f"@variant({', '.join(map(repr, wrong))}): not a variant of this bench "
                             f"(variants: {', '.join(known) or 'none'})")
        if current not in names:
            raise unittest.SkipTest(f"variant {current}: the test is for {', '.join(names)}")
