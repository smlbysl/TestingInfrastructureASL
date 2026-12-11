"""HttpComAdapter: the adapter of HttpCom (HttpCom is an HTTP service); everything of HttpCom in one class.

    message flow    send(channel, wire), receive(channel)                     used by the transport
    config, filter  get_config, set_config, get_filter, set_filter,           used by the test:
                    clear_filter, add_filter(msg), remove_filter(msg)         comm.adapter.add_filter(status)
    HttpCom requests    post, get, delete_messages, read_config, write_config,    to be written for the real HttpCom
                    read_filter, write_filter

The adapter holds the protocol definitions (protocols.py). A channel names only its link (line type); the
adapter maps the link to its protocol (LINK_PROTOCOLS) and uses the definition:

    send(channel, wire)     protocol.encode -> post(path, interface, body, timeout) -> time of the send
    receive(channel)        get(path, interface, timeout) -> protocol.decode of every item, overflow flag

post and get return the JSON body of the answer of HttpCom. For an answer that is not 200, the adapter for
the real HttpCom raises answer(status, body), which reads statusInfo into an AdapterError:

    def post(self, path, interface, body, timeout):
        status, answer = self.wrapper.....              # the existing module
        return self.answer(status, answer)

POST sends on an interface; GET returns what was received there and empties the buffer; DELETE empties the
buffer without returning it (flush at open). An adapter for the real HttpCom subclasses HttpComAdapter, calls
super().__init__() and writes post, get and delete_messages (the config and
filter requests when they are needed; until then they raise NotImplementedError). A request that is not
answered within timeout seconds is given up and raises AdapterError; it is not repeated. The timeout comes
from the protocol definition (Ethernet and 1553: 2 s, RS422: 3 s), or from HttpComAdapter(timeout=...).

send() makes one POST at a time per interface: HttpCom may overwrite a message whose POST has not been
answered yet. Different interfaces do not wait for each other. GET takes no lock: one thread reads a channel (its reading thread, or the test with comm.receive() when
manual=True). Config and filter calls are synchronous, independent of the RX / TX threads, logged as INFO.

Reading: the adapter reads the channels defined in HttpCom itself (channels=, a ChannelSet or a list).
comm.open() calls open(sink): it checks the channels, writes the config of every channel in configs
(channel -> EthernetConfig / Rs422Config / Mil1553Config, see protocols.py), empties their receive buffers in HttpCom and, unless
manual=True, starts one thread per channel (HttpComRead-<channel>) that makes a GET every poll_interval seconds
and gives the packets to the sink (the frame handles them in that thread). comm.close() calls close().

    httpcom = MyHttpCom(channels=MyChannels)                    # manual=False: periodic read
    httpcom = MyHttpCom(channels=MyChannels, configs={MyChannels.DIAG: EthernetConfig(buffersize=2000)})
    comm = Comm(httpcom, [ProjectBase])
    comm.open()                                         # opens the adapter too

    manual=False    periodic read; the frame handles the packets in the reading thread
    manual=True     no read by itself; the test reads with comm.receive(channel) (one GET)

Config on open (config_check=):
    "apply"   (default) write configs, read them back, AdapterError listing every key that did not take
    "verify"  do not write; read and compare, AdapterError on a difference (the station must be set up already)
    "none"    write only (an HttpCom whose config cannot be read)
Only the keys given are compared. A value read back as text ("2000") equals the number written (2000).

Between tests (the bench calls begin_test / end_test): a config key or a filter a test changes goes back to its
value before the test (the old value is read before the first change of a key; if it cannot be read, a
warning). HttpCom in INIT mode (503) at open: retried every 0.5 s up to ready_timeout seconds (default 30).

A channel that is not in channels is not read (the frame logs an error once). receive() makes one GET
(comm.receive(), or the adapter used without Comm).

Open until the HttpCom API is available: body of config and filter calls
(master: {"type": kind, "filter": [[{"filterBytePos", "filterValue"}]]}).
"""

__author__ = "İsmail Baysal"

import logging
import threading
import time
from abc import abstractmethod
from typing import Any, Iterable, Optional, Union

from asl_testing.adapter.base import Adapter, AdapterError, FilterGroups, Polled, _channel_of
from asl_testing.adapter.httpcom.protocols import EthernetProtocol, Mil1553Protocol, Protocol, Rs422Protocol
from asl_testing.channel.channel import Channel, Link, check_channels
from asl_testing.message.base import BaseMessageStructure

Target = Union[Channel, BaseMessageStructure]

# link of a channel (line type) -> HttpCom protocol; a serial link is "rs422" in HttpCom whatever its level
LINK_PROTOCOLS = {
    Link.ETHERNET: "ethernet",
    Link.RS232: "rs422",
    Link.RS422: "rs422",
    Link.RS485: "rs422",
    Link.MIL1553: "mil1553",
}


class HttpComAdapter(Adapter):
    def __init__(self, time_unit: float = 1e-6, timeout: Optional[float] = None, log=None, *,
                 channels: Iterable[Channel] = (), configs: Optional[dict[Channel, Any]] = None,
                 manual: bool = False, poll_interval: float = 0.005,
                 interfaces: Optional[dict[Channel, int]] = None, config_check: str = "apply",
                 ready_timeout: float = 30.0):
        super().__init__()
        # protocol name -> definition; time_unit: seconds per HttpCom time unit
        self.protocols: dict[str, Protocol] = {
            "ethernet": EthernetProtocol(time_unit),
            "rs422": Rs422Protocol(time_unit),
            "mil1553": Mil1553Protocol(time_unit),
        }
        self.link_protocols: dict[Link, str] = dict(LINK_PROTOCOLS)    # link of a channel -> protocol name
        self.interfaces: dict[Channel, int] = dict(interfaces or {})   # channel -> HttpCom interface (station file)
        self.timeout = timeout          # seconds for every request; None: the timeout of each protocol
        self.log = log or logging.getLogger(__name__)
        self._post_locks: dict[tuple[str, int], threading.Lock] = {}     # one per (path, interface)
        self._guard = threading.Lock()                                   # creating a lock in _post_locks
        # reading: see open()
        self.channels: list[Channel] = _channel_list(channels)          # channels defined in HttpCom
        self.configs: dict[Channel, Any] = dict(configs or {})          # channel -> config written on open
        self.manual = manual                    # True: no periodic read, receive() makes a GET
        self.poll_interval = poll_interval      # seconds between two GETs of the periodic read
        self.retry_interval = 1.0               # longest wait between two GETs while HttpCom does not answer
        self._readers: list[threading.Thread] = []
        self._stop = threading.Event()
        self._open = False
        if config_check not in CONFIG_CHECKS:
            raise ValueError(f"config_check must be one of {CONFIG_CHECKS}, not {config_check!r}")
        self.config_check = config_check
        self.ready_timeout = ready_timeout      # seconds to wait for HttpCom to leave INIT mode (503) at open
        self._config_before: Optional[dict[Channel, dict]] = None     # during a test: key -> value before it

    def protocol(self, channel) -> Protocol:
        """HttpCom protocol definition of the channel's link (LINK_PROTOCOLS: RS-232 / 422 / 485 -> serials)."""
        try:
            return self.protocols[self.link_protocols[channel.link]]
        except KeyError:
            raise ValueError(f"HttpCom adapter has no protocol for link {channel.link} (channel {channel})") from None

    def number(self, channel) -> int:
        """HttpCom interface number of a channel: given by the station file (interfaces=), or channel.interface."""
        number = self.interfaces.get(channel, channel.interface)
        if number is None:
            raise ValueError(f"{channel}: no HttpCom interface number (a port name with digits, or interface = N "
                             f"in the station file)")
        return number

    def timeout_of(self, protocol: Protocol) -> float:
        """Seconds a request of the protocol waits for an answer."""
        return protocol.timeout if self.timeout is None else self.timeout

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        """Sends the bytes on the line of a channel; returns the HttpCom time of the send in seconds (or None)."""
        protocol = self.protocol(channel)
        body = protocol.encode(channel, wire)
        with self._post_lock(protocol.path, self.number(channel)):
            answer = self.post(protocol.path, self.number(channel), body, self.timeout_of(protocol))
        return protocol.sent_time(answer)

    def _post_lock(self, path: str, interface: int) -> threading.Lock:
        with self._guard:
            return self._post_locks.setdefault((path, interface), threading.Lock())

    def receive(self, channel) -> Polled:
        """One GET of the channel's interface: what it received since the last GET."""
        protocol = self.protocol(channel)
        answer = self.get(protocol.path, self.number(channel), self.timeout_of(protocol))
        return Polled([protocol.decode(channel, item) for item in protocol.items(answer)], protocol.overflow(answer))

    def reads(self, channel) -> bool:
        """True if the channel is in channels (the adapter reads it)."""
        return channel in self.channels

    # ---------------------------------------------------------------- open and close

    def open(self, sink) -> None:
        """Checks the channels, empties their receive buffers in HttpCom, starts the periodic read (not if manual).

        sink gets what was read (sink.deliver / sink.fail). Opened already: nothing.
        AdapterError if a GET fails (HttpCom not reachable): the test does not start.
        """
        if self._open or not self.channels:
            return
        check_channels(self.channels)
        seen: dict[tuple[str, int], Channel] = {}
        for channel in self.channels:
            where = self._interface(channel)                # ValueError for a link HttpCom does not have
            if where in seen:
                raise ValueError(f"{seen[where]} and {channel} are the same HttpCom interface {where[0]}/{where[1]}")
            seen[where] = channel
        for channel in self.configs:
            if channel not in self.channels:
                raise ValueError(f"config given for {channel}, which is not in channels")
        self._wait_ready()
        self._open_configs()
        self.flush()
        self._stop.clear()
        self._open = True
        if not self.manual:
            for channel in self.channels:
                reader = threading.Thread(target=self._poll, args=(channel, sink), name=f"HttpComRead-{channel}",
                                          daemon=True)
                self._readers.append(reader)
                reader.start()
        self.log.info("HttpCom adapter opened: %s; %s", ", ".join(map(str, self.channels)),
                      "manual read" if self.manual else f"periodic read every {self.poll_interval} s")

    def _wait_ready(self) -> None:
        """HttpCom answers 503 while it is in INIT mode: wait (DELETE of the first channel) up to ready_timeout."""
        channel = self.channels[0]
        protocol = self.protocol(channel)
        deadline = time.monotonic() + self.ready_timeout
        logged = False
        while True:
            try:
                self.delete_messages(protocol.path, self.number(channel), self.timeout_of(protocol))
                return
            except NotImplementedError:
                return                                  # flush() warns
            except AdapterError as error:
                if error.status != 503 or time.monotonic() >= deadline:
                    if error.status == 503:
                        raise AdapterError(f"HttpCom still in INIT mode after {self.ready_timeout} s",
                                           status=503, code=error.code) from error
                    raise
                if not logged:
                    self.log.info("HttpCom in INIT mode (503): waiting up to %s s", self.ready_timeout)
                    logged = True
                time.sleep(0.5)

    def _open_configs(self) -> None:
        """configs of the channels by config_check: apply (write + read back), verify (read), none (write)."""
        problems = []
        for channel, config in self.configs.items():
            expected = self._config_body(channel, config)
            if self.config_check != "verify":
                self.set_config(channel, config)
            if self.config_check == "none":
                continue
            read = self.get_config(channel)
            problems += [f"{channel} {key}: expected {value!r}, HttpCom has {read.get(key, '<missing>')!r}"
                         for key, value in expected.items() if not _same_value(read.get(key, _MISSING), value)]
        if problems:
            raise AdapterError("HttpCom config differs (config_check=%r):\n  " % self.config_check
                               + "\n  ".join(problems))

    def begin_test(self) -> None:
        """A test starts: config keys and filters it changes go back at end_test()."""
        super().begin_test()
        self._config_before = {}

    def end_test(self) -> None:
        """Config keys the test changed back to their values before it; then its filters (Adapter)."""
        before, self._config_before = self._config_before, None
        failed = []
        for channel, values in (before or {}).items():
            known = {k: v for k, v in values.items() if v is not _MISSING}
            if not known:
                continue
            try:
                path, interface = self._interface(channel)
                self.write_config(path, interface, known)
                self.log.info("%s: config of the test taken back: %s", channel, known)
            except Exception as error:
                self.log.error("%s: config of the test could not be taken back: %s", channel, error)
                failed.append(f"{channel} config: {error}")
        try:
            super().end_test()
        except AdapterError as error:
            failed.append(str(error))
        if failed:
            raise AdapterError("; ".join(failed))

    def close(self) -> None:
        """Stops the periodic read (a running GET ends first, at most its timeout)."""
        if not self._open:
            return
        self._stop.set()
        for reader in self._readers:
            reader.join()
        self._readers.clear()
        self._open = False
        self.log.info("HttpCom adapter closed")

    def flush(self) -> None:
        """Empties the receive buffers of the channels in HttpCom (packets left from an earlier run): one DELETE each."""
        for channel in self.channels:
            protocol = self.protocol(channel)
            try:
                self.delete_messages(protocol.path, self.number(channel), self.timeout_of(protocol))
            except NotImplementedError:
                self.log.warning("%s has no delete_messages: receive buffers not cleared at open (packets of an "
                                 "earlier run may arrive)", type(self).__name__)
                return
            self.log.info("%s: receive buffer cleared", channel)

    def _poll(self, channel: Channel, sink) -> None:
        """Periodic read of a channel: GET, give the packets to the sink, wait poll_interval.

        A failing GET is reported (sink.fail: LinkError); while it keeps failing the wait doubles up to
        retry_interval (1 s), so an HttpCom that is down does not flood the log and the trace (one LinkError a
        second per channel instead of hundreds). The first GET that
        works again is logged and the normal interval comes back."""
        wait = self.poll_interval
        failing = 0
        while not self._stop.is_set():
            try:
                polled = self.receive(channel)
            except Exception as error:
                failing += 1
                sink.fail(channel, error)               # every test during an outage sees a LinkError
                wait = min(max(wait * 2, self.poll_interval), self.retry_interval)
                self._stop.wait(wait)
                continue
            if failing:
                self.log.info("%s: HttpCom answers again after %d failed GETs", channel, failing)
                failing, wait = 0, self.poll_interval
            if polled.received or polled.overflow:
                try:
                    sink.deliver(channel, polled)
                except Exception:                       # e.g. a splitter error: the reading goes on
                    self.log.exception("handling what was read on %s failed", channel)
            self._stop.wait(self.poll_interval)

    @staticmethod
    def answer(status: Optional[int], body: Optional[dict]) -> dict:
        """Body of a HttpCom answer; for a status other than 200, AdapterError with what statusInfo says."""
        if status == 200:
            return body or {}
        info = (body or {}).get("statusInfo") or {}
        raise AdapterError(f"HttpCom answered {status}: {info.get('status')} {info.get('message')}",
                           status=status, code=info.get("status"))

    # ---------------------------------------------------------------- config

    def get_config(self, target: Target) -> dict[str, Any]:
        """Config of the target's interface as HttpCom returns it (typed: EthernetConfig.from_body(...))."""
        path, interface = self._interface(target)
        return self.read_config(path, interface)

    def set_config(self, target: Target, config=None, **settings) -> None:
        """Writes a config object of the protocol (EthernetConfig, ...) and/or single keys to the interface.
        During a test the old values are noted first (end_test writes them back)."""
        channel = _channel_of(target)
        body = self._config_body(channel, config)
        body.update(settings)
        path, interface = self._interface(target)
        if self._config_before is not None:
            self._note_config(channel, body)
        log = self.__dict__.get("_keep_log")
        if log is not None:
            new = [k for k in body if ("config", channel, k) not in log]
            if new:
                try:
                    current = self.get_config(channel)
                except Exception:
                    current = {}
                for k in new:
                    log[("config", channel, k)] = current.get(k, _MISSING)
        self.write_config(path, interface, body)
        self.log.info("%s: config %s", channel, body)

    def keep_since(self, token) -> dict:
        """Filters (Adapter) and config keys changed in a suite / run block stay after the test."""
        outer, log = token
        saved = super().keep_since(token)
        before = self._config_before or {}
        for key, value in log.items():
            if key[0] == "config":
                noted = before.get(key[1], {})
                saved[key] = noted.pop(key[2]) if key[2] in noted else value
                if outer is not None:
                    outer.setdefault(key, saved[key])
        return saved

    def undo_kept(self, saved: dict) -> None:
        super().undo_kept(saved)
        configs: dict = {}
        for key, value in saved.items():
            if key[0] == "config" and value is not _MISSING:
                configs.setdefault(key[1], {})[key[2]] = value
        for channel, values in configs.items():
            try:
                path, interface = self._interface(channel)
                self.write_config(path, interface, values)
            except Exception as error:
                self.log.error("%s: config of the suite could not be taken back: %s", channel, error)

    def _config_body(self, channel: Channel, config) -> dict:
        if config is None:
            return {}
        expected = self.protocol(channel).config_type
        if not isinstance(config, expected):
            raise TypeError(f"{channel}: config must be {expected.__name__}, not {type(config).__name__}")
        return dict(config.to_body())

    def _note_config(self, channel: Channel, body: dict) -> None:
        """Values before the test of the keys about to change (read once per key)."""
        noted = self._config_before.setdefault(channel, {})
        new = [k for k in body if k not in noted]
        if not new:
            return
        try:
            current = self.get_config(channel)
        except Exception as error:
            self.log.warning("%s: config cannot be read (%s); %s will not be taken back after the test",
                             channel, error, ", ".join(new))
            current = {}
        for key in new:
            noted[key] = current.get(key, _MISSING)

    # ---------------------------------------------------------------- filters
    # The filter API (add_filter, remove_filter, set_filter, clear_filter) is in the Adapter base; HttpCom
    # applies a filter in its hardware and reports the filter it holds.

    def get_filter(self, target: Target) -> tuple[str, FilterGroups]:
        """(kind, groups) of the interface as HttpCom reports it; kind "NONE" means no filter."""
        path, interface = self._interface(target)
        return self.read_filter(path, interface)

    def apply_filter(self, channel: Channel, kind: str, groups: FilterGroups) -> None:
        """Writes the filter to the interface in HttpCom."""
        path, interface = self._interface(channel)
        self.write_filter(path, interface, kind, groups)

    def _interface(self, target: Target) -> tuple[str, int]:
        ch = _channel_of(target)
        return self.protocol(ch).path, self.number(ch)

    # ---------------------------------------------------------------- HttpCom requests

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

    def delete_messages(self, path: str, interface: int, timeout: float) -> dict:
        """Empties the receive buffer of an interface in HttpCom (DELETE /{path}/{interface}/messages); returns the
        answer body. The real HttpCom: wrapper.delete_message(interface) -> 200, "Messages deleted"; 404: no such
        interface, 503: HttpCom in INIT mode (answer() turns both into an AdapterError, so open() fails).

        AdapterError for an error answer (see answer()) or no answer within timeout seconds.

        Not abstract, so an adapter written before it existed still works: without it open() does not wait for
        INIT mode and does not empty the buffers (a warning says so).
        """
        raise NotImplementedError(f"{type(self).__name__}.delete_messages")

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


CONFIG_CHECKS = ("apply", "verify", "none")
_MISSING = object()


def _same_value(read, written) -> bool:
    """A value read back equals the one written (HttpCom may return numbers and booleans as text)."""
    if read is _MISSING:
        return False
    if read == written:
        return True
    return str(read).strip().lower() == str(written).strip().lower()


def _channel_list(channels) -> list[Channel]:
    """A ChannelSet class or channels -> list of channels."""
    if isinstance(channels, type) and hasattr(channels, "all"):
        return list(channels.all())
    return list(channels)

