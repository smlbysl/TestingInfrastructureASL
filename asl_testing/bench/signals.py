"""Signals: the messages of one variant of the device, under the names the tests use.

    # lib/icd/variant_b/__init__.py
    class SignalsB(Signals):
        def build(self):                            # the message objects of the variant
            self.status = status_b(DEV, TEST, 0x60)
            self.command = command_b(TEST, DEV, 0x62)

    # lib/project/variants.py: the table (asl_testing/bench/variants.py); the station picks the variant
    VARIANTS = {"A": Variant(signals="lib.icd.variant_a:SignalsA"), "B": Variant(signals="lib.icd.variant_b:SignalsB")}

    bench.signals.status                            # the same name in every variant

Make the objects in build(), not at module level: an object registers itself when it is made, and the messages of the
other variant would then wait on a channel this desk does not have. The message classes may be imported anywhere.

build() runs when the bench opens (before the nodes and the DUT); the objects it made leave the registry when the
bench closes, so a bench of another variant can follow in the same process.

A test for some variants only: @variant("A") (asl_testing/testing/variant.py).
"""

__author__ = "İsmail Baysal"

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
