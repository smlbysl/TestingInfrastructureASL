"""Fault injection: the next send(s) of a message go out wrong on purpose (robustness tests).

    from asl_testing import Fault

    cmd.inject(Fault.bad_checksum())                 # next send: checksum bytes inverted
    cmd.inject(Fault.bad_length(+2))                 # length field says 2 more than the packet has
    cmd.inject(Fault.resize(10))                     # only the first 10 bytes go (or padded with zeros)
    cmd.inject(Fault.flip(13))                       # bit 13 of the packet (bit 0: lowest bit of byte 0)
    cmd.inject(Fault.corrupt(4, 0xFF))               # byte 4 becomes 0xFF (negative offset: from the end)
    cmd.inject(Fault.extra(b"\x00\x00"))             # bytes after the packet
    cmd.inject(Fault.raw(b"\x01\x02"))               # these bytes instead of the packet
    cmd.inject(Fault.bad_checksum(times=3))          # the next 3 sends; times=None: until cmd.inject(None)
    cmd.inject(Fault.flip(0) + Fault.bad_length(-1)) # several at once (times: the larger; None if one is None)
    cmd.inject(None)                                 # remove

A method, not an attribute: a message may have a field named "fault".

Where: after pack() (length, counter, checksum computed), before the channel's envelope and the adapter, so the
envelope (header) is still right and only the message is wrong. The message object keeps its values; the
MessageSent event carries the bytes that went out and the fault's name (traffic.csv: direction TX-FAULT,
note = the name). Works for comm.send and periodic sends. bench.reset() removes the faults of the test's messages
with the messages; a kept message keeps its fault until cmd.inject(None).
"""

__author__ = "İsmail Baysal"

import ctypes
import threading
from typing import Callable, Optional

from asl_testing.message.endian import byte_order
from asl_testing.message.fields import ChecksumType, LengthType

Change = Callable[[object, bytes], bytes]


class Fault:
    def __init__(self, name: str, change: Change, times: Optional[int] = 1, needs: tuple = ()):
        if times is not None and times < 1:
            raise ValueError("times: 1 or more, or None (until removed)")
        self.name = name
        self.changes: list[Change] = [change]
        self.needs = tuple(needs)               # field kinds the message must have (checked by inject)
        self.times = times                      # sends left; None: every send
        self.applied = 0                        # sends it changed
        self._lock = threading.Lock()

    def __add__(self, other: "Fault") -> "Fault":
        times = None if self.times is None or other.times is None else max(self.times, other.times)
        both = Fault(f"{self.name} + {other.name}", self.changes[0], times, self.needs + other.needs)
        both.changes = self.changes + other.changes
        return both

    def __repr__(self) -> str:
        return f"Fault({self.name}, times={self.times}, applied={self.applied})"

    def check(self, msg) -> None:
        """ValueError if the message lacks a field this fault changes (at inject, not in the TX thread)."""
        for kind in self.needs:
            if msg._find_field(kind) is None:
                raise ValueError(f"{self.name}: {type(msg).__name__} has no {kind.__name__} field")

    @property
    def used_up(self) -> bool:
        return self.times is not None and self.applied >= self.times

    def apply(self, msg, raw: bytes) -> bytes:
        """The bytes to send instead of raw (TX layer); counts the use."""
        with self._lock:
            if self.used_up:
                return raw
            self.applied += 1
        for change in self.changes:
            raw = change(msg, raw)
        return raw

    # ---------------------------------------------------------------- kinds

    @classmethod
    def bad_checksum(cls, times: Optional[int] = 1) -> "Fault":
        """Checksum bytes inverted (every bit), so the receiver must reject the packet."""
        def change(msg, raw):
            pos, size = _span(msg, raw, ChecksumType)
            return raw[:pos] + bytes(b ^ 0xFF for b in raw[pos:pos + size]) + raw[pos + size:]
        return cls("bad_checksum", change, times, (ChecksumType,))

    @classmethod
    def bad_length(cls, delta: int = 1, value: Optional[int] = None, times: Optional[int] = 1) -> "Fault":
        """Length field = the real value + delta (or value); the packet itself keeps its size."""
        def change(msg, raw):
            field = msg._find_field(LengthType)
            if field is None:
                raise ValueError(f"{type(msg).__name__} has no length field")
            pos, size = _span(msg, raw, LengthType)
            order = byte_order(type(field))
            old = int.from_bytes(raw[pos:pos + size], order)
            new = (value if value is not None else old + delta) % (1 << (8 * size))
            return raw[:pos] + new.to_bytes(size, order) + raw[pos + size:]
        return cls(f"bad_length({value if value is not None else f'{delta:+d}'})", change, times, (LengthType,))

    @classmethod
    def resize(cls, length: int, times: Optional[int] = 1) -> "Fault":
        """Packet cut to length bytes, or padded with zeros up to it."""
        if length < 0:
            raise ValueError("length: 0 or more")
        return cls(f"resize({length})", lambda msg, raw: raw[:length] + bytes(max(0, length - len(raw))), times)

    @classmethod
    def flip(cls, bit: int, times: Optional[int] = 1) -> "Fault":
        """One bit inverted: bit 0 is the lowest bit of byte 0, bit 8 the lowest of byte 1."""
        def change(msg, raw):
            index, mask = divmod(bit, 8)
            if index >= len(raw):
                raise ValueError(f"flip({bit}): the packet has {len(raw) * 8} bits")
            data = bytearray(raw)
            data[index] ^= 1 << mask
            return bytes(data)
        return cls(f"flip({bit})", change, times)

    @classmethod
    def corrupt(cls, offset: int, value: int = 0xFF, times: Optional[int] = 1) -> "Fault":
        """Byte at offset (negative: from the end) set to value."""
        def change(msg, raw):
            data = bytearray(raw)
            data[offset] = value & 0xFF
            return bytes(data)
        return cls(f"corrupt({offset}, 0x{value & 0xFF:02X})", change, times)

    @classmethod
    def extra(cls, data: bytes, times: Optional[int] = 1) -> "Fault":
        """Bytes added after the packet."""
        return cls(f"extra({len(data)} bytes)", lambda msg, raw: raw + bytes(data), times)

    @classmethod
    def raw(cls, data: bytes, times: Optional[int] = 1) -> "Fault":
        """These bytes instead of the packet."""
        return cls(f"raw({len(data)} bytes)", lambda msg, raw: bytes(data), times)


def apply_fault(msg, raw: bytes) -> tuple[bytes, Optional[str]]:
    """TX layer: (bytes to send, fault name or None); a used-up fault is removed from the message."""
    fault = msg.__dict__.get("_fault")
    if fault is None:
        return raw, None
    if fault.used_up:
        msg.__dict__.pop("_fault", None)
        return raw, None
    out = fault.apply(msg, raw)
    if fault.used_up and msg.__dict__.get("_fault") is fault:
        msg.__dict__.pop("_fault", None)
    return out, fault.name


def _span(msg, raw: bytes, kind: type) -> tuple[int, int]:
    """(position, size) of the field of that kind in the sent bytes (the checksum follows the body)."""
    field = msg._find_field(kind)
    if field is None:
        raise ValueError(f"{type(msg).__name__} has no {kind.__name__} field")
    offset, size = field.offset_in(msg), ctypes.sizeof(field)
    trailer = msg._trailer_offset()
    if offset >= trailer:                                   # in the trailer: after the body of this packet
        body = len(raw) - (ctypes.sizeof(msg) - trailer)
        offset = body + (offset - trailer)
    return offset, size
