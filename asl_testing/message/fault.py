"""Fault injection: the next send(s) of a message go out wrong on purpose (robustness tests).

    from asl_testing import Fault

    cmd.inject(Fault.bad_checksum())                    # the next send
    cmd.inject(Fault.bad_checksum(), times=3)           # the next 3 sends; times=None: every one, until ...
    cmd.inject(None)                                    # ... it is removed (or the test ends)
    signals.command.inject(Fault.bad_checksum())        # by the common name: every message of the group

    Fault.bad_checksum()            the checksum bytes inverted
    Fault.bad_length(+2)            the length field says 2 more than it should; bad_length(value=3): says 3
    Fault.resize(10)                only the first 10 bytes (a longer size: filled with zeros)
    Fault.extra(b"\\x00\\x00")        bytes after the packet
    Fault.flip(13)                  one bit inverted (bit 0: the lowest bit of byte 0, bit 8: of byte 1)
    Fault.corrupt(4, 0xFF)          byte 4 becomes 0xFF (a negative offset: from the end)
    Fault.raw(b"\\x01\\x02")          these bytes instead of the packet
    Fault.good_checksum()           the checksum of the changed bytes, written over the last ones

    Fault.bad_length(+2) + Fault.good_checksum()        several, from left to right: only the length is wrong

Where: after pack() (length, counter and checksum are right there), before the channel's envelope and the adapter: only
the message is wrong, not the header the channel adds. The object keeps its values and its counter goes on. A send
that fails (LinkError) does not use the fault up.

A fault the message cannot have (no checksum field, a bit past its end) is a ValueError at inject(). What a test
injects goes away at its end (asl_testing/bench/bench.py).

MessageSent.raw has the bytes that went out, .fault the name of the fault, .rejected whether a receiver has to refuse
the packet; traffic.csv: direction TX-FAULT, note = the name. A simulated device (@on(cmd, MessageSent) of a node) does
not see a packet it would refuse.
"""

__author__ = "İsmail Baysal"

import logging
from typing import Callable, NamedTuple, Optional

from asl_testing.message.fields import ChecksumType, LengthType

_log = logging.getLogger(__name__)

Change = Callable[[object, bytes], bytes]               # (message, bytes) -> changed bytes


class Fault:
    """What is changed in the bytes of a packet; used by any number of messages."""

    def __init__(self, name: str, *changes: Change):
        self.name = name
        self.changes = changes

    def __add__(self, other: "Fault") -> "Fault":
        return Fault(f"{self.name} + {other.name}", *self.changes, *other.changes)

    def __repr__(self) -> str:
        return f"Fault({self.name})"

    def apply(self, msg, raw: bytes) -> bytes:
        for change in self.changes:
            raw = change(msg, raw)
        return raw

    # ---------------------------------------------------------------- kinds

    @classmethod
    def bad_checksum(cls) -> "Fault":
        def change(msg, raw):
            size = _checksum_size(msg, raw)
            return raw[:-size] + bytes(b ^ 0xFF for b in raw[-size:])
        return cls("bad_checksum", change)

    @classmethod
    def good_checksum(cls) -> "Fault":
        def change(msg, raw):
            size = _checksum_size(msg, raw)
            field = type(msg._find_field(ChecksumType))()
            field.val = field.compute(raw[:-size])
            return raw[:-size] + _bytes_of(field)
        return cls("good_checksum", change)

    @classmethod
    def bad_length(cls, delta: int = 1, value: Optional[int] = None) -> "Fault":
        def change(msg, raw):
            field = msg._find_field(LengthType)
            if field is None:
                raise ValueError(f"{type(msg).__name__} has no length field")
            at, wrong = field.offset_in(msg), field.from_raw(msg, raw)
            wrong.val = wrong.val + delta if value is None else value
            data = _bytes_of(wrong)
            return raw[:at] + data + raw[at + len(data):]
        return cls(f"bad_length({delta:+d})" if value is None else f"bad_length(value={value})", change)

    @classmethod
    def resize(cls, length: int) -> "Fault":
        if length < 0:
            raise ValueError("resize: 0 bytes or more")
        return cls(f"resize({length})", lambda msg, raw: raw[:length].ljust(length, b"\0"))

    @classmethod
    def extra(cls, data: bytes) -> "Fault":
        return cls(f"extra({_short(data)})", lambda msg, raw: raw + bytes(data))

    @classmethod
    def flip(cls, bit: int) -> "Fault":
        def change(msg, raw):
            if not 0 <= bit < 8 * len(raw):
                raise ValueError(f"flip({bit}): the packet of {type(msg).__name__} has {8 * len(raw)} bits")
            data = bytearray(raw)
            data[bit // 8] ^= 1 << (bit % 8)
            return bytes(data)
        return cls(f"flip({bit})", change)

    @classmethod
    def corrupt(cls, offset: int, value: int) -> "Fault":
        if not 0 <= value <= 0xFF:
            raise ValueError(f"corrupt: a byte (0 to 0xFF), not {value}")

        def change(msg, raw):
            if not -len(raw) <= offset < len(raw):
                raise ValueError(f"corrupt({offset}, ...): the packet of {type(msg).__name__} has {len(raw)} bytes")
            data = bytearray(raw)
            data[offset] = value
            return bytes(data)
        return cls(f"corrupt({offset}, 0x{value:02X})", change)

    @classmethod
    def raw(cls, data: bytes) -> "Fault":
        return cls(f"raw({_short(data)})", lambda msg, raw: bytes(data))


def _bytes_of(field) -> bytes:
    return memoryview(field).tobytes()                  # bytes(field) is that many zeros: a field is also a number


def _short(data: bytes) -> str:
    return data.hex(" ") if len(data) <= 8 else f"{len(data)} bytes"


def _checksum_size(msg, raw: bytes) -> int:
    size = msg._trailer_size()
    if not size:
        raise ValueError(f"{type(msg).__name__} has no checksum field")
    if len(raw) < size:
        raise ValueError(f"{type(msg).__name__}: {len(raw)} bytes are too few for its checksum")
    return size


# ---------------------------------------------------------------- the faults of the messages

class _Injected:
    """A fault on a message, with the number of sends left (None: every send)."""

    def __init__(self, msg, fault: Fault, times: Optional[int]):
        self.msg = msg
        self.fault = fault
        self.left = times


class _Sending(NamedTuple):
    """The bytes of one send."""
    raw: bytes
    image: bytes                                        # what a receiver reads; of a refused packet: the object's values
    injected: Optional[_Injected] = None
    rejected: bool = False


# id(message) -> its fault (ctypes objects are not hashable). Here and not on the message, so a scope of the bench finds
# all of them. A message's entry changes only under the message's lock.
_injected: dict[int, _Injected] = {}


def check(msg, fault: Fault, times: Optional[int]) -> None:
    """Tries the fault on the packet as it is now; ValueError / TypeError if it cannot be injected."""
    if not isinstance(fault, Fault):
        raise TypeError(f"inject: a Fault or None, not {type(fault).__name__}")
    if times is not None and times < 1:
        raise ValueError("inject: times is 1 or more, or None (until it is removed)")
    if msg.tx_state is None:
        raise ValueError(f"{type(msg).__name__} is not sent (no TX direction), nothing to inject a fault into")
    image = bytes(msg)
    fault.apply(msg, image[:msg.body_size()] + image[msg._trailer_offset():])


def inject(msg, fault: Optional[Fault], times: Optional[int]) -> None:
    if fault is not None:
        check(msg, fault, times)
    with msg.locked_update():
        if fault is None:
            _injected.pop(id(msg), None)
        else:
            _injected[id(msg)] = _Injected(msg, fault, times)


def faulty(msg, raw: bytes, image: bytes) -> _Sending:
    """TX layer: what goes out for the packed bytes."""
    injected = _injected.get(id(msg))
    if injected is None:
        return _Sending(raw, image)
    out = injected.fault.apply(msg, raw)
    if out == raw:
        _log.warning("%s: %s changed nothing in this packet", type(msg).__name__, injected.fault)
    signature = msg._signature
    rejected = not msg.validate(out) or (signature is not None and signature.compute(out) != msg._signature_id)
    return _Sending(out, image if rejected else msg._image(out, msg._rx_body(out)), injected, rejected)


def sent(injected: _Injected) -> None:
    """TX layer: the packet went out; a used-up fault is removed."""
    if injected.left is not None:
        injected.left -= 1
        if injected.left <= 0 and _injected.get(id(injected.msg)) is injected:
            del _injected[id(injected.msg)]


def state() -> dict:
    """The faults now: a scope of the bench keeps them ..."""
    return dict(_injected)


def restore(saved: dict) -> None:
    """... and at its end removes the ones injected since; one that was replaced or removed comes back."""
    for key, injected in {**_injected, **saved}.items():
        with injected.msg.locked_update():
            before = saved.get(key)
            if before is not None and before.left != 0:
                _injected[key] = before
            else:
                _injected.pop(key, None)
