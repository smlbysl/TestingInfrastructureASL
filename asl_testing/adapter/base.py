"""Adapter: what the core needs from the system between the test PC and the device.

    send(channel, wire)     sends the bytes on the line of a channel; returns the adapter's time of the send
                            in seconds, or None if it does not report one
    receive(channel)        what the channel's interface received since the last call: Polled
                            (list of Received, and whether the adapter's receive buffer lost packets)
    reads(channel)          True if the adapter reads the channel
    open(sink), close()     comm.open() / comm.close(): the adapter starts / stops reading its channels and
                            gives what it read to sink.deliver(channel, polled) (sink.fail(channel, error)
                            for a failed read), in its own thread

The frame does not read: every received packet comes from the adapter. manual=True: the adapter does not
read by itself; the test reads with comm.receive(channel), which calls receive() once.
An adapter that only sends keeps the defaults: reads nothing, open / close do nothing. A device without a message
flow (power supply, relay) is not an adapter but an instrument (DESIGN.md, design 8).

Config is optional; an adapter without it raises AdapterError("... not supported").
Filters are the same for every adapter: the base writes the whole API (add_filter(msg), remove_filter,
set_filter, clear_filter, get_filter) and keeps the filter of every channel; an adapter only says how a filter
is applied, in apply_filter(channel, kind, groups): HttpCom writes it to its hardware, a link adapter (serial,
UDP) keeps it and drops what does not pass in software. The default apply_filter raises "not supported".
The target of those calls is a channel or a message (its channel).

host_clock: True if the adapter's times are host times (time.time()); False if the adapter has its own clock
(HttpCom). A set of adapters turns the times of the others into host times.

HttpComAdapter (adapter/httpcom) is the adapter of HttpCom; SerialAdapter / UdpAdapter (adapter/link) reach the
device directly; AdapterSet (adapter/set.py) puts several adapters behind one.
"""

__author__ = "İsmail Baysal"

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional

from asl_testing.channel.channel import Channel
from asl_testing.adapter.filters import KINDS, passes, signature_filter


@dataclass(frozen=True)
class Received:
    data: bytes                         # bytes on the line
    timestamp: Optional[float]          # time of the adapter (HttpCom) in seconds


@dataclass(frozen=True)
class Polled:
    received: list[Received]            # in the order the adapter returned them
    overflow: bool = False              # the adapter's receive buffer overflowed: packets before these were lost


class AdapterError(Exception):
    """A request of the adapter failed (error answer, not reachable, no answer within the timeout).

    status: answer status (HTTP code) if there was an answer; code / text: what the answer said.
    """

    def __init__(self, message: str, status: Optional[int] = None, code: Optional[str] = None):
        super().__init__(message)
        self.status = status
        self.code = code


FilterGroups = list[list[tuple[int, int]]]   # OR of groups; a group is an AND of (byte position, value)


class Adapter(ABC):
    manual = False      # True: the channels the adapter reads are read only when the test asks (comm.receive)
    host_clock = False  # True: send() and Received.timestamp give host time (time.time())

    def __init__(self):
        """State of the base: the filters kept per channel and their lock. A subclass calls super().__init__();
        one written without it still works (the state is then made at its first use)."""
        self._filters: dict = {}
        self._filter_lock = threading.RLock()

    @abstractmethod
    def send(self, channel, wire: bytes) -> Optional[float]:
        """Sends the bytes on the line of a channel; time of the send (seconds) or None; AdapterError if it fails."""

    @abstractmethod
    def receive(self, channel) -> Polled:
        """What the channel's interface received since the last call; AdapterError if it fails."""

    # ---------------------------------------------------------------- reading

    def reads(self, channel) -> bool:
        """True if the adapter reads the channel. Default: False."""
        return False

    def manual_for(self, channel) -> bool:
        """True if the channel is read only when the test asks (a set of adapters answers per channel)."""
        return self.manual

    def open(self, sink) -> None:
        """Starts reading; sink gets what was read. Default: nothing."""

    def close(self) -> None:
        """Stops reading. Default: nothing."""

    # ---------------------------------------------------------------- between tests (the bench calls them)

    def begin_test(self) -> None:
        """A test starts: what it changes from now on (filters; HttpCom: config) is taken back by end_test().
        The filter of a channel is noted (get_filter: HttpCom reads it from its hardware, so a filter the station
        set up before the run is kept) just before the test first changes it."""
        self.__dict__["_filters_before"] = {}

    def end_test(self) -> None:
        """The filters the test changed go back to how they were before its first change."""
        before = self.__dict__.pop("_filters_before", None)
        if not before:
            return
        failed = []
        with self._filter_guard():
            for channel, (kind, groups) in before.items():
                try:
                    if self.get_filter(channel) != (kind, groups):
                        self.set_filter(channel, groups, kind)
                except Exception as error:
                    _log(self).error("%s: filter of the test could not be taken back: %s", channel, error)
                    failed.append(f"{channel}: {error}")
        if failed:
            raise AdapterError("filter of the test not taken back: " + "; ".join(failed))

    def _note_filter(self, channel) -> None:
        """During a test: the filter of the channel before its first change (read once)."""
        before = self.__dict__.get("_filters_before")
        if before is None or channel in before:
            return
        try:
            before[channel] = self.get_filter(channel)
        except Exception as error:
            _log(self).warning("%s: filter cannot be read (%s); it will not be taken back after the test",
                               channel, error)

    # ---------------------------------------------------------------- suite / run scope (bench.for_suite / for_run)

    def keep_begin(self):
        """A bench.for_suite() / for_run() block starts: the filters (HttpCom: config) changed in it are noted."""
        token = (self.__dict__.get("_keep_log"), {})
        self.__dict__["_keep_log"] = token[1]
        return token

    def keep_since(self, token) -> dict:
        """The block ended: what it changed is no longer taken back at the end of the test. Returns what undo_kept()
        needs to put it back (the end of a suite): {(kind, channel[, key]): value before the test or the block}."""
        outer, log = token
        self.__dict__["_keep_log"] = outer
        saved = {}
        before = self.__dict__.get("_filters_before")
        for key, value in log.items():
            if key[0] == "filter":
                saved[key] = before.pop(key[1]) if before and key[1] in before else value
        if outer is not None:
            for key, value in saved.items():
                outer.setdefault(key, value)
        return saved

    def undo_kept(self, saved: dict) -> None:
        """Puts back what a suite block changed (the suite ended)."""
        for key, value in saved.items():
            if key[0] == "filter":
                kind, groups = value
                try:
                    self.set_filter(key[1], groups, kind)
                except Exception as error:
                    _log(self).error("%s: filter of the suite could not be taken back: %s", key[1], error)

    # ---------------------------------------------------------------- config (optional)

    def get_config(self, target) -> dict[str, Any]:
        raise AdapterError(f"{type(self).__name__}: config not supported")

    def set_config(self, target, config=None, **settings) -> None:
        raise AdapterError(f"{type(self).__name__}: config not supported")

    # ---------------------------------------------------------------- filters (the same for every adapter)

    def apply_filter(self, channel, kind: str, groups: FilterGroups) -> None:
        """Applies the filter of a channel (kind "NONE": no filter). An adapter that filters writes it.

        Default: AdapterError("filters not supported").
        """
        raise AdapterError(f"{type(self).__name__}: filters not supported")

    def get_filter(self, target) -> tuple[str, FilterGroups]:
        """(kind, groups) of the target's channel; ("NONE", []) without a filter."""
        kind, groups = self._filter_table().get(_channel_of(target), ("NONE", []))
        return kind, [list(g) for g in groups]

    def set_filter(self, target, groups: FilterGroups, kind: str = "INCLUSIVE") -> None:
        """Sets the whole filter of the target's channel."""
        if kind not in KINDS:
            raise ValueError(f"filter kind must be one of {KINDS}, not {kind!r}")
        channel = _channel_of(target)
        groups = [list(g) for g in groups]
        with self._filter_guard():
            self._note_filter(channel)
            log = self.__dict__.get("_keep_log")
            if log is not None and ("filter", channel) not in log:
                log[("filter", channel)] = self.get_filter(channel)     # before a suite / run block changed it
            self.apply_filter(channel, kind, groups)
            if kind == "NONE":
                self._filter_table().pop(channel, None)
            else:
                self._filter_table()[channel] = (kind, groups)
        _log(self).info("%s: filter %s %s", channel, kind, groups)

    def clear_filter(self, target) -> None:
        """Removes the filter; every packet passes."""
        self.set_filter(target, [], "NONE")

    def add_filter(self, msg) -> None:
        """Adds the message's signature bytes to the filter of its channel. Adding twice changes nothing."""
        group = signature_filter(msg, msg.channel.framing.envelope.offset)
        with self._filter_guard():                          # read, change, write: one at a time
            kind, groups = self.get_filter(msg)
            if group in groups:
                return
            self.set_filter(msg, groups + [group], "INCLUSIVE")

    def remove_filter(self, msg) -> None:
        """Removes the message's group; with no group left the filter is removed."""
        group = signature_filter(msg, msg.channel.framing.envelope.offset)
        with self._filter_guard():
            kind, groups = self.get_filter(msg)
            if group not in groups:
                return
            groups = [g for g in groups if g != group]
            self.set_filter(msg, groups, "INCLUSIVE" if groups else "NONE")

    def passes(self, channel, wire: bytes) -> bool:
        """True if a packet passes the filter kept for the channel (software filter of an adapter)."""
        kind, groups = self._filter_table().get(channel, ("NONE", []))
        return passes(kind, groups, wire)

    def _filter_guard(self) -> threading.RLock:
        """Lock of the filter changes (add_filter from two threads must not lose one)."""
        lock = self.__dict__.get("_filter_lock")
        if lock is None:
            lock = self.__dict__.setdefault("_filter_lock", threading.RLock())
        return lock

    def _filter_table(self) -> dict:
        table = self.__dict__.get("_filters")
        if table is None:
            table = self.__dict__.setdefault("_filters", {})
        return table


def _channel_of(target) -> Channel:
    """A channel, or the channel of a message."""
    return target if isinstance(target, Channel) else target.channel


def _log(adapter):
    return getattr(adapter, "log", None) or logging.getLogger(__name__)
