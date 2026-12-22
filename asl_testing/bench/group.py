"""RxGroup: received values under common names, whatever messages a variant sends them in.

    # lib/icd/signals.py: the names the tests use, written once
    class Status(RxGroup):
        mode: int
        temp: float
        serial: int

    # lib/icd/variant_a/__init__.py, in build(): the fields have the same names, nothing to map
    self.status = Status(status_a(DEV, TEST, 0x50))

    # lib/icd/variant_b/__init__.py, in build(): two messages; only the differences are written
    self.status = Status(status_b(DEV, TEST, 0x60), health_b(DEV, TEST, 0x61),
                         names={"mode": "op_state",                                 # another name
                                "temp": Convert("temp_raw", lambda v: v / 10)},     # another scale
                         missing=["serial"])                                        # this variant has none

In a test, the same on every variant:

    signals.status.mode                                     # the last value (like status.mode of a message)
    rec = signals.status.wait(mode=4, timeout=1.0, after=mark)          # None: did not come
    rec = signals.status.wait(lambda s: s.temp > 50, timeout=1.0)       # after: default from now on
    signals.status.history.first(mode=1, after=bench.test_mark)         # when was mode 1 for the first time
    signals.status.history.where(mode=2)                    # every one, oldest first
    signals.status.history.changes("mode")                  # [0, 1, 2]
    rec.seq, rec.timestamp, rec.host_time, rec.snapshot().temp

One rule for conditions: a condition is tried when one of the values it reads has just arrived, and every value it
reads must have arrived after the mark `after`. So the answer does not depend on how many messages carry the values.
rec.snapshot() has the last value of every name at that moment, also one that came before the mark: a value that must
be new belongs in the condition.

names: name -> where it is in the messages, written only if it differs:

    "op_state", "nav.speed"             a field, a field in a structure
    ["volt_lo", "volt_hi"]              arrays (or single values) one after the other, as one list
    Convert("temp_raw", read)           read(value) of any of these
    (health, "temp")                    of this message object, if more than one message has the field

Arrays are read as lists. Nothing is stored here: the rx_history of the messages is read in arrival order, so a query
goes back as far as they do (_history of the message class, 64 packets).
The names are checked when the bench opens (asl_testing/bench/signals.py).
"""

__author__ = "İsmail Baysal"

import ctypes
import inspect
import time
from typing import Any, Callable, NamedTuple, Optional

from asl_testing.message.base import BaseMessageStructure
from asl_testing.message.fields import FieldType
from asl_testing.message.history import Record, current_seq

_ARGUMENTS = ("condition", "timeout", "after")          # of wait / first / where: not free for a name


class Convert:
    """A value read through a function: Convert("temp_raw", lambda v: v / 10)."""

    def __init__(self, source, read: Callable[[Any], Any]):
        self.source = source
        self.read = read


class _NotYet(LookupError):
    """A value whose message has not arrived (after the mark)."""


class GroupValues:
    """The values of a group at one moment, as attributes."""

    def __init__(self, group: "RxGroup", packets: dict):
        self._group = group
        self._packets = packets                         # number of the message -> its values
        self._used: set[int] = set()                    # the messages read so far

    def __getattr__(self, name: str):                   # only for a name that is not there
        if name.startswith("_"):
            raise AttributeError(name)
        return self._read(self._group._source(name), name)

    def _read(self, source, name: str):
        if isinstance(source, Convert):
            return source.read(self._read(source.source, name))
        if isinstance(source, list):
            joined: list = []
            for one in source:
                value = self._read(one, name)
                joined.extend(value if isinstance(value, list) else [value])
            return joined
        index, path = self._group._find(source)
        self._used.add(index)
        if index not in self._packets:
            raise _NotYet(f"{type(self._group).__name__}.{name}: {type(self._group.messages[index]).__name__} "
                          f"has not been received")
        value = self._packets[index]
        for part in path.split("."):
            value = getattr(value, part)
        return _plain(value)

    def __repr__(self) -> str:
        found = []
        for name in self._group.names():
            try:
                found.append(f"{name}={getattr(self, name)!r}")
            except _NotYet:
                found.append(f"{name}=-")
        return f"{type(self._group).__name__}({', '.join(found)})"


class GroupRecord(NamedTuple):
    """A packet that met a condition, with the values of the group at that moment."""
    seq: int                                            # arrival order over all messages
    timestamp: Optional[float]                          # device / UTS time in seconds
    host_time: float                                    # time.time()
    values: GroupValues

    def snapshot(self) -> GroupValues:
        """The values, like Record.snapshot() of a message."""
        return self.values


class RxGroup:
    def __init__(self, *messages: BaseMessageStructure, names: Optional[dict] = None, missing=()):
        if not messages or not all(isinstance(m, BaseMessageStructure) for m in messages):
            raise TypeError(f"{type(self).__name__}: give its message objects first")
        if isinstance(missing, str):
            raise TypeError(f'{type(self).__name__}: missing is a list, missing=["{missing}"]')
        put = super().__setattr__
        put("messages", messages)
        put("history", GroupHistory(self))
        put("_names", dict(names or {}))
        put("_missing", tuple(missing))

    @classmethod
    def declared(cls) -> list[str]:
        """The names written in the class, also those this variant does not have."""
        return declared_names(cls, RxGroup)

    def names(self) -> list[str]:
        """The names this variant has."""
        return [n for n in self.declared() if n not in self._missing]

    def snapshot(self) -> GroupValues:
        """The last values together (what a message object shows now)."""
        return GroupValues(self, {i: m.snapshot() for i, m in enumerate(self.messages)})

    def wait(self, condition: Optional[Callable] = None, *, timeout: float = 1.0, after: Optional[int] = None,
             **values) -> Optional[GroupRecord]:
        """Waits until the values are these (mode=4) and / or condition(values) holds; its record, None on timeout.
        after: a mark (bench.mark()); default: from now on."""
        after = current_seq() if after is None else after
        test = self._condition(condition, values)
        scan = _Scan(self, after)
        end = time.monotonic() + timeout
        while True:
            last_look = time.monotonic() >= end
            for record in scan.matches(test):
                return record
            if last_look:
                return None
            time.sleep(0.005)

    def __getattr__(self, name: str):                   # only for a name that is not there
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.snapshot(), name)

    def __setattr__(self, name: str, value) -> None:
        raise AttributeError(f"{type(self).__name__}.{name}: received values are read only")

    def __repr__(self) -> str:
        return repr(self.snapshot())

    # ---------------------------------------------------------------- the names

    def problems(self) -> list[str]:
        """What is wrong with the names, all of it; [] if every name is found (the bench asks when it opens)."""
        kind, declared, found = type(self).__name__, self.declared(), []
        for name in declared:
            if name in _ARGUMENTS or hasattr(RxGroup, name) or name in vars(self):
                found.append(f"{kind}.{name}: the name is taken, choose another")
            elif hasattr(type(self), name):
                found.append(f"{kind}.{name}: write only the type, without a value ({name}: int)")
        for name in [*self._names, *self._missing]:
            if name not in declared:
                found.append(f"{kind}.{name}: not a name of the class ({', '.join(declared) or 'none'})")
        for name in self._missing:
            if name in self._names:
                found.append(f"{kind}.{name}: both in names and in missing")
        for msg in self.messages:
            if msg.rx_history is None:
                found.append(f"{kind}: {type(msg).__name__} is not received (no RX direction)")
        for name in self.names():
            found += [f"{kind}.{name}: {why}" for why in self._wrong(self._names.get(name, name))]
        return found

    def _wrong(self, source) -> list[str]:
        if isinstance(source, Convert):
            return self._wrong(source.source)
        if isinstance(source, list):
            return [why for one in source for why in self._wrong(one)]
        try:
            self._find(source)
        except ValueError as error:
            return [str(error)]
        return []

    def _source(self, name: str):
        if name in self._missing:
            raise AttributeError(f"{type(self).__name__}.{name}: this variant does not have it; mark the test "
                                 f'@variant(has="<signal>.{name}")')
        declared = self.declared()
        if name not in declared:
            raise AttributeError(f"{type(self).__name__} has no {name!r} (names: {', '.join(declared)})")
        return self._names.get(name, name)

    def _find(self, source) -> tuple[int, str]:
        """(number of the message, path of the field) of "field", "struct.field" or (message, "field")."""
        if isinstance(source, tuple) and len(source) == 2 and isinstance(source[1], str):
            where = [i for i, m in enumerate(self.messages) if m is source[0]]
            if not where:
                raise ValueError(f"{source[1]!r}: its message is not one of the group")
            path = source[1]
        elif isinstance(source, str):
            where, path = list(range(len(self.messages))), source
        else:
            raise ValueError(f"{source!r}: a field name, a list, Convert(...) or (message, field) expected")
        having = [i for i in where if _has_field(type(self.messages[i]), path)]
        if len(having) == 1:
            return having[0], path
        kinds = ", ".join(type(self.messages[i]).__name__ for i in (having or where))
        if not having:
            raise ValueError(f"no field {path!r} in {kinds} (names= if it is called otherwise, missing= if this "
                             f"variant does not have it)")
        raise ValueError(f"field {path!r} is in more than one message ({kinds}): write (message, {path!r})")

    # ---------------------------------------------------------------- conditions

    def _condition(self, condition: Optional[Callable], values: dict) -> Callable[[GroupValues], bool]:
        if condition is None and not values:
            raise TypeError("give a condition: mode=4 or lambda s: s.mode == 4")
        for name in values:
            self._source(name)                          # a wrong name: at once, not a timeout
        wanted = {n: list(v) if isinstance(v, tuple) else v for n, v in values.items()}

        def test(now: GroupValues) -> bool:
            return (all(getattr(now, n) == v for n, v in wanted.items())
                    and (condition is None or bool(condition(now))))
        return test


class GroupHistory:
    """group.history: questions about the packets received so far (after: a mark; default: all that are kept)."""

    def __init__(self, group: RxGroup):
        self._group = group

    def first(self, condition: Optional[Callable] = None, *, after: int = 0, **values) -> Optional[GroupRecord]:
        """The first time the values were these / the condition held; None: never."""
        test = self._group._condition(condition, values)
        return next(_Scan(self._group, after).matches(test), None)

    def where(self, condition: Optional[Callable] = None, *, after: int = 0, **values) -> list[GroupRecord]:
        """Every packet at which the values were these / the condition held, oldest first."""
        return list(_Scan(self._group, after).matches(self._group._condition(condition, values)))

    def changes(self, name: str, *, after: int = 0) -> list:
        """The values name had, one after the other, without repeats: [0, 1, 2]."""
        self._group._source(name)
        found: list = []

        def differs(now: GroupValues) -> bool:
            value = getattr(now, name)
            if found and found[-1] == value:
                return False
            found.append(value)
            return True
        list(_Scan(self._group, after).matches(differs))
        return found


class _Scan:
    """Goes once over the packets of a group after a mark, in arrival order; again: only over the new ones."""

    def __init__(self, group: RxGroup, after: int):
        self.group = group
        self.done = [after] * len(group.messages)       # per message: two channels are read by two threads
        self.fresh: dict[int, Any] = {}                 # the last packet of each message after the mark
        self.known: dict[int, Any] = {}                 # the last one at all
        for i, msg in enumerate(group.messages):
            before = msg.rx_history.since(0, until=after)
            if before:
                self.known[i] = before[-1].snapshot()

    def matches(self, test: Callable[[GroupValues], bool]):
        new: list[tuple[int, int, Record]] = []
        for i, msg in enumerate(self.group.messages):
            records = msg.rx_history.since(self.done[i])
            if records:
                self.done[i] = records[-1].seq
                new += [(r.seq, i, r) for r in records]
        for seq, i, record in sorted(new, key=lambda item: item[0]):
            self.fresh[i] = self.known[i] = record.snapshot()
            now = GroupValues(self.group, self.fresh)
            try:
                held = test(now)
            except _NotYet:                             # a value it reads did not arrive after the mark yet
                continue
            if held and i in now._used:
                yield GroupRecord(seq, record.timestamp, record.host_time, GroupValues(self.group, dict(self.known)))


def declared_names(cls: type, base: type) -> list[str]:
    """The names annotated in cls and its parents below base (mode: int), in the order they are written."""
    names: dict[str, None] = {}
    for klass in reversed(cls.__mro__):
        if issubclass(klass, base) and klass is not base:
            names.update(dict.fromkeys(n for n in inspect.get_annotations(klass) if not n.startswith("_")))
    return list(names)


def _has_field(cls: type, path: str) -> bool:
    for part in path.split("."):
        fields = {f[0]: f[1] for k in reversed(cls.__mro__) for f in k.__dict__.get("_fields_", ())}
        if part not in fields:
            return False
        cls = fields[part]
    return True


def _plain(value):
    """An array as a list, a special field (counter, text ...) as its value."""
    if isinstance(value, ctypes.Array):
        return [_plain(v) for v in value]
    if isinstance(value, FieldType):
        try:
            return value.val
        except AttributeError:                          # a type without a single value (only bit fields)
            return value
    return value
