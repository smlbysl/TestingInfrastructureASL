"""UtsAdapter: the adapter of UTS (UTS is an HTTP service); everything of UTS in one class.

    message flow    send(channel, wire), receive(channel)                     used by the transport
    config, filter  get_config, set_config, get_filter, set_filter,           used by the test:
                    clear_filter, add_filter(msg), remove_filter(msg)         comm.adapter.add_filter(status)
    UTS requests    post, get, read_config, write_config, read_filter,        to be written for the real UTS
                    write_filter

The adapter holds the protocol definitions (protocols.py). It is built with one line per channel; the line
names the protocol and the UTS interface number of the channel (the channel itself is only a name):

    uts = MyUts({MyChannels.CONTROL: {"protocol": "rs422", "interface": 0},
                 MyChannels.DIAG:    {"protocol": "ethernet", "interface": 1, "config": {"bufferSize": 2000}}})

    protocol    "rs422" | "ethernet" | "mil1553" (keys of self.protocols)
    interface   the UTS interface number; two channels on one interface: ValueError
    config      optional; written to UTS with set_config when the adapter opens

The adapter finds the definition of the line's protocol and uses it:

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
answered yet. Different interfaces do not wait for each other. GET takes no lock: one thread reads a channel (its reading thread, or the test with comm.receive() when
manual=True). Config and filter calls are synchronous, independent of the RX / TX threads, logged as INFO.

Reading is done by the Adapter base (one Read-<channel> thread per channel, a GET every poll_interval seconds).
comm.open() calls open(sink): connect() writes the configs of the lines, the base empties the receive buffers in
UTS and, unless manual=True, starts the reading threads. comm.close() calls close().

    uts = MyUts(lines)                                  # manual=False: periodic read
    comm = Comm(uts, [ProjectBase])
    comm.open()                                         # opens the adapter too

    manual=False    periodic read; the frame handles the packets in the reading thread
    manual=True     no read by itself; the test reads with comm.receive(channel) (one GET)

A channel that is not in the lines is not read (the frame logs an error once). receive() makes one GET
(comm.receive(), or the adapter used without Comm).

Open until the UTS API is available: body of config and filter calls
(master: {"type": kind, "filter": [[{"filterBytePos", "filterValue"}]]}).
"""

__author__ = "İsmail Baysal"

import logging
import threading
from abc import abstractmethod
from typing import Any, Optional, Union

from asl_testing.adapter.base import Adapter, AdapterError, FilterGroups, Polled
from asl_testing.adapter.uts.filters import signature_filter
from asl_testing.adapter.uts.protocols import EthernetProtocol, Mil1553Protocol, Protocol, Rs422Protocol
from asl_testing.channel.channel import Channel
from asl_testing.message.base import BaseMessageStructure

Target = Union[Channel, BaseMessageStructure]


class UtsAdapter(Adapter):
    host_clock = False      # times are UTS times

    line_keys = ("protocol", "interface", "config")

    def __init__(self, lines: dict[Channel, dict], *, time_unit: float = 1e-6, timeout: Optional[float] = None,
                 manual: bool = False, poll_interval: float = 0.005, log=None):
        super().__init__(lines, manual=manual, poll_interval=poll_interval, log=log or logging.getLogger(__name__))
        # protocol name (the "protocol" of a line) -> definition; time_unit: seconds per UTS time unit
        self.protocols: dict[str, Protocol] = {
            "ethernet": EthernetProtocol(time_unit),
            "rs422": Rs422Protocol(time_unit),
            "mil1553": Mil1553Protocol(time_unit),
        }
        self.timeout = timeout          # seconds for every request; None: the timeout of each protocol
        self._post_locks: dict[tuple[str, int], threading.Lock] = {}     # one per (path, interface)
        self._guard = threading.Lock()                                   # creating a lock in _post_locks
        self._check_lines()

    def _check_lines(self) -> None:
        """Every line: known keys, a known protocol, a whole interface number; one channel per UTS interface."""
        used: dict[tuple[str, int], Channel] = {}
        for channel, line in self.lines.items():
            unknown = set(line) - set(self.line_keys)
            if unknown:
                raise ValueError(f"{channel}: unknown UTS line settings {sorted(unknown)} "
                                 f"(known: {', '.join(self.line_keys)})")
            if line.get("protocol") not in self.protocols:
                raise ValueError(f"{channel}: UTS line needs protocol = one of {', '.join(self.protocols)}, "
                                 f"not {line.get('protocol')!r}")
            if not isinstance(line.get("interface"), int) or isinstance(line.get("interface"), bool):
                raise ValueError(f"{channel}: UTS line needs interface = a whole number, not {line.get('interface')!r}")
            if not isinstance(line.get("config", {}), dict):
                raise ValueError(f"{channel}: config of a UTS line is a table of settings")
            key = (line["protocol"], line["interface"])
            if key in used:
                raise ValueError(f"{used[key]} and {channel} use the same UTS interface {key[0]}:{key[1]}; "
                                 f"an interface has one channel")
            used[key] = channel

    def protocol(self, channel) -> Protocol:
        """Definition of the protocol of the channel's line."""
        return self.protocols[self.line(channel)["protocol"]]

    def interface(self, channel) -> int:
        """UTS interface number of the channel's line."""
        return self.line(channel)["interface"]

    def timeout_of(self, protocol: Protocol) -> float:
        """Seconds a request of the protocol waits for an answer."""
        return protocol.timeout if self.timeout is None else self.timeout

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        """Sends the bytes on the line of a channel; returns the UTS time of the send in seconds (or None)."""
        protocol = self.protocol(channel)
        body = protocol.encode(channel, wire)
        interface = self.interface(channel)
        with self._post_lock(protocol.path, interface):
            answer = self.post(protocol.path, interface, body, self.timeout_of(protocol))
        return protocol.sent_time(answer)

    def _post_lock(self, path: str, interface: int) -> threading.Lock:
        with self._guard:
            return self._post_locks.setdefault((path, interface), threading.Lock())

    def receive(self, channel) -> Polled:
        """One GET of the channel's interface: what it received since the last GET."""
        protocol = self.protocol(channel)
        answer = self.get(protocol.path, self.interface(channel), self.timeout_of(protocol))
        return Polled([protocol.decode(channel, item) for item in protocol.items(answer)], protocol.overflow(answer))

    # ---------------------------------------------------------------- open

    def connect(self) -> None:
        """Writes the config of every line that has one (config = {...}) to UTS."""
        for channel, line in self.lines.items():
            if line.get("config"):
                self.set_config(channel, **line["config"])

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
        return self.protocol(ch).path, self.interface(ch)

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

