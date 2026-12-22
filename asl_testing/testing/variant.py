"""@variant: a test (or a test class) for some variants of the device only; on the others it is SKIPPED.

    @variant("A")                       # or @variant("A", "C")
    def test_serial_number(bench): ...

    @variant(has="status.serial")       # on every variant that has this signal; a new variant needs no change here
    def test_serial_number(bench): ...

The bench skips it before anything of the test happens: no @after_event, no @precondition, no line in traffic.csv or
spec.csv. On a class and on a test of it both must fit. A name that is not a variant of the bench is an error (a
typing mistake would skip the test everywhere). The same for pytest and unittest.
"""

__author__ = "İsmail Baysal"

import unittest
from typing import NamedTuple, Optional

VARIANT_ATTR = "__asl_variant__"


class Mark(NamedTuple):
    names: tuple                        # () : any variant
    has: Optional[str]                  # None: no signal asked for

    def __str__(self) -> str:
        asked = ([", ".join(self.names)] if self.names else []) + ([f"variants with {self.has}"] if self.has else [])
        return ", ".join(asked)


def variant(*names: str, has: Optional[str] = None):
    """Marks a test function, method or class: only for these variants / those with the signal has (given both:
    both must fit)."""
    if not (names or has) or not all(isinstance(n, str) for n in names) or not isinstance(has, (str, type(None))):
        raise TypeError('@variant needs names or a signal: @variant("A"), @variant(has="status.serial")')

    def mark(target):
        if VARIANT_ATTR in vars(target):
            raise TypeError(f'{target.__name__}: one @variant only, @variant("A", has="status.serial")')
        setattr(target, VARIANT_ATTR, Mark(names, has))
        return target
    return mark


def variants_of(test) -> list[Mark]:
    """The @variant marks on the class and on the test itself; [] if it is for every variant."""
    from asl_testing.testing.conditions import _parts
    fn, cls = _parts(test)
    marks = [getattr(cls, VARIANT_ATTR, None) if cls is not None else None,
             getattr(getattr(fn, "__func__", fn), VARIANT_ATTR, None) if fn is not None else None]
    return [m for m in marks if m]


def skip_other_variant(test, bench) -> None:
    """unittest.SkipTest (pytest: SKIPPED too) if the test is not for the variant of the bench; ValueError for a name
    or a signal that is not there on any variant."""
    for mark in variants_of(test):
        wrong = [n for n in mark.names if n not in bench.variants]
        if wrong:
            raise ValueError(f"@variant({', '.join(map(repr, wrong))}): not a variant of this bench "
                             f"(variants: {', '.join(bench.variants) or 'none'})")
        if mark.has and bench.signals is None:
            raise ValueError(f"@variant(has={mark.has!r}): the bench has no signals (Variant(signals=...))")
        fits = not mark.names or bench.variant in mark.names
        has = not mark.has or bench.signals.has(mark.has)       # asked in any case: a wrong name is an error
        if not (fits and has):
            raise unittest.SkipTest(f"variant {bench.variant}: the test is for {mark}")
