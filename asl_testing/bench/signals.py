"""Variants of the device: the station says which one the desk has, the bench makes only the messages of that one.

    # stations/lab_b.toml (before the first [section])
    variant = "B"

    # lib/project/variants.py
    VARIANTS = {"A": "lib.icd.variant_a.signals:SignalsA",
                "B": "lib.icd.variant_b.signals:SignalsB"}

    # lib/icd/variant_b/signals.py
    class SignalsB(Signals):
        def build(self):                            # the message objects of the variant
            self.status = status_b1(RT, 1)
            self.command = command_b1(RT, 11)

    bench = Bench(STATION, Channels, [ProjectBase, Bus1553], variants=VARIANTS)
    bench.variant                                   # "B"
    bench.signals.status                            # the same name in every variant

Make the objects in build(), not at module level: an object registers itself when it is made, and the messages of the
other variant would then wait on a channel this desk does not have. The message classes may be imported anywhere.

build() runs when the bench opens (before the nodes and the DUT); the objects it made leave the registry when the
bench closes, so a bench of another variant can follow in the same process.

A test for some variants only: @variant("A") (asl_testing/testing/variant.py).
"""

__author__ = "İsmail Baysal"

from typing import Optional

from asl_testing.bench.station import load
from asl_testing.message.base import BaseMessageStructure


class Signals:
    """The messages of one variant under common names; a subclass per variant writes build()."""

    def __init__(self, bench, variant: str):
        self.bench = bench
        self.variant = variant
        self._made: list = []                       # objects build() registered

    def __repr__(self) -> str:
        return f"<{type(self).__name__} variant {self.variant}>"

    def build(self) -> None:
        """Makes the messages of the variant as attributes: self.status = status_a(...)."""
        raise NotImplementedError(f"{type(self).__name__}.build() is not written")

    # ---------------------------------------------------------------- called by the bench

    def attach(self) -> None:
        before = {id(msg) for msg in self._registered()}
        try:
            self.build()
        finally:
            self._made = [msg for msg in self._registered() if id(msg) not in before]
        families = [id(reg) for project in self.bench.comm.projects for reg in project.families()]
        for name, value in vars(self).items():
            if isinstance(value, BaseMessageStructure) and id(value._registry) not in families:
                raise ValueError(f"{type(self).__name__}.{name}: the project class of {type(value).__name__} is not in "
                                 f"the projects of the bench, its packets would be unknown")

    def close(self) -> None:
        for msg in self._made:
            if any(msg is m for m in msg._registry.all):    # not replaced by a later object like it
                msg._registry.remove(msg)
        self._made = []

    def _registered(self) -> list:
        return [msg for project in self.bench.comm.projects for reg in project.families() for msg in reg.all]


def signals_class(name: Optional[str], variants: Optional[dict], where="the station") -> Optional[type]:
    """The Signals class of the station's variant; None without variants. Only that class is imported."""
    if not variants:
        if name is not None:
            raise ValueError(f'{where}: variant = "{name}", but the bench has no variants (Bench(..., variants=VARIANTS))')
        return None
    if name not in variants:
        what = "no variant" if name is None else f"unknown variant {name!r}"
        raise ValueError(f'{where}: {what}; write variant = "..." with one of: {", ".join(variants)}')
    found = variants[name]
    if isinstance(found, str):
        found = load(f"variant {name!r}", found)
    if not (isinstance(found, type) and issubclass(found, Signals)):
        raise ValueError(f"variant {name!r}: {found!r} is not a Signals class")
    return found
