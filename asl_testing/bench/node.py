"""Node: a simulated unit on the desk (like a CANoe simulation node): it answers and sends by itself.

    class MotorNode(Node):
        scenario = "normal"                         # a test may change it: "no_answer", ...

        def messages(self):                         # made once when the bench opens; kept for the run
            return {"status": comut(DEST, SRC, 0x21, direction=Direction.TX, tx=Timing(0.1)),
                    "answer": comut(DEST, SRC, 0x20, direction=Direction.TX)}

        def on_open(self):
            self.start(self.status)                 # periodic for the whole run

        @on(request)                                # every valid packet like request (an object or a class)
        def answer_request(self, values):
            if self.scenario != "no_answer":
                self.send(self.answer)

    # stations/sim.toml
    [nodes]
    motor = "projects.example_project.nodes:MotorNode"

    bench.node("motor").scenario = "no_answer"      # in a test; the next test starts with "normal" again

The station says which nodes a desk has (a real desk has none: the real units answer). The bench makes them when
it is made and attaches them when it opens, before any suite or test: their messages, subscriptions and periodic
sends stay for the run. What a test (a suite) sets on a node, e.g. node.scenario, goes back at its end, like the
other things of a scope (asl_testing/bench/bench.py). A periodic send that a handler starts inside a test stops at
the test's end.

Handlers:

    @on(msg)                     method(self, values): every valid packet received like msg (values: its own copy)
    @on(msg, MessageSent)        method(self, values): every send of a message like msg (what the test sends); not
                                 a packet with an injected fault that a real unit would refuse (bad checksum ...)
    @on(LinkError)               method(self, event): every event of a type
    @on("status")                method(self, values): the signal of bench.signals, the same on every variant of the
                                 device: once every message of the group has come (values.mode, values.temp ...)
    @on("status.mode")           ... each time mode comes, not waiting for the other messages of the group
    @on("command", MessageSent)  ... what the test sends; a signal this variant does not have: never called

A node sends on the channel of the message (self.send / start / stop, through the bench's Comm). On a simulated
desk a node can play the device: self.play(msg) (or bench.signals.status.play(mode=2)) makes msg arrive as if the device had sent it (adapters with
inject(), e.g. the "sim" via); self.every(period, fn) calls fn periodically until the bench closes. Handlers run in their own subscriber thread (the event bus); a node needs no thread.

An object is matched by class, channel and signature, so a message made at import time works; if no object like it
is registered, the node registers it.
"""

__author__ = "İsmail Baysal"

import logging
import threading
from typing import Callable, Optional

from asl_testing.bench.group import play_message
from asl_testing.events.types import MessageReceived
from asl_testing.testing.rules import ensure_received, same_message

ON_ATTR = "__asl_on__"


def on(what, event: type = MessageReceived):
    """Marks a method of a node as a handler: of a message (object, class or the name of a signal) with an event type, or of an event
    type (@on(LinkError))."""
    def mark(fn: Callable) -> Callable:
        if isinstance(what, type) and not hasattr(what, "_fields_"):
            setattr(fn, ON_ATTR, (None, what))      # an event type
        else:
            setattr(fn, ON_ATTR, (what, event))     # a message, with the event type
        return fn
    return mark


class Node:
    def __init__(self, bench, name: str):
        self.bench = bench
        self.name = name
        self._subscriptions: list = []
        self._timers: list[threading.Event] = []

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name}>"

    # ---------------------------------------------------------------- written by a node

    def messages(self) -> dict:
        """Messages of the node by name: made when the bench opens, set as attributes (self.status)."""
        return {}

    def on_open(self) -> None:
        """After the messages are made and the handlers subscribed: e.g. start the periodic sends."""

    def on_reset(self) -> None:
        """After every test and suite, after its attributes went back: inner state that is not an attribute
        (e.g. self._faulted = False, a queue emptied)."""

    # ---------------------------------------------------------------- for the node

    @property
    def comm(self):
        return self.bench.comm

    def send(self, msg) -> bool:
        return self.comm.send(msg)

    def start(self, msg) -> None:
        self.comm.start(msg)

    def stop(self, msg) -> None:
        self.comm.stop(msg)

    def play(self, msg) -> None:
        """Simulation: msg arrives as if the device had sent it (the adapter of its channel needs inject())."""
        play_message(self.bench, msg)

    def every(self, period: float, fn: Callable[[], None]) -> None:
        """Calls fn() every period seconds in a thread of its own, until the bench closes (e.g. to play a status)."""
        stop = threading.Event()

        def loop():
            while not stop.wait(period):
                try:
                    fn()
                except Exception:
                    logging.getLogger(__name__).exception("%s: %s failed", self, getattr(fn, "__name__", fn))
        threading.Thread(target=loop, name=f"{self.name}.every", daemon=True).start()
        self._timers.append(stop)

    # ---------------------------------------------------------------- called by the bench

    def attach(self) -> None:
        handlers = [(fn, getattr(fn, ON_ATTR)) for fn in (getattr(type(self), a, None) for a in dir(type(self)))
                    if hasattr(fn, ON_ATTR)]
        for key, msg in self.messages().items():
            if any(fn.__name__ == key for fn, _ in handlers):
                raise ValueError(f"{self}: message {key!r} has the name of a handler")
            setattr(self, key, msg)
        for fn, target in handlers:
            sub = self._subscribe(fn.__get__(self), *target)
            if sub is not None:
                self._subscriptions.append(sub)
        self.on_open()

    def close(self) -> None:
        for stop in self._timers:
            stop.set()
        self._timers.clear()
        for sub in self._subscriptions:
            self.comm.bus.unsubscribe(sub)
        self._subscriptions.clear()

    def values(self) -> dict:
        """The attributes a test may set (scopes keep and put them back)."""
        return {k: v for k, v in vars(self).items() if not k.startswith("_")}

    def put_back(self, saved: dict) -> None:
        """The attributes as in saved: the ones set since are removed or written back."""
        for key in list(self.values()):
            if key not in saved:
                delattr(self, key)
        for key, value in saved.items():
            if getattr(self, key, None) is not value:
                setattr(self, key, value)

    def _subscribe(self, handler: Callable, msg: Optional[object], event: type):
        name = f"{self.name}.{handler.__name__}"
        if msg is None:
            return self.comm.bus.subscribe(event, handler, name=name)
        seen = self._seen(msg, event)
        if seen is None:
            logging.getLogger(__name__).info("%s: this variant has no %s, the handler is not used", name, msg)
            return None

        def deliver(ev):
            if getattr(ev, "rejected", False):          # an injected fault: the unit refuses the packet
                return
            values = seen(ev)
            if values is not None:
                handler(values)
        return self.comm.bus.subscribe(event, deliver, name=name)

    def _seen(self, what, event: type = MessageReceived) -> Optional[Callable]:
        """A function event -> the values of what (a message, its class or the name of a signal), None if the event is
        not about it. None instead of a function: this variant does not have the signal."""
        if isinstance(what, str):
            if self.bench.signals is None:
                raise ValueError(f"{self}: {what!r} is a signal, the bench has no signals (Variant(signals=...))")
            arrivals = self.bench.signals.arrivals(what)
            return arrivals.see if arrivals is not None else None
        if event is MessageReceived:
            ensure_received(what)
        return lambda ev: ev.snapshot() if same_message(getattr(ev, "message", None), what) else None
