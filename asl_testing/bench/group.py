"""RxGroup and TxGroup: values under common names, whatever messages a variant receives and sends them in.

    # lib/icd/signals.py: the names the tests use, written once
    class Status(RxGroup):
        mode: int
        temp: float
        serial: int

    class Command(TxGroup):
        mode_req: int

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

    signals.command.send(mode_req=4)                        # writes the value, sends every message of the group
    signals.command.start(mode_req=1)                       # periodically, at the period of each message
    signals.command.mode_req = 2                            # the next send has it (several together: set(a=1, b=2))
    signals.command.stop()
    signals.command.inject(Fault.bad_checksum())            # the next send of every message of the group goes out wrong

On a simulated desk, in a node: signals.status.play(mode=2, temp=60): the messages of the variant arrive with these.

What a test writes to a TxGroup or starts goes back at its end (asl_testing/bench/bench.py). A value that does not fit
its field is an error, it is not cut.

One rule for conditions: a condition is tried when one of the values it reads has just arrived, and every value it
reads must have arrived after the mark `after`. So the answer does not depend on how many messages carry the values.
rec.snapshot() has the last value of every name at that moment, also one that came before the mark: a value that must
be new belongs in the condition.

names: name -> where it is in the messages, written only if it differs:

    "op_state", "nav.speed"             a field, a field in a structure
    ["volt_lo", "volt_hi"]              arrays (or single values) one after the other, as one list
    Convert("temp_raw", read, write)    read(value) / write(value) of any of these
    (health, "temp")                    of this message object, if more than one message has the field

Arrays are read as lists. Nothing is stored here: the rx_history of the messages is read in arrival order, so a query
goes back as far as they do (_history of the message class, 64 packets).
The names are checked when the bench opens (asl_testing/bench/signals.py).
"""

__author__ = "İsmail Baysal"

import ctypes
import inspect
import threading
import time
from typing import Any, Callable, NamedTuple, Optional

from asl_testing.message import fault as faults
from asl_testing.message.base import BaseMessageStructure
from asl_testing.message.fields import FieldType
from asl_testing.message.history import Record, current_seq
from asl_testing.testing.rules import same_message

_ARGUMENTS = ("condition", "timeout", "after")          # of wait / first / where: not free for a name


class Convert:
    """A value in another scale: Convert("temp_raw", read=lambda v: v / 10, write=lambda v: round(v * 10)).
    An RxGroup needs read, a TxGroup write (and read, to look at the value again)."""

    def __init__(self, source, read: Optional[Callable[[Any], Any]] = None,
                 write: Optional[Callable[[Any], Any]] = None):
        self.source = source
        self.read = read
        self.write = write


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
            if source.read is None:
                raise AttributeError(f"{type(self._group).__name__}.{name}: its Convert has no read=")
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
        return _plain(_read_field(self._packets[index], path))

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


class Group:
    """What RxGroup and TxGroup share: the messages and the names."""
    _base: type                                         # RxGroup / TxGroup

    def __init__(self, *messages: BaseMessageStructure, names: Optional[dict] = None, missing=()):
        if not messages or not all(isinstance(m, BaseMessageStructure) for m in messages):
            raise TypeError(f"{type(self).__name__}: give its message objects first")
        if isinstance(missing, str):
            raise TypeError(f'{type(self).__name__}: missing is a list, missing=["{missing}"]')
        self._put("messages", messages)
        self._put("_names", dict(names or {}))
        self._put("_missing", tuple(missing))
        self._put("_bench", None)                       # given by the bench (Signals.attach)

    def _of_bench(self):
        if self._bench is None:
            raise RuntimeError(f"{type(self).__name__}: only a group of bench.signals can do this (bench open)")
        return self._bench

    def _put(self, name: str, value) -> None:
        """An attribute of the group itself (a plain assignment is a value of the messages)."""
        object.__setattr__(self, name, value)

    @classmethod
    def declared(cls) -> list[str]:
        """The names written in the class, also those this variant does not have."""
        return declared_names(cls, Group)

    def names(self) -> list[str]:
        """The names this variant has."""
        return [n for n in self.declared() if n not in self._missing]

    def snapshot(self) -> GroupValues:
        """The last values together (what a message object shows now)."""
        return GroupValues(self, {i: m.snapshot() for i, m in enumerate(self.messages)})

    def __getattr__(self, name: str):                   # only for a name that is not there
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.snapshot(), name)

    def __repr__(self) -> str:
        return repr(self.snapshot())

    # ---------------------------------------------------------------- the names

    def problems(self) -> list[str]:
        """What is wrong with the names, all of it; [] if every name is found (the bench asks when it opens)."""
        kind, declared, found = type(self).__name__, self.declared(), []
        for name in declared:
            if name in _ARGUMENTS or hasattr(self._base, name) or name in vars(self):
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
            why = self._wrong_direction(msg)
            if why:
                found.append(f"{kind}: {type(msg).__name__} {why}")
        for name in self.names():
            found += [f"{kind}.{name}: {why}" for why in self._wrong(self._names.get(name, name))]
        return found

    def _wrong(self, source) -> list[str]:
        if isinstance(source, Convert):
            need = "read" if self._base is RxGroup else "write"
            return ([] if getattr(source, need) else [f"Convert needs {need}="]) + self._wrong(source.source)
        if isinstance(source, list):
            return [why for one in source for why in self._wrong(one)]
        try:
            self._find(source)
        except ValueError as error:
            return [str(error)]
        return []

    def _wrong_direction(self, msg) -> str:
        raise NotImplementedError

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

    def _carriers(self, name: str) -> set[int]:
        """The numbers of the messages that carry a name."""
        def of(source) -> set[int]:
            if isinstance(source, Convert):
                return of(source.source)
            if isinstance(source, list):
                return {i for one in source for i in of(one)}
            return {self._find(source)[0]}
        return of(self._source(name))

    # ---------------------------------------------------------------- writing

    def _write(self, targets, values: dict) -> None:
        """Writes values into targets (the messages, or copies of them)."""
        writes = [w for name, value in values.items() for w in self._writes(self._source(name), value, name)]
        trial = {i: m.snapshot() for i, m in enumerate(targets)}
        for index, path, value, name in writes:         # on copies first: all of them fit, or nothing is written
            try:
                _write_field(trial[index], path, value)
            except (TypeError, ValueError, AttributeError) as error:
                raise ValueError(f"{type(self).__name__}.{name} = {values[name]!r}: {error}") from None
        for i, msg in enumerate(targets):
            mine = [(path, value) for index, path, value, _ in writes if index == i]
            if mine:
                with msg.locked_update():
                    for path, value in mine:
                        _write_field(msg, path, value)

    def _writes(self, source, value, name: str) -> list[tuple]:
        """The fields a value goes to: [(number of the message, path, value of the field, name)]."""
        if isinstance(source, Convert):
            if source.write is None:
                raise AttributeError(f"{type(self).__name__}.{name}: its Convert has no write=")
            return self._writes(source.source, source.write(value), name)
        if not isinstance(source, list):
            return [(*self._find(source), value, name)]
        sizes = [self._size(one) for one in source]
        total = sum(size or 1 for size in sizes)
        if not isinstance(value, (list, tuple)) or len(value) != total:
            raise ValueError(f"{type(self).__name__}.{name} = {value!r}: a list of {total} values expected")
        found, at = [], 0
        for one, size in zip(source, sizes):
            found += self._writes(one, value[at] if size is None else list(value[at:at + size]), name)
            at += size or 1
        return found

    def _size(self, source) -> Optional[int]:
        """Number of values of a source in a list; None: a single value."""
        if isinstance(source, Convert):
            return self._size(source.source)
        if isinstance(source, list):
            return sum(self._size(one) or 1 for one in source)
        index, path = self._find(source)
        value = _plain(_read_field(self.messages[index], path))
        return len(value) if isinstance(value, list) else None

    # ---------------------------------------------------------------- the scopes of the bench

    def values_now(self) -> list[bytes]:
        """The messages as they are: a scope of the bench keeps them ..."""
        return [bytes(m) for m in self._written()]

    def put_back(self, saved: list[bytes]) -> None:
        """... and writes them back at its end; counters and checksums go on."""
        for msg, image in zip(self._written(), saved):
            with msg.locked_update():
                now = bytearray(image)
                for _, name in msg._special:
                    field = getattr(type(msg), name)
                    now[field.offset:field.offset + field.size] = bytes(msg)[field.offset:field.offset + field.size]
                memoryview(msg).cast("B")[:] = bytes(now)

    def _written(self) -> list:
        """The objects a test writes to."""
        return list(self.messages)


class RxGroup(Group):
    """Values received from the device."""

    def __init__(self, *messages: BaseMessageStructure, names: Optional[dict] = None, missing=()):
        super().__init__(*messages, names=names, missing=missing)
        self._put("history", GroupHistory(self))
        self._put("_played", [])                        # what play() sends: copies of the messages (join)
        self._put("_play_lock", threading.RLock())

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

    def play(self, **values) -> None:
        """Simulation: every message of the group arrives with these values, as if the device had sent it (a node on a
        simulated desk). A name that is not given keeps its last played value (at first: the default of the message);
        one this variant does not have is left out."""
        bench = self._of_bench()
        for name in values:
            if name not in self.declared():
                self._source(name)                      # a typing mistake: an error on every variant
        with self._play_lock:
            self._write(self._played, {n: v for n, v in values.items() if n not in self._missing})
            for msg in self._played:
                play_message(bench, msg)

    def _written(self) -> list:
        return self._played

    def put_back(self, saved: list[bytes]) -> None:
        with self._play_lock:
            super().put_back(saved)

    def __setattr__(self, name: str, value) -> None:
        raise AttributeError(f"{type(self).__name__}.{name}: received values are read only")

    def _wrong_direction(self, msg) -> str:
        return "is not received (no RX direction)" if msg.rx_history is None else ""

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


RxGroup._base = RxGroup


class TxGroup(Group):
    """Values sent to the device. The messages of the group go out together, in the order they are given."""

    def set(self, **values) -> None:
        """Writes values without sending. A value that does not fit writes nothing; the values of one message are
        written together, also while it is sent periodically."""
        self._write(self.messages, values)

    def send(self, **values) -> bool:
        """set(**values), then sends every message of the group once; False at the first that could not be sent."""
        comm = self._bench_comm()
        self.set(**values)
        return all(comm.send(msg) for msg in self.messages)

    def start(self, **values) -> None:
        """set(**values), then sends the messages periodically, each at its own period (tx=Timing(0.1) of the message,
        _timing of its class), until stop() or the end of the test."""
        comm = self._bench_comm()
        once = [type(m).__name__ for m in self.messages if not m.tx_state.timing.is_periodic]
        if once:
            raise ValueError(f"{type(self).__name__}.start(): {', '.join(once)} has no period (tx=Timing(0.1))")
        self.set(**values)
        for msg in self.messages:
            comm.start(msg)

    def stop(self) -> None:
        """Stops the periodic sends of the group."""
        comm = self._bench_comm()
        for msg in self.messages:
            comm.stop(msg)

    def inject(self, fault: Optional[faults.Fault], times: Optional[int] = 1) -> None:
        """The next send(s) of every message of the group go out with this Fault (msg.inject); None removes it.
        One message of it: signals.command.messages[0].inject(...)."""
        if fault is not None:
            for msg in self.messages:                   # all of them can have it, or none gets it
                faults.check(msg, fault, times)
        for msg in self.messages:
            msg.inject(fault, times)

    def __setattr__(self, name: str, value) -> None:
        self.set(**{name: value})

    def _bench_comm(self):
        return self._of_bench().comm

    def _wrong_direction(self, msg) -> str:
        return "is not sent (no TX direction)" if msg.tx_state is None else ""


TxGroup._base = TxGroup


class GroupHistory:
    """group.history: questions about the packets received so far (after: a mark; default: all that are kept).
    rec.history(group) of an @after_event record: the same questions about the packets of its window."""

    def __init__(self, group: RxGroup, histories: Optional[list] = None):
        self._group = group
        self._histories = histories                     # one per message; None: their live rx_history

    def _scan(self, after: int) -> "_Scan":
        return _Scan(self._group, after, self._histories)

    def first(self, condition: Optional[Callable] = None, *, after: int = 0, **values) -> Optional[GroupRecord]:
        """The first time the values were these / the condition held; None: never."""
        test = self._group._condition(condition, values)
        return next(self._scan(after).matches(test), None)

    def where(self, condition: Optional[Callable] = None, *, after: int = 0, **values) -> list[GroupRecord]:
        """Every packet at which the values were these / the condition held, oldest first."""
        return list(self._scan(after).matches(self._group._condition(condition, values)))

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
        list(self._scan(after).matches(differs))
        return found


class _Scan:
    """Goes once over the packets of a group after a mark, in arrival order; again: only over the new ones."""

    def __init__(self, group: RxGroup, after: int, histories: Optional[list] = None):
        self.group = group
        self.histories = histories or [msg.rx_history for msg in group.messages]
        self.done = [after] * len(group.messages)       # per message: two channels are read by two threads
        self.fresh: dict[int, Any] = {}                 # the last packet of each message after the mark
        self.known: dict[int, Any] = {}                 # the last one at all
        for i, history in enumerate(self.histories):
            before = history.since(0, until=after)
            if before:
                self.known[i] = before[-1].snapshot()

    def matches(self, test: Callable[[GroupValues], bool]):
        new: list[tuple[int, int, Record]] = []
        for i, history in enumerate(self.histories):
            records = history.since(self.done[i])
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


class Arrivals:
    """Packets of a signal as arrivals: "status" has arrived when every message of the group has come since the last
    arrival, "status.mode" when the message(s) carrying mode have. So a handler or a rule sees the same number of
    arrivals on every variant. whole=False: at any message of the group."""

    def __init__(self, target, name: Optional[str] = None, whole: bool = True):
        self.target = target
        self.messages = target.messages if isinstance(target, Group) else (target,)
        self.need = target._carriers(name) if name else set(range(len(self.messages)))
        self.whole = whole
        self.known: dict[int, Any] = {}
        self.new: set[int] = set()

    def start(self) -> None:
        """Counts from now on (the values are kept)."""
        self.new = set()

    def see(self, event) -> Optional[Any]:
        """The values, if the packet of this event completes an arrival; None: it does not (or is another message)."""
        msg = getattr(event, "message", None)
        index = next((i for i, m in enumerate(self.messages) if same_message(msg, m)), None)
        if index is None:
            return None
        self.known[index] = event.snapshot()
        if index not in self.need:
            return None
        self.new.add(index)
        if self.whole and self.new != self.need:
            return None
        self.new = set()
        return GroupValues(self.target, dict(self.known)) if isinstance(self.target, Group) else self.known[0]


def play_message(bench, msg) -> None:
    """msg arrives as if the device had sent it: the adapter of its channel needs inject() (a simulated desk)."""
    channel = msg.channel
    adapter = bench.adapters.adapter_of(channel)
    if not hasattr(adapter, "inject"):
        raise TypeError(f"play() needs an adapter with inject() on {channel} (a simulated desk), "
                        f"not {type(adapter).__name__}")
    adapter.inject(channel, channel.framing.envelope.on_send(msg.pack()))


def join(bench, groups: list) -> None:
    """The groups belong to this bench from now on. What play() sends is one copy per message, also if two groups have
    values in the same message: playing one keeps the values of the other."""
    lock, copies = threading.RLock(), {}
    for group in groups:
        group._put("_bench", bench)
        if isinstance(group, RxGroup):
            group._put("_play_lock", lock)
            group._put("_played", [copies.setdefault(id(m), _unregistered_copy(m)) for m in group.messages])


def _unregistered_copy(msg):
    """A copy that can be packed (channel, states and own attributes too) but receives nothing."""
    copy = msg.snapshot()
    copy.__dict__.update(msg.__dict__)
    return copy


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


def _read_field(msg, path: str):
    for part in path.split("."):
        msg = getattr(msg, part)
    return msg


def _write_field(msg, path: str, value) -> None:
    """Writes one field; ValueError if the value does not fit (ctypes would cut 300 to 44 in a byte). A whole float is
    written to an integer field too (80.0 as 80), so the scale of another variant does not matter."""
    *way, last = path.split(".")
    owner = _read_field(msg, ".".join(way)) if way else msg
    field = getattr(owner, last)
    if isinstance(field, FieldType) and not isinstance(value, FieldType):
        field.val = value
    elif isinstance(field, ctypes.Array):
        if not isinstance(value, (list, tuple)) or len(value) != len(field):
            raise ValueError(f"a list of {len(field)} values expected")
        field[:] = [_whole(v, old) for v, old in zip(value, field)]
    else:
        setattr(owner, last, _whole(value, field))
    now = _plain(getattr(owner, last))
    for wrote, reads in (zip(value, now) if isinstance(now, list) else [(value, now)]):
        if isinstance(wrote, int) and isinstance(reads, int) and wrote != reads:
            raise ValueError(f"{wrote} does not fit in {type(msg).__name__}.{path} (it would become {reads})")


def _whole(value, old):
    return int(value) if isinstance(value, float) and value.is_integer() and isinstance(old, int) else value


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
