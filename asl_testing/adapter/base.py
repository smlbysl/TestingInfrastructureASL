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

Config and filters are optional; an adapter without them raises AdapterError("... not supported").
The target of those calls is a channel or a message (its channel).
HttpComAdapter (adapter/httpcom) is the adapter of HttpCom; another system gets its own adapter.
"""

__author__ = "İsmail Baysal"

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional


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

    def open(self, sink) -> None:
        """Starts reading; sink gets what was read. Default: nothing."""

    def close(self) -> None:
        """Stops reading. Default: nothing."""

    # ---------------------------------------------------------------- config and filters (optional)

    def get_config(self, target) -> dict[str, Any]:
        raise AdapterError(f"{type(self).__name__}: config not supported")

    def set_config(self, target, config=None, **settings) -> None:
        raise AdapterError(f"{type(self).__name__}: config not supported")

    def get_filter(self, target) -> tuple[str, FilterGroups]:
        raise AdapterError(f"{type(self).__name__}: filters not supported")

    def set_filter(self, target, groups: FilterGroups, kind: str = "INCLUSIVE") -> None:
        raise AdapterError(f"{type(self).__name__}: filters not supported")

    def clear_filter(self, target) -> None:
        raise AdapterError(f"{type(self).__name__}: filters not supported")

    def add_filter(self, msg) -> None:
        raise AdapterError(f"{type(self).__name__}: filters not supported")

    def remove_filter(self, msg) -> None:
        raise AdapterError(f"{type(self).__name__}: filters not supported")
