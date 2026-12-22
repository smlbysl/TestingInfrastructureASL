"""The table of the device's variants: everything a variant does differently, in one place.

    # lib/project/variants.py
    VARIANTS = {
        "A": Variant(signals="lib.icd.variant_a:SignalsA", values={"boot_time": 3.0, "temp_max": 85}),
        "B": Variant(signals="lib.icd.variant_b:SignalsB", values={"boot_time": 5.0, "temp_max": 70},
                     dut="lib.project.dut:DutB", rules="lib.project.rules:rules_b"),
        "C": Variant(base="A", values={"temp_max": 95}),        # like A, one limit differs
    }

    # stations/lab_b.toml, before the first [section]: which one the desk has
    variant = "B"

    bench = Bench(STATION, Channels, [ProjectBase], variants=VARIANTS)
    bench.variant                   # "B"
    bench.signals.status            # signals: the messages (asl_testing/bench/signals.py)
    bench.values.boot_time          # values: limits, times, addresses ... of the variant; read only

Every argument is optional:

    signals   the Signals class of the variant; none: bench.signals is None
    values    name -> value. Every variant must have the same names: a name missing in one is an error at once,
              not in the middle of a run on that variant
    dut       the Dut class, instead of [dut] of the station
    rules     rules of every test on this variant, beside Bench(rules=...): a list, or a function that returns one
    base      another variant to start from: what is not written comes from it, values name by name; signals, dut
              and rules that are written take the place of those of the base

Classes and functions are better written as "module:name": only those of the chosen variant are then imported. What
a desk has (lines, adapters, nodes, power) is not here but in its station file.
"""

__author__ = "İsmail Baysal"

import keyword
from typing import Optional

from asl_testing.bench.dut import Dut
from asl_testing.bench.signals import Signals
from asl_testing.bench.station import load
from asl_testing.testing.rules import rule_list


class Values:
    """The values of a variant as attributes, read only."""

    def __init__(self, values: dict, owner: str):
        vars(self).update(values)
        vars(self)["_owner"] = owner

    def __getattr__(self, name: str):               # only for a name that is not there
        if name.startswith("_"):
            raise AttributeError(name)
        have = ", ".join(n for n in vars(self) if n != "_owner") or "none"
        raise AttributeError(f"{self._owner} has no value {name!r} (values: {have})")

    def __setattr__(self, name: str, value) -> None:
        raise AttributeError(f"{name}: bench.values is read only, write it in the table of the variants")

    def __repr__(self) -> str:
        return "Values(" + ", ".join(f"{n}={v!r}" for n, v in vars(self).items() if n != "_owner") + ")"


class Variant:
    """One line of the table: what this variant does differently."""

    def __init__(self, *, signals=None, values: Optional[dict] = None, dut=None, rules=None,
                 base: Optional[str] = None):
        for name in values or {}:
            if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name) or name[0] == "_":
                raise ValueError(f"values: {name!r} cannot be read as bench.values.<name>")
        self.signals = signals
        self.values = dict(values or {})
        self.dut = dut
        self.rules = rules
        self.base = base

    def __repr__(self) -> str:
        return "Variant(" + ", ".join(f"{k}={v!r}" for k, v in vars(self).items() if v not in (None, {})) + ")"

    # ---------------------------------------------------------------- what the bench takes from the chosen one

    def signals_class(self) -> Optional[type]:
        return self._class("signals", self.signals, Signals)

    def dut_class(self) -> Optional[type]:
        return self._class("dut", self.dut, Dut)

    def rule_list(self) -> list:
        return rule_list(load("variant rules", self.rules) if isinstance(self.rules, str) else self.rules)

    @staticmethod
    def _class(what: str, found, kind: type) -> Optional[type]:
        if isinstance(found, str):
            found = load(f"variant {what}", found)
        if found is not None and not (isinstance(found, type) and issubclass(found, kind)):
            raise ValueError(f"variant {what}: {found!r} is not a {kind.__name__} class")
        return found


def select_variant(name: Optional[str], variants: Optional[dict], where="the station") -> Optional[Variant]:
    """The variant of the station with its base filled in; None without variants. The whole table is checked, but
    nothing it names is imported."""
    if not variants:
        if name is not None:
            raise ValueError(f'{where}: variant = "{name}", but the bench has no variants (Bench(..., variants=VARIANTS))')
        return None
    whole = {n: _with_base(n, variants) for n in variants}
    every = list(dict.fromkeys(key for v in whole.values() for key in v.values))
    missing = [f"{n}: {', '.join(lack)}" for n, v in whole.items() if (lack := [k for k in every if k not in v.values])]
    if missing:
        raise ValueError(f"variants: every variant needs the same values; missing in {'; '.join(missing)}")
    if name not in whole:
        what = "no variant" if name is None else f"unknown variant {name!r}"
        raise ValueError(f'{where}: {what}; write variant = "..." with one of: {", ".join(variants)}')
    return whole[name]


def _with_base(name: str, variants: dict) -> Variant:
    chain: list = []
    at: Optional[str] = name
    while at is not None:
        if at in chain:
            raise ValueError(f"variant {name!r}: base goes round in a circle ({' -> '.join([*chain, at])})")
        if at not in variants:
            raise ValueError(f"variant {chain[-1]!r}: base {at!r} is not in the table ({', '.join(variants)})")
        if not isinstance(variants[at], Variant):
            raise ValueError(f"variant {at!r}: Variant(...) expected, not {variants[at]!r}")
        chain.append(at)
        at = variants[at].base
    line = [variants[n] for n in chain]                 # the variant itself first, then its bases

    def first(what: str):
        return next((getattr(v, what) for v in line if getattr(v, what) is not None), None)
    values: dict = {}
    for v in reversed(line):
        values.update(v.values)
    return Variant(signals=first("signals"), values=values, dut=first("dut"), rules=first("rules"))
