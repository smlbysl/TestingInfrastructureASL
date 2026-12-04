"""UtsAdapter: the adapter of UTS (UTS is an HTTP service); everything of UTS in one class.

    message flow    send(channel, wire), receive(channel)                     used by the transport
    config, filter  get_config, set_config, get_filter, set_filter,           used by the test:
                    clear_filter, add_filter(msg), remove_filter(msg)         comm.adapter.add_filter(status)
    UTS requests    post, get, read_config, write_config, read_filter,        to be written for the real UTS
                    write_filter

The adapter holds the protocol definitions (protocols.py). A channel names its protocol; the adapter
finds the definition and uses it:

    send(channel, wire)     protocol.encode -> post(path, interface, body, timeout) -> time of the send
    receive(channel)        get(path, interface, timeout) -> protocol.decode of every item, overflow flag

post and get return the JSON body of the answer of UTS. For an answer that is not 200, the adapter for
the real UTS raises answer(status, body), which reads statusInfo into an AdapterError:

    def post(self, path, interface, body, timeout):
        status, answer = self.wrapper.....              # the existing module
        return self.answer(status, answer)

POST sends on an interface; GET returns what was received there and empties the buffer. An adapter for
the real UTS subclasses UtsAdapter, calls super().__init__() and writes post and get (the config and
filter requests when they are needed; until then they raise NotImplementedError). A request that is not
answered within timeout seconds is given up and raises AdapterError; it is not repeated. The timeout comes
from the protocol definition (Ethernet and 1553: 2 s, RS422: 3 s), or from UtsAdapter(timeout=...).

send() makes one POST at a time per interface: UTS may overwrite a message whose POST has not been
answered yet. Different interfaces do not wait for each other. GET takes no lock (one thread reads a
channel: the periodic read, or the RX thread of Comm). Config and filter calls are synchronous, independent of the RX / TX threads, logged as INFO.

Reading: the adapter knows the channels defined in UTS (channels=, a ChannelSet or a list). With channels
the adapter reads them itself (reads(channel) is True) and the frame does not poll them. comm.open() calls
open(sink): it checks the channels, empties their receive buffers in UTS and, unless manual=True, starts one
thread per channel that makes a GET every poll_interval seconds and gives the packets to the sink (the
frame handles them in that thread). comm.close() calls close().

    uts = MyUts(channels=MyChannels)                    # manual=False: periodic read
    comm = Comm(uts, [ProjectBase])
    comm.open()                                         # opens the adapter too

    manual=False    periodic read; the frame handles the packets in the reading thread
    manual=True     no read by itself; the test reads with comm.receive(channel) (one GET)
    no channels     the frame polls every channel with receive(), one GET each (as before)

A channel that is not in channels is not read; an error is logged once. open() without a sink (adapter used
without Comm) keeps the packets until receive() takes them, at most queue_limit per channel (above it the
oldest are dropped and the next receive() reports an overflow; an error of the periodic read is raised by
the next receive() that has no packets to return). Not opened: receive() makes a GET.

Open until the UTS API is available: body of config and filter calls
(master: {"type": kind, "filter": [[{"filterBytePos", "filterValue"}]]}).
"""

__author__ = "İsmail Baysal"

import logging
import threading
from abc import abstractmethod
from collections import deque
from typing import Any, Iterable, Optional, Union

from asl_testing.adapter.base import Adapter, AdapterError, FilterGroups, Polled, Received
from asl_testing.adapter.uts.filters import signature_filter
from asl_testing.adapter.uts.protocols import EthernetProtocol, Mil1553Protocol, Protocol, Rs422Protocol
from asl_testing.channel.channel import Channel, check_channels
from asl_testing.message.base import BaseMessageStructure

Target = Union[Channel, BaseMessageStructure]


class UtsAdapter(Adapter):
    def __init__(self, time_unit: float = 1e-6, timeout: Optional[float] = None, log=None, *,
                 channels: Iterable[Channel] = (), manual: bool = False, poll_interval: float = 0.005,
                 queue_limit: int = 10000):
        # protocol name (Channel.protocol) -> definition; time_unit: seconds per UTS time unit
        self.protocols: dict[str, Protocol] = {
            "ethernet": EthernetProtocol(time_unit),
            "rs422": Rs422Protocol(time_unit),
            "mil1553": Mil1553Protocol(time_unit),
        }
        self.timeout = timeout          # seconds for every request; None: the timeout of each protocol
        self.log = log or logging.getLogger(__name__)
        self._post_locks: dict[tuple[str, int], threading.Lock] = {}     # one per (path, interface)
        self._guard = threading.Lock()                                   # creating a lock in _post_locks
        # reading: see open()
        self.channels: list[Channel] = _channel_list(channels)          # channels defined in UTS
        self.manual = manual                    # True: no periodic read, receive() makes a GET
        self.poll_interval = poll_interval      # seconds between two GETs of the periodic read
        self.queue_limit = queue_limit          # packets kept per channel until receive() takes them
        self._queues: dict[Channel, _RxQueue] = {}
        self._readers: list[threading.Thread] = []
        self._stop = threading.Event()
        self._sink = None                       # gets what the periodic read read; None: _queues keep it
        self._open = False
        self._warned = False
        self._undefined: set[Channel] = set()   # channels not in channels that were asked for (logged once)

    def protocol(self, channel) -> Protocol:
        """Definition of the channel's protocol."""
        try:
            return self.protocols[channel.protocol]
        except KeyError:
            raise ValueError(f"UTS adapter has no protocol {channel.protocol!r} (channel {channel})") from None

    def timeout_of(self, protocol: Protocol) -> float:
        """Seconds a request of the protocol waits for an answer."""
        return protocol.timeout if self.timeout is None else self.timeout

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        """Sends the bytes on the line of a channel; returns the UTS time of the send in seconds (or None)."""
        protocol = self.protocol(channel)
        body = protocol.encode(channel, wire)
        with self._post_lock(protocol.path, channel.interface):
            answer = self.post(protocol.path, channel.interface, body, self.timeout_of(protocol))
        return protocol.sent_time(answer)

    def _post_lock(self, path: str, interface: int) -> threading.Lock:
        with self._guard:
            return self._post_locks.setdefault((path, interface), threading.Lock())

    def receive(self, channel) -> Polled:
        """What the channel's interface received since the last call (see the reading notes above)."""
        if not self._open:
            if self.channels and not self._warned:
                self._warned = True
                self.log.warning("UTS adapter is not opened: every receive() makes a GET")
            return self._read(channel)
        queue = self._queues.get(channel)
        if queue is None:
            raise AdapterError(f"{channel} is not defined in the UTS adapter")
        if self.manual:
            return self._read(channel)
        return queue.take()

    def _read(self, channel) -> Polled:
        """One GET of the channel's interface."""
        protocol = self.protocol(channel)
        answer = self.get(protocol.path, channel.interface, self.timeout_of(protocol))
        return Polled([protocol.decode(channel, item) for item in protocol.items(answer)], protocol.overflow(answer))

    def reads(self, channel) -> bool:
        """True with channels: the adapter reads them (the frame does not poll). A channel not in channels is
        not read at all; an error is logged once."""
        if not self.channels:
            return False
        if channel not in self.channels and channel not in self._undefined:
            self._undefined.add(channel)
            self.log.error("%s is not defined in the UTS adapter (channels=): it is not read", channel)
        return True

    def pending(self, channel) -> int:
        """Packets kept by the periodic read that receive() has not taken yet."""
        queue = self._queues.get(channel)
        return len(queue) if queue is not None else 0

    # ---------------------------------------------------------------- open and close

    def open(self, sink=None) -> None:
        """Checks the channels, empties their receive buffers in UTS, starts the periodic read (not if manual).

        sink: gets what was read (sink.deliver / sink.fail); None: kept until receive() takes it. Opened
        already: only the sink is set (if it had none). AdapterError if a GET fails (UTS not reachable).
        """
        if self._open:
            if sink is not None and self._sink is None:
                for queue in self._queues.values():
                    queue.clear()
                self._sink = sink
            return
        if not self.channels:
            return                                          # no channels: the frame polls with receive()
        check_channels(self.channels)
        for channel in self.channels:
            self.protocol(channel)                          # ValueError for a protocol UTS does not have
        self._queues = {channel: _RxQueue(channel, self.queue_limit, self.log) for channel in self.channels}
        self.flush()
        self._sink = sink
        self._stop.clear()
        self._open = True
        if not self.manual:
            for channel in self.channels:
                reader = threading.Thread(target=self._poll, args=(channel,), name=f"UtsRead-{channel}",
                                          daemon=True)
                self._readers.append(reader)
                reader.start()
        self.log.info("UTS adapter opened: %s; %s", ", ".join(map(str, self.channels)) or "no channels",
                      "manual read" if self.manual else f"periodic read every {self.poll_interval} s")

    def close(self) -> None:
        """Stops the periodic read (a running GET ends first, at most its timeout); drops what was not taken."""
        if not self._open:
            return
        self._stop.set()
        for reader in self._readers:
            reader.join()
        self._readers.clear()
        dropped = sum(queue.clear() for queue in self._queues.values())
        self._sink = None
        self._open = False
        self.log.info("UTS adapter closed%s", f"; {dropped} packets not taken were dropped" if dropped else "")

    def flush(self) -> None:
        """Empties the receive buffers of the channels in UTS and the packets kept by the periodic read."""
        for channel in self.channels:
            dropped = len(self._read(channel).received)
            queue = self._queues.get(channel)
            if queue is not None:
                dropped += queue.clear()
            if dropped:
                self.log.info("%s: %d old packets dropped", channel, dropped)

    def __enter__(self) -> "UtsAdapter":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _poll(self, channel: Channel) -> None:
        """Periodic read of a channel: GET, give the packets to the sink (or keep them), wait poll_interval."""
        queue = self._queues[channel]
        while not self._stop.is_set():
            sink = self._sink
            try:
                polled = self._read(channel)
            except Exception as error:
                if sink is None:
                    queue.fail(error)
                else:
                    sink.fail(channel, error)
            else:
                if sink is None:
                    queue.put(polled)
                elif polled.received or polled.overflow:
                    try:
                        sink.deliver(channel, polled)
                    except Exception:
                        self.log.exception("handling what was read on %s failed", channel)
            self._stop.wait(self.poll_interval)

    @staticmethod
    def answer(status: Optional[int], body: Optional[dict]) -> dict:
        """Body of a UTS answer; for a status other than 200, AdapterError with what statusInfo says."""
        if status == 200:
            return body or {}
        info = (body or {}).get("statusInfo") or {}
        raise AdapterError(f"UTS answered {status}: {info.get('status')} {info.get('message')}",
                           status=status, code=info.get("status"))

    # ---------------------------------------------------------------- config

    def get_config(self, target: Target) -> dict[str, Any]:
        path, interface = self._interface(target)
        return self.read_config(path, interface)

    def set_config(self, target: Target, **settings) -> None:
        path, interface = self._interface(target)
        self.write_config(path, interface, settings)
        self.log.info("%s: config %s", _channel(target), settings)

    # ---------------------------------------------------------------- filters

    def get_filter(self, target: Target) -> tuple[str, FilterGroups]:
        """(kind, groups) of the interface; kind "NONE" means no filter."""
        path, interface = self._interface(target)
        return self.read_filter(path, interface)

    def set_filter(self, target: Target, groups: FilterGroups, kind: str = "INCLUSIVE") -> None:
        """Writes the whole filter."""
        path, interface = self._interface(target)
        self.write_filter(path, interface, kind, groups)
        self.log.info("%s: filter %s %s", _channel(target), kind, groups)

    def clear_filter(self, target: Target) -> None:
        """Removes the filter; every packet passes."""
        path, interface = self._interface(target)
        self.write_filter(path, interface, "NONE", [])
        self.log.info("%s: filter cleared", _channel(target))

    def add_filter(self, msg: BaseMessageStructure) -> None:
        """Adds the message's signature bytes to the filter (read, add, write). Adding twice changes nothing."""
        path, interface = self._interface(msg)
        group = signature_filter(msg, msg.channel.framing.envelope.offset)
        kind, groups = self.read_filter(path, interface)
        if group in groups:
            return
        self.write_filter(path, interface, "INCLUSIVE", groups + [group])
        self.log.info("%s: filter + %s %s", msg.channel, type(msg).__name__, group)

    def remove_filter(self, msg: BaseMessageStructure) -> None:
        """Removes the message's group; with no group left the filter is removed."""
        path, interface = self._interface(msg)
        group = signature_filter(msg, msg.channel.framing.envelope.offset)
        kind, groups = self.read_filter(path, interface)
        if group not in groups:
            return
        groups = [g for g in groups if g != group]
        self.write_filter(path, interface, "INCLUSIVE" if groups else "NONE", groups)
        self.log.info("%s: filter - %s", msg.channel, type(msg).__name__)

    def _interface(self, target: Target) -> tuple[str, int]:
        ch = _channel(target)
        return self.protocol(ch).path, ch.interface

    # ---------------------------------------------------------------- UTS requests

    @abstractmethod
    def post(self, path: str, interface: int, body: dict, timeout: float) -> dict:
        """POST /{path}/{interface}/messages with the body from the protocol; returns the answer body.

        AdapterError for an error answer (see answer()) or no answer within timeout seconds.
        """

    @abstractmethod
    def get(self, path: str, interface: int, timeout: float) -> dict:
        """GET /{path}/{interface}/messages; returns the answer body ({"messages": [...], "isBufferOverflow": ...}).

        AdapterError for an error answer (see answer()) or no answer within timeout seconds.
        """

    def read_config(self, path: str, interface: int) -> dict:
        """Settings of an interface."""
        raise NotImplementedError(f"{type(self).__name__}.read_config")

    def write_config(self, path: str, interface: int, settings: dict) -> None:
        """Writes settings of an interface."""
        raise NotImplementedError(f"{type(self).__name__}.write_config")

    def read_filter(self, path: str, interface: int) -> tuple[str, FilterGroups]:
        """Receive filter as (kind, groups); kind "NONE" means no filter."""
        raise NotImplementedError(f"{type(self).__name__}.read_filter")

    def write_filter(self, path: str, interface: int, kind: str, groups: FilterGroups) -> None:
        """kind "INCLUSIVE": only the groups pass; "NONE": no filter."""
        raise NotImplementedError(f"{type(self).__name__}.write_filter")


def _channel(target: Target) -> Channel:
    return target if isinstance(target, Channel) else target.channel


def _channel_list(channels) -> list[Channel]:
    """A ChannelSet class or channels -> list of channels."""
    if isinstance(channels, type) and hasattr(channels, "all"):
        return list(channels.all())
    return list(channels)


class _RxQueue:
    """Packets of a channel read by the periodic read, until receive() takes them (thread-safe).

    Holds at most `limit` packets; above it the oldest are dropped and the next take() reports an overflow.
    An error of a GET is raised by the next take() that has no packets to return.
    """

    def __init__(self, channel: Channel, limit: int, log):
        self.channel = channel
        self.limit = limit
        self.log = log
        self._items: deque[Received] = deque()
        self._overflow = False
        self._error: Optional[Exception] = None
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def put(self, polled: Polled) -> None:
        with self._lock:
            self._items.extend(polled.received)
            self._overflow = self._overflow or polled.overflow
            excess = len(self._items) - self.limit
            for _ in range(max(excess, 0)):
                self._items.popleft()
            if excess > 0:
                self._overflow = True
        if excess > 0:
            self.log.warning("%s: %d packets were not taken in time and were dropped", self.channel, excess)

    def fail(self, error: Exception) -> None:
        with self._lock:
            self._error = error

    def take(self) -> Polled:
        with self._lock:
            items, overflow, error = list(self._items), self._overflow, self._error
            self._items.clear()
            self._overflow = False
            if not items and not overflow:
                self._error = None
        if error is not None and not items and not overflow:
            raise error
        return Polled(items, overflow)

    def clear(self) -> int:
        with self._lock:
            dropped = len(self._items)
            self._items.clear()
            self._overflow = False
            self._error = None
        return dropped
