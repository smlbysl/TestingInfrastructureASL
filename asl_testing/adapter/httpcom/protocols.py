"""Protocol definitions of HttpCom: how the bytes of one bus type are written to and read from HttpCom.

The HttpCom adapter holds one definition per protocol name; a channel only names its protocol.

    encode(channel, data)             TX: bytes on the line -> body of the HttpCom POST
    sent_time(answer)                 TX: time of the send in the answer of the POST, in seconds
    items(answer), overflow(answer)   RX: list of items and the overflow flag in the answer of the GET
    decode(channel, item)             RX: one item of the HttpCom GET -> Received(bytes, time)
    simulate(channel, data, time)     the item HttpCom would return (used by FakeHttpComAdapter)

Answers of HttpCom (documented for serial; the same layout is assumed for the others):
    POST : {"statusInfo": {"status": "OK", "code": 200, "message": "..."}, "timestamp": t}
    GET  : {"statusInfo": {...}, "messages": [item, ...], "isBufferOverflow": false}
    t is in microseconds (time_unit = seconds per HttpCom unit, 1e-6). GET empties the buffer of HttpCom;
    on overflow HttpCom keeps the newest packets (ring) and sets isBufferOverflow.

Ethernet, RS422 (HttpCom path: serials):
    POST body : {"message": [b0, b1, ...]}
    GET item  : {"message": [b0, b1, ...], "timestamp": t}
    An RS422 item may hold part of a stream; the channel's splitter cuts it into packets after decode.

MIL-STD-1553: a packet is a list of 16-bit values.
    POST body : {"message": [rt, subnet, word_count, word, word, ...]}
    GET item  : {"message": [rt, subnet, word_count, word, word, ...], "timestamp": t}
    example   : rt 30, subnet 1, 3 data words -> [30, 1, 3, 0x0001, 0x3344, 0x1122]

    rt, subnet and word_count are the first fields of the message (c_uint16 in the project), so the
    definition only converts the message bytes to that list and back. Values are not checked.
    The channel's byte_order must match the byte order of the message structures:

    structure               byte_order   list              32-bit field
    LittleEndianStructure   "little"     [30, 1, ...]      2 words, low word first
    BigEndianStructure      "big"        [30, 1, ...]      2 words, high word first
    mismatch                             [7680, 256, ...]  bytes of every value swapped

    Every field must start on a 16-bit boundary and have an even size; otherwise a word holds parts
    of two fields.

timeout is how long an answer of HttpCom is waited for: the TX timeout of HttpCom for the protocol plus a margin
(HttpCom: 1 s for Ethernet and 1553; for serial it depends on the baud rate, at least 1 s).

A protocol sees only the bytes on the line; envelope, splitter, signature and timing stay in the core.
To check with the real HttpCom: that Ethernet and 1553 answer like serial, and that t is in microseconds.

Interface config: each protocol has its own config class (fields = HttpCom keys, values = defaults). The HttpCom
adapter gets one per channel (configs=); open() writes them to HttpCom before the receive buffer is emptied:

    httpcom = MyHttpCom(channels=MyChannels, configs={
        MyChannels.DIAG: EthernetConfig(buffersize=2000),
        MyChannels.CONTROL: Rs422Config(baudRate=460800)})

    comm.adapter.set_config(MyChannels.DIAG, EthernetConfig(timeoutAsMs=20))   # during a test
    EthernetConfig.from_body(comm.adapter.get_config(MyChannels.DIAG))         # read back, typed

overwriteEnabled is False by default: with True, a full buffer silently overwrites old packets and HttpCom
does not report an overflow. Ethernet keys are from the HttpCom config; RS422 and 1553 keys are placeholders
until the HttpCom API is known.
"""

__author__ = "İsmail Baysal"

from dataclasses import asdict, dataclass, fields
from typing import Optional

from asl_testing.adapter.base import Received


@dataclass
class InterfaceConfig:
    """Config of one HttpCom interface; field names are the HttpCom keys of the config body."""
    buffersize: int = 1000              # packets kept in the receive buffer of HttpCom
    overwriteEnabled: bool = False      # True: full buffer overwrites old packets, no overflow reported
    timeoutAsMs: int = 10

    def to_body(self) -> dict:
        """Config -> body of the HttpCom config request."""
        return asdict(self)

    @classmethod
    def from_body(cls, body: dict):
        """Answer of a HttpCom config read -> config (keys the class does not know are ignored)."""
        names = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in body.items() if key in names})


@dataclass
class EthernetConfig(InterfaceConfig):
    interfaceType: str = "UDP"
    maxMessageSize: int = 1024


@dataclass
class Rs422Config(InterfaceConfig):     # placeholder keys: to be matched to the HttpCom serial config
    baudRate: int = 115200
    dataBits: int = 8
    parity: str = "NONE"
    stopBits: int = 1


@dataclass
class Mil1553Config(InterfaceConfig):   # placeholder keys: to be matched to the HttpCom 1553 config
    mode: str = "BC"                    # BC, RT or BM


class Protocol:
    path: str = ""                      # bus name in the HttpCom URL: /{path}/{interface}/messages
    timeout: float = 2.0                # seconds to wait for an answer of HttpCom
    config_type: type = InterfaceConfig # config class of the protocol's interfaces

    def __init__(self, time_unit: float = 1e-6):
        self.time_unit = time_unit

    def encode(self, channel, data: bytes) -> dict:
        """Bytes on the line -> HttpCom request body."""
        return {"message": self.to_list(channel, data)}

    def sent_time(self, answer: Optional[dict]) -> Optional[float]:
        """Time of the send in the answer of a POST, in seconds."""
        return self._seconds((answer or {}).get("timestamp"))

    def items(self, answer: Optional[dict]) -> list[dict]:
        """Received items in the answer of a GET."""
        return (answer or {}).get("messages") or []

    def overflow(self, answer: Optional[dict]) -> bool:
        """True if the receive buffer of HttpCom overflowed before the GET."""
        return bool((answer or {}).get("isBufferOverflow"))

    def decode(self, channel, item: dict) -> Received:
        """One HttpCom item -> bytes and time."""
        return Received(self.to_bytes(channel, item["message"]), self._seconds(item.get("timestamp")))

    def simulate(self, channel, data: bytes, timestamp: Optional[float]) -> dict:
        """HttpCom item for data, as if the device had sent it."""
        item = self.encode(channel, data)
        if timestamp is not None:
            item["timestamp"] = self.httpcom_time(timestamp)
        return item

    def httpcom_time(self, seconds: float) -> int:
        """Seconds -> HttpCom time units (whole number, as HttpCom reports)."""
        return round(seconds / self.time_unit)

    def _seconds(self, timestamp) -> Optional[float]:
        return None if timestamp is None else timestamp * self.time_unit

    def to_list(self, channel, data: bytes) -> list[int]:
        return list(data)

    def to_bytes(self, channel, values: list[int]) -> bytes:
        return bytes(values)


class EthernetProtocol(Protocol):
    path = "ethernet"
    config_type = EthernetConfig


class Rs422Protocol(Protocol):
    path = "serials"                    # HttpCom calls it serial (RS422 or RS232 on the same endpoint)
    timeout = 3.0
    config_type = Rs422Config


class Mil1553Protocol(Protocol):
    path = "mil1553"
    config_type = Mil1553Config

    def to_list(self, channel, data: bytes) -> list[int]:
        return [int.from_bytes(data[i:i + 2], channel.byte_order) for i in range(0, len(data), 2)]

    def to_bytes(self, channel, values: list[int]) -> bytes:
        return b"".join(word.to_bytes(2, channel.byte_order) for word in values)
