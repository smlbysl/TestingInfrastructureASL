"""Registry: the message objects of one family.

A family class opens its registry when it is defined; every object adds itself with registry.add(self).
RX objects are stored under (channel, signature id); decode writes incoming packets directly into them.
A family that sets `_signature = None` (by_channel) is found by channel only: one RX message per channel.

History of the run: the received history of a message is kept for the whole run. When an object of the same
class, channel, signature and direction is made again (a new test makes its messages again after bench.reset()),
it takes over the history of the one before, so records of earlier tests stay readable (rx_history.mark()
still separates them). clear() (a new Comm of its own) and clear_history() start empty.

Thread safety: objects are added / removed by the test thread while the reading threads and the watchdog look
them up. Changes are made under a lock; `channels` is an immutable set rebuilt on every change, so a reader
never iterates a dict that changes under it.
"""
from __future__ import annotations

__author__ = "İsmail Baysal"

import threading
from typing import TYPE_CHECKING, Optional

from asl_testing.channel.channel import Channel
from asl_testing.message.signature import Signature

if TYPE_CHECKING:
    from asl_testing.message.base import BaseMessageStructure


# A message made again takes over the history of the one before: set by Bench.open() (Bench.keep_history, default
# True). Without a bench (Comm alone, older tests) it stays False: a new object starts with an empty history.
KEEP_HISTORY = False


class Registry:
    def __init__(self, signature: Optional[Signature], by_channel: bool = False):
        self.signature = signature
        self.by_channel = by_channel
        self.all: list[BaseMessageStructure] = []
        self.dispatch: dict[tuple[Channel, int], BaseMessageStructure] = {}     # RX objects only
        self.periodic_rx: list[BaseMessageStructure] = []                       # checked for RX timeout
        self._lock = threading.RLock()
        self._channels: frozenset = frozenset()
        self._histories: dict[tuple, object] = {}       # (class, channel, signature, direction) -> MessageHistory

    @property
    def channels(self) -> frozenset:
        """Channels this family receives on (a snapshot: safe to iterate in any thread)."""
        return self._channels

    def add(self, msg: BaseMessageStructure) -> None:
        """Adds an object; an object of the same class, channel, signature and direction is replaced."""
        with self._lock:
            self._add(msg)
            self._channels = frozenset(channel for channel, _ in self.dispatch)

    def _add(self, msg: BaseMessageStructure) -> None:
        if msg._rx is not None and msg._rx.history is not None:
            self._take_history(msg)
        old = self._find_same(msg)
        if old is not None:
            self.remove(old)

        self.all.append(msg)
        if msg._rx is not None:
            if self.by_channel or msg._signature_id is not None:
                key = (msg._channel, msg._signature_id)
                owner = self.dispatch.get(key)
                if owner is not None:
                    what = "no signature" if key[1] is None else f"signature 0x{key[1]:X}"
                    raise ValueError(
                        f"Conflict: {type(msg).__name__} and {type(owner).__name__} have the same "
                        f"channel ({msg._channel}) and {what}")
                self.dispatch[key] = msg
            if msg._rx.timing.is_periodic:
                self.periodic_rx = self.periodic_rx + [msg]     # a new list: readers keep a consistent one
        # TX-only objects stay out of dispatch, so a received packet never overwrites them.
        msg._registered = True

    def remove(self, msg: BaseMessageStructure) -> None:
        with self._lock:
            self._remove(msg)
            self._channels = frozenset(channel for channel, _ in self.dispatch)

    def _remove(self, msg: BaseMessageStructure) -> None:
        self.all.remove(msg)
        for key in [k for k, m in self.dispatch.items() if m is msg]:
            del self.dispatch[key]
        if any(m is msg for m in self.periodic_rx):
            self.periodic_rx = [m for m in self.periodic_rx if m is not msg]
        msg._registered = False                         # the TX scheduler drops unregistered objects

    def lookup(self, channel: Channel, raw: bytes) -> Optional[BaseMessageStructure]:
        """Object of this family for a raw packet, or None."""
        if self.by_channel:
            return self.dispatch.get((channel, None))
        if self.signature is None:
            return None
        return self.dispatch.get((channel, self.signature.compute(raw)))

    def clear(self) -> None:
        """Drops every object (between tests)."""
        with self._lock:
            for msg in self.all:
                msg._registered = False
            self.all.clear()
            self.dispatch.clear()
            self.periodic_rx = []
            self._channels = frozenset()
            self._histories.clear()

    def clear_history(self) -> None:
        """Empties the received history of every message (and the history kept for messages made again)."""
        with self._lock:
            self._histories.clear()
            for msg in self.all:
                if msg._rx is not None and msg._rx.history is not None:
                    msg._rx.history.clear()

    def _take_history(self, msg: BaseMessageStructure) -> None:
        """The history of the run for this message: the one kept before, or this object's from now on."""
        key = (type(msg), msg._channel, msg._signature_id, msg._direction)
        kept = self._histories.get(key) if KEEP_HISTORY else None
        new = msg._rx.history
        if kept is None or kept is new:
            self._histories[key] = new
            return
        if kept.capacity != new.capacity:                   # another history= size: its records move over
            for record in kept.since(0)[-new.capacity:]:
                new.push(record)
            self._histories[key] = new
            return
        msg._rx.history = kept

    def _find_same(self, msg: BaseMessageStructure) -> Optional[BaseMessageStructure]:
        for m in self.all:
            if (type(m) is type(msg) and m._channel == msg._channel
                    and m._signature_id == msg._signature_id and m._direction == msg._direction):
                return m
        return None
