"""Adapter: what the core needs from the system between the test PC and the device.

    send(channel, wire)     sends the bytes on the line of a channel; returns the adapter's time of the send
                            in seconds, or None if it does not report one
    receive(channel)        what the channel's interface received since the last call: Polled
                            (list of Received, and whether the adapter's receive buffer lost packets)
    reads(channel)          True if the adapter reads the channel
    open(sink), close()     comm.open() / comm.close(): the adapter starts / stops reading its channels and
                            gives what it read to sink.deliver(channel, polled) (sink.fail(channel, error)
                            for a failed read), in its own threads

An adapter is built with its lines: the channels it carries, each with the settings of its line
(what the station file will give later, one line per channel):

    uts = MyUts({MyChannels.CONTROL: {"protocol": "rs422", "interface": 0},
                 MyChannels.DIAG:    {"protocol": "ethernet", "interface": 1, "config": {"bufferSize": 2000}}})

The base does the reading for every adapter; a subclass writes only send() and receive():

    class MyAdapter(Adapter):
        def send(self, channel, wire): ...              # write the bytes, return the time of the send or None
        def receive(self, channel): ...                 # what arrived since the last call, without waiting

    open(sink)      connect() (subclass hook: open ports, write settings), flush() (drop what was waiting),
                    then, unless manual, one thread per channel (Read-<channel>) that calls receive() every
                    poll_interval seconds and gives the packets to the sink
    close()         stops the threads (a running receive() ends first), then disconnect() (subclass hook)
    manual=True     no thread: the test reads with comm.receive(channel), which calls receive() once

The frame does not read: every received packet comes from the adapter. A device without a message
flow (power supply, relay) is not an adapter but an instrument (DESIGN.md, design 8).

host_clock: True if the times the adapter gives are host times (time.time()); False if it has its own clock (UTS).

Config and filters are optional; an adapter without them raises AdapterError("... not supported").
The target of those calls is a channel or a message (its channel).
UtsAdapter (adapter/uts) is the adapter of UTS; another system gets its own adapter.
"""

__author__ = "İsmail Baysal"

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional

from asl_testing.channel.channel import Channel, check_channels


@dataclass(frozen=True)
class Received:
    data: bytes                         # bytes on the line
    timestamp: Optional[float]          # time of the adapter (UTS) in seconds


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
    host_clock = True       # the times of send() and receive() are host times (time.time())

    def __init__(self, lines: dict[Channel, dict], *, manual: bool = False, poll_interval: float = 0.005,
                 log=None):
        self.lines: dict[Channel, dict] = {channel: dict(line) for channel, line in lines.items()}
        check_channels(self.lines)
        self.manual = manual                    # True: no reading thread, receive() only when the test asks
        self.poll_interval = poll_interval      # seconds between two receive() calls of a reading thread
        self.log = log or logging.getLogger(type(self).__module__)
        self._readers: list[threading.Thread] = []
        self._stop = threading.Event()
        self._open = False

    @abstractmethod
    def send(self, channel, wire: bytes) -> Optional[float]:
        """Sends the bytes on the line of a channel; time of the send (seconds) or None; AdapterError if it fails."""

    @abstractmethod
    def receive(self, channel) -> Polled:
        """What the channel received since the last call, without waiting; AdapterError if it fails."""

    @property
    def channels(self) -> list[Channel]:
        """The channels the adapter carries and reads (the keys of its lines)."""
        return list(self.lines)

    def line(self, channel) -> dict:
        """Settings of the channel's line; AdapterError if the adapter does not carry the channel."""
        try:
            return self.lines[channel]
        except KeyError:
            raise AdapterError(f"{channel} is not a channel of {type(self).__name__} (not in its lines)") from None

    # ---------------------------------------------------------------- reading

    def reads(self, channel) -> bool:
        """True if the adapter reads the channel (it is one of its channels)."""
        return channel in self.lines

    def manual_for(self, channel) -> bool:
        """True if the channel is read only when the test asks."""
        return self.manual

    def begin_test(self, name: str) -> None:
        """Bench tells that a test starts (its name). Default: nothing (ReplayAdapter plays the test's recording)."""

    def end_test(self, name: str) -> None:
        """Bench tells that a test ended. Default: nothing."""

    def connect(self) -> None:
        """Called by open() before reading starts (open ports, write settings). Default: nothing."""

    def disconnect(self) -> None:
        """Called by close() after reading stopped, and by a failed open(). Default: nothing."""

    def open(self, sink) -> None:
        """connect(), flush(), then the reading threads (not if manual). Opened already: nothing.

        sink gets what was read (sink.deliver / sink.fail). An error of connect() or flush() is raised
        (disconnect() is called first): the test does not start.
        """
        if self._open:
            return
        try:
            self.connect()
            self.flush()
            for channel in self.channels:
                channel.framing.splitter.reset()
        except Exception:
            self.disconnect()
            raise
        self._stop.clear()
        self._open = True
        if not self.manual:
            for channel in self.channels:
                reader = threading.Thread(target=self._poll, args=(channel, sink), name=f"Read-{channel}",
                                          daemon=True)
                self._readers.append(reader)
                reader.start()
        self.log.info("%s opened: %s; %s", type(self).__name__, ", ".join(map(str, self.channels)) or "no channels",
                      "manual read" if self.manual else f"read every {self.poll_interval} s")

    def close(self) -> None:
        """Stops the reading threads (a running receive() ends first), then disconnect()."""
        if not self._open:
            return
        self._stop.set()
        for reader in self._readers:
            reader.join()
        self._readers.clear()
        self.disconnect()
        self._open = False
        self.log.info("%s closed", type(self).__name__)

    def flush(self) -> None:
        """Drops what the channels received before open (packets left from an earlier run)."""
        for channel in self.channels:
            dropped = len(self.receive(channel).received)
            if dropped:
                self.log.info("%s: %d old packets dropped", channel, dropped)

    def _poll(self, channel, sink) -> None:
        """Reading thread of a channel: receive(), give the packets to the sink, wait poll_interval."""
        while not self._stop.is_set():
            try:
                polled = self.receive(channel)
            except Exception as error:
                sink.fail(channel, error)
            else:
                if polled.received or polled.overflow or channel.framing.splitter.waiting:
                    try:
                        sink.deliver(channel, polled)
                    except Exception:                   # e.g. a splitter error: the reading goes on
                        self.log.exception("handling what was read on %s failed", channel)
            self._stop.wait(self.poll_interval)

    # ---------------------------------------------------------------- config and filters (optional)

    def get_config(self, target) -> dict[str, Any]:
        raise AdapterError(f"{type(self).__name__}: config not supported")

    def set_config(self, target, **settings) -> None:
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

