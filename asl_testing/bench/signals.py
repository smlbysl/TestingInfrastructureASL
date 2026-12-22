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

The common names are written once, as annotations of a parent class; an attribute is a message or a group (values of
one or more messages under common names: RxGroup, TxGroup, asl_testing/bench/group.py):

    class DeviceSignals(Signals):
        status: Status                              # an RxGroup
        command: Command                            # a TxGroup
        health: Health                              # variant A has none: self.health = None in its build()

Every name must be set in build(), and every name of a group must be found in its messages: when the bench opens, all
mistakes are written in one error.

A test for some variants only: @variant("A"), @variant(has="status.serial") (asl_testing/testing/variant.py).
"""

__author__ = "İsmail Baysal"

from typing import Optional

from asl_testing.bench.group import Arrivals, Group, declared_names, join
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
        self.make()
        join(self.bench, self.groups())

    def make(self) -> None:
        """build() and the check of what it set (asl-ui does only this: nothing is opened)."""
        before = {id(msg) for msg in self._registered()}
        try:
            self.build()
        finally:
            self._made = [msg for msg in self._registered() if id(msg) not in before]
        problems = [f"{name} is not set in build() (None if this variant does not have it)"
                    for name in declared_names(type(self), Signals) if not hasattr(self, name)]
        families = [id(reg) for project in self.bench.comm.projects for reg in project.families()]
        for name, value in vars(self).items():
            messages = value.messages if isinstance(value, Group) else [value]
            for msg in messages:
                if isinstance(msg, BaseMessageStructure) and id(msg._registry) not in families:
                    problems.append(f"{name}: the project class of {type(msg).__name__} is not in the projects of the "
                                    f"bench, its packets would be unknown")
            if isinstance(value, Group):
                problems += [f"{name}: {why}" for why in value.problems()]
        if problems:
            raise ValueError(f"{type(self).__name__} (variant {self.variant}):\n  " + "\n  ".join(problems))

    def channels(self) -> list[str]:
        """Names of the channels the messages are on: the lines a station of this variant needs."""
        messages = [m for v in vars(self).values() for m in (v.messages if isinstance(v, Group) else [v])]
        return sorted({m.channel.name for m in messages
                       if isinstance(m, BaseMessageStructure) and m.channel is not None})

    def groups(self) -> list[Group]:
        """The groups (a scope of the bench keeps and puts back what a test writes to them)."""
        return [value for value in vars(self).values() if isinstance(value, Group)]

    def arrivals(self, path: str, whole: bool = True) -> Optional[Arrivals]:
        """The arrivals of "status" or "status.mode" for a handler or a rule; None if this variant does not have it."""
        if not self.has(path):
            return None
        name, _, field = path.partition(".")
        return Arrivals(getattr(self, name), field or None, whole)

    def has(self, path: str) -> bool:
        """This variant has the signal: "status" or "status.serial"; ValueError for a name no variant can have."""
        name, _, field = path.partition(".")
        if name not in declared_names(type(self), Signals) and not hasattr(self, name):
            raise ValueError(f"{path!r}: {type(self).__name__} has no {name!r} (write it as an annotation of the common "
                             f"class, and self.{name} = None in a variant without it)")
        value = getattr(self, name, None)
        if value is None or not field:
            return value is not None
        if not isinstance(value, Group):
            raise ValueError(f"{path!r}: {name} is a single message here; has= asks for a name of a group")
        if field not in value.declared():
            raise ValueError(f"{path!r}: {type(value).__name__} has no {field!r} ({', '.join(value.declared())})")
        return field in value.names()

    def close(self) -> None:
        for msg in self._made:
            if any(msg is m for m in msg._registry.all):    # not replaced by a later object like it
                msg._registry.remove(msg)
        self._made = []

    def _registered(self) -> list:
        return [msg for project in self.bench.comm.projects for reg in project.families() for msg in reg.all]
