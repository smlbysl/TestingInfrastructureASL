"""Node: a simulated unit on the bench (like a CANoe simulation node): it answers and sends by itself.

    class MotorNode(Node):
        name = "motor"
        scenario = "normal"                         # the test may change it: "no_answer", "bad_value" ...

        def messages(self):                         # made once at open; kept between tests
            return {"status": comut(DEST, SRC, 0x21, direction=Direction.TX, tx=Timing(0.1)),
                    "answer": comut(DEST, SRC, 0x20, direction=Direction.TX)}

        def on_open(self):
            self.start(self.status)                 # periodic for the whole run (also between tests)

        @on(request)                                # every valid packet of request (its class)
        def answer_request(self, values):
            if self.scenario != "no_answer":
                self.send(self.answer)

    class SimBench(Bench):
        def nodes(self):
            return [MotorNode(self)]

    bench.node("motor").scenario = "no_answer"     # in a test; the next test starts with "normal" again

A node lives as long as the bench: its messages stay registered and its periodic sends go on between tests
(bench.reset removes only what the test made). After every test node.reset() runs: the attributes the test
changed (an attribute of the class set on the object) go back to the class value, then on_reset().
Handlers run in their own subscriber thread (the event bus); a node does not need a thread of its own.
"""

__author__ = "İsmail Baysal"

from typing import Callable, Optional

from asl_testing.events.types import MessageReceived


def on(what, event: type = MessageReceived):
    """Handler of a node: method(self, values) for every packet of a message class (or object), or
    method(self, event) for every event of a type: @on(LinkError) / @on(comut) / @on(dut_cmd, MessageSent)."""
    def mark(fn: Callable) -> Callable:
        if isinstance(what, type) and not hasattr(what, "_fields_"):
            fn.__asl_on__ = (None, what)            # an event type
        else:
            fn.__asl_on__ = (what, event)           # a message class or object, with the event type
        return fn
    return mark


class Node:
    name: str = ""

    def __init__(self, bench):
        self.bench = bench
        self.subscriptions: list = []

    # ---------------------------------------------------------------- written by a node

    def messages(self) -> dict:
        """Messages of the node by name (made at open, set as attributes, kept between tests)."""
        return {}

    def on_open(self) -> None:
        """After the messages are made: e.g. start the periodic sends of the node."""

    def on_reset(self) -> None:
        """After a test, after the changed attributes went back (default: nothing)."""

    # ---------------------------------------------------------------- for the node

    @property
    def comm(self):
        return self.bench.comm

    def send(self, msg) -> bool:
        return self.comm.send(msg)

    def start(self, msg) -> None:
        """Periodic send of the node: runs until the bench closes (also between tests)."""
        self.bench.keep_sending(msg)

    def stop(self, msg) -> None:
        """Stops a periodic send of the node (until start again)."""
        self.bench.stop_sending(msg)

    # ---------------------------------------------------------------- called by the bench

    def attach(self) -> None:
        for key, msg in self.messages().items():
            setattr(self, key, msg)
            self.bench.keep_message(msg)
        for attr in dir(type(self)):
            fn = getattr(type(self), attr)
            target = getattr(fn, "__asl_on__", None)
            if target is not None:
                self.subscriptions.append(self._subscribe(getattr(self, attr), *target))
        for sub in self.subscriptions:
            self.bench.keep(sub)
        self.on_open()

    def reset(self) -> None:
        """Back to the default behaviour: attributes of the class that the test set on the object are removed
        (the ones set in a bench.for_suite() / for_run() block come back to the block's value)."""
        for key in list(vars(self)):
            if hasattr(type(self), key) and not callable(getattr(type(self), key)):
                delattr(self, key)
        for key, value in self.__dict__.get("_asl_kept", {}).items():     # set in bench.for_suite() / for_run()
            setattr(self, key, value)
        self.on_reset()

    def close(self) -> None:
        for sub in self.subscriptions:
            self.comm.bus.unsubscribe(sub)
        self.subscriptions.clear()

    def _subscribe(self, handler: Callable, msg: Optional[object], event: type):
        name = f"{self.name or type(self).__name__}.{handler.__name__}"
        if msg is None:
            return self.comm.bus.subscribe(event, handler, name=name)

        def deliver(ev):
            m = ev.message
            if m is msg or (isinstance(msg, type) and isinstance(m, msg)):
                handler(ev.snapshot())
        return self.comm.bus.subscribe(event, deliver, name=name)
