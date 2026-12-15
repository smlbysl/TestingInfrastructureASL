"""Scopes of what a test sets up: the test (default), its suite (test group), the run.

    with bench.for_suite():                         # what is made here stays until the suite (test group) ends
        bench.adapter.set_filter(ch, [[0x21]])
    with bench.for_run():                           # stays until the bench closes
        bench.rules.defaults ...

What a test does is taken back at its end (end_test): its subscribers, periodic sends, messages, rules, node
attributes, filters and config, PSU values, signal outputs. A for_suite() / for_run() block, also inside a
test (a precondition with scope="suite"), moves what it made / changed to the suite or the run:

    subscribers         kept (bench.keep)
    periodic sends      kept (bench.keep_sending: reset() starts them again if a test stopped them)
    new messages        kept (bench.keep_message)
    rules added         appended to rules.defaults (every next test has them)
    node attributes     kept (node.reset() puts them back after every test)
    filters, config     not taken back by end_test (adapter.keep_since)
    PSU values          not taken back by end_test, and the defaults of reset()
    signal outputs      not taken back by end_test (the whole buffer of the group)

The end of the suite (the next test has another suite, or the bench closes) takes back what its blocks did,
the last first. What a run block did stays until close(). Power on / off and the DUT state are never taken
back: a precondition makes the state its test needs (asl_testing/testing/preconditions.py).

The suite of a test is its test group: the pytest / unittest class, or the module of a function test. The
pytest plugin and BenchTestCase give it to bench.reset(suite=...) / begin_test(suite=...).
"""

__author__ = "İsmail Baysal"

import copy
from typing import Optional

_MISSING = object()


class Keeping:
    """One for_suite() / for_run() block: what is there at its start, and after it what it made."""

    def __init__(self, bench, scope: str):
        self.bench, self.scope = bench, scope
        comm = bench.comm
        self.subs = set(comm.bus.subscribers())
        self.sends = {id(m) for m in comm.tx.running()}
        self.msgs = {id(m) for m in _messages(bench)}
        self.rules = list(bench.rules._rules) if bench.rules is not None else []
        self.nodes = {name: dict(vars(node)) for name, node in bench._nodes.items()}
        self.adapter = bench.adapter.keep_begin()
        power = bench.power
        self.power = copy.deepcopy(power.values) if hasattr(power, "values") else None
        self.signals = bench.signals.keep_begin() if hasattr(bench.signals, "keep_begin") else None

    def finish(self) -> dict:
        """The block ended: keeps what it made; returns what end() needs to take it back (a suite)."""
        bench, comm = self.bench, self.bench.comm
        undo: dict = {}
        undo["subs"] = [s for s in comm.bus.subscribers() if s not in self.subs and s not in bench._own]
        for sub in undo["subs"]:
            bench.keep(sub)
        undo["msgs"] = [m for m in _messages(bench) if id(m) not in self.msgs and id(m) not in bench._kept]
        for msg in undo["msgs"]:
            bench.keep_message(msg)
        undo["sends"] = [m for m in comm.tx.running() if id(m) not in self.sends and id(m) not in bench._sending]
        for msg in undo["sends"]:
            bench.keep_message(msg)
            bench._sending[id(msg)] = msg
        undo["rules"] = []
        if bench.rules is not None:
            undo["rules"] = [r for r in bench.rules._rules if all(r is not o for o in self.rules)]
            bench.rules.defaults.extend(undo["rules"])
        undo["nodes"] = {}
        for name, node in bench._nodes.items():
            before, kept = self.nodes.get(name, {}), node.__dict__.setdefault("_asl_kept", {})
            changed = {k: v for k, v in vars(node).items()
                       if _attribute(node, k) and before.get(k, _MISSING) is not v}
            if changed:
                undo["nodes"][name] = {k: kept.get(k, _MISSING) for k in changed}
                kept.update(changed)
        undo["adapter"] = bench.adapter.keep_since(self.adapter)
        undo["power"] = self._keep_power()
        if self.signals is not None:
            undo["signals"] = bench.signals.keep_since(self.signals, run=self.scope == "run")
        return undo

    def _keep_power(self) -> Optional[tuple]:
        power = self.bench.power
        if self.power is None:
            return None
        changed = {out: {k: v for k, v in values.items() if self.power.get(out, {}).get(k, _MISSING) != v}
                   for out, values in power.values.items()}
        changed = {out: values for out, values in changed.items() if values}
        if not changed:
            return None
        defaults = copy.deepcopy(power.defaults)
        for out, values in changed.items():
            power.defaults.setdefault(out, {}).update(values)       # reset() goes back to these now
            if power._start is not None:
                power._start.setdefault(out, {}).update(values)    # end_test() does not take them back
        return defaults, self.power


def end(bench, undo: dict) -> list[str]:
    """Takes back what a suite block kept (the suite ended); returns what could not be taken back."""
    problems: list[str] = []

    def step(what, fn, *args):
        try:
            fn(*args)
        except Exception as error:
            bench.log.exception("end of suite: %s could not be taken back", what)
            problems.append(f"{what}: {error}")

    comm = bench.comm
    for sub in undo["subs"]:
        bench._own.discard(sub)
        step("subscriber", comm.bus.unsubscribe, sub)
    for msg in undo["sends"]:
        bench._sending.pop(id(msg), None)
        step("periodic send", comm.tx.stop, msg)
    for msg in undo["msgs"] + undo["sends"]:
        bench._kept.pop(id(msg), None)                      # reset() drops them now
    if bench.rules is not None:
        bench.rules.defaults[:] = [r for r in bench.rules.defaults if all(r is not u for u in undo["rules"])]
    for name, values in undo["nodes"].items():
        node = bench._nodes.get(name)
        if node is None:
            continue
        kept = node.__dict__.setdefault("_asl_kept", {})
        for key, value in values.items():
            if value is _MISSING:
                kept.pop(key, None)
            else:
                kept[key] = value
        step(f"node {name}", node.reset)
    step("adapter (filters, config)", bench.adapter.undo_kept, undo["adapter"])
    if undo.get("power") is not None:
        defaults, values = undo["power"]

        def back():
            bench.power.defaults = defaults
            bench.power._back_to(values)
        step("power", back)
    if undo.get("signals") is not None:
        step("signals", bench.signals.undo_kept, undo["signals"])
    return problems


def _messages(bench) -> list:
    return [msg for project in bench.projects for reg in project.families() for msg in reg.all]


def _attribute(node, key: str) -> bool:
    """An attribute of the node's class a test may change (scenario ...), not a method or a message."""
    return key != "_asl_kept" and hasattr(type(node), key) and not callable(getattr(type(node), key))
