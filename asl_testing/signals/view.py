"""Signals at run time: bench.signals.<group>.

    sig = bench.signals                                  # the variant the station selects
    sig.command.set(command=2)                           # writes the parts that changed and sends them
    rec = sig.status.wait(mode=2, timeout=5)             # first record with mode == 2 from now on
    sig.status.history.first(mode=1)                     # first record of the test with mode == 1
    rec.value.nav.speed, rec.source("nav"), rec.age("nav")

An input group keeps a model image per record (MessageHistory); its parts are copied into it in the RX thread
(byte slices compiled once). An output group keeps one model object and writes it into its messages.
"""

__author__ = "İsmail Baysal"

import ctypes
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from asl_testing.testing import trace
from asl_testing.message.history import MessageHistory, Record, next_seq
from asl_testing.message.timing import Direction, Timing
from asl_testing.signals.mapping import Interface, Key, Last, Plan, Window
from asl_testing.signals.model import NotInVariant, SignalsError, assign, get, parse, put, show

_log = logging.getLogger(__name__)


# ---------------------------------------------------------------- records

@dataclass(frozen=True)
class SignalRecord(Record):
    """One model image of an input group, with where its fields came from."""
    times: tuple = ()                   # time of every part in this image (None: not received yet)
    sources: tuple = ()                 # names of the parts
    complete: bool = True               # every part present (and from the same group of a sync)
    owner: Any = field(default=None, compare=False, repr=False)

    def snapshot(self):
        value = self.cls.from_buffer_copy(self.image)
        return _Guard(value, self.owner.absent) if self.owner is not None and self.owner.absent else value

    @property
    def value(self):
        """The model of this record (a copy)."""
        return self.snapshot()

    def source(self, path: str):
        """Name of the part that gave the path (a tuple when several parts give it)."""
        names = tuple(self.sources[i] for i in self.owner.plan.parts_of(path))
        return names[0] if len(names) == 1 else names

    def time(self, path: str) -> Optional[float]:
        """Time of the (oldest) part that gave the path; None if it has not come."""
        times = [self.times[i] for i in self.owner.plan.parts_of(path)]
        return None if not times or None in times else min(times)

    def age(self, path: str) -> Optional[float]:
        """How much older the path is than this record (seconds); 0 for the part that made the record."""
        t = self.time(path)
        return None if t is None or self.timestamp is None else self.timestamp - t


class _Guard:
    """The model with absent paths: reading one raises NotInVariant."""

    def __init__(self, obj, absent: list, prefix: tuple = ()):
        object.__setattr__(self, "_obj", obj)
        object.__setattr__(self, "_absent", absent)
        object.__setattr__(self, "_prefix", prefix)

    def __getattr__(self, name):
        path = self._prefix + (name,)
        if any(path[:len(a)] == a for a in self._absent):
            raise NotInVariant(f"{show(path)} is not in this variant")
        value = getattr(self._obj, name)
        if isinstance(value, ctypes.Structure) and any(len(a) > len(path) and a[:len(path)] == path
                                                       for a in self._absent):
            return _Guard(value, self._absent, path)
        return value

    def __setattr__(self, name, value):
        setattr(self._obj, name, value)

    def __repr__(self) -> str:
        return f"<{type(self._obj).__name__} (absent: {', '.join(show(a) for a in self._absent)})>"


class SignalHistory(MessageHistory):
    """MessageHistory of a group, with questions on the test's records (since="test", "now" or a mark)."""

    def __init__(self, capacity: int, name: str):
        super().__init__(capacity, name)
        self.test_mark = 0

    def _after(self, since) -> int:
        if since == "test":
            return self.test_mark
        if since == "now":
            return self.mark()
        if since in (None, "all"):
            return 0
        return int(since)

    def where(self, pred: Optional[Callable] = None, since="test", **fields) -> list:
        """Records (oldest first) whose model satisfies pred / fields (mode=2, **{"nav.speed": 0})."""
        test = predicate(pred, fields)
        return [r for r in self.since(self._after(since)) if test(r.snapshot())]

    def first(self, pred: Optional[Callable] = None, since="test", **fields):
        """First such record, or None."""
        test = predicate(pred, fields)
        for r in self.since(self._after(since)):
            if test(r.snapshot()):
                return r
        return None

    def changes(self, path: str, since="test") -> list[tuple]:
        """(time, old, new) for every change of the path; the first record gives (time, None, value)."""
        tokens, out, last = parse(path), [], _NOTHING
        for r in self.since(self._after(since)):
            v = _plain(get(r.snapshot(), tokens))
            if v != last:
                out.append((r.timestamp, None if last is _NOTHING else last, v))
                last = v
        return out

    def values(self, path: str, since="test") -> list:
        """Values of the path, record by record."""
        tokens = parse(path)
        return [_plain(get(r.snapshot(), tokens)) for r in self.since(self._after(since))]


_NOTHING = object()


def _plain(v):
    if isinstance(v, ctypes.Array):
        return list(v)
    if isinstance(v, ctypes.Structure):
        return bytes(v)
    return v


def predicate(pred: Optional[Callable], fields: dict) -> Callable:
    """pred and field conditions together; a field value may be a function (temps=lambda t: max(t) < 80)."""
    checks = [(parse(k), v) for k, v in fields.items()]

    def test(model) -> bool:
        for tokens, want in checks:
            got = _plain(get(model, tokens))
            if callable(want):
                if not want(got):
                    return False
            elif got != want:
                return False
        return pred(model) if pred is not None else True
    return test


def _describe(pred, fields) -> str:
    parts = [f"{k}={v!r}" for k, v in fields.items() if not callable(v)]
    parts += [f"{k}=<fn>" for k, v in fields.items() if callable(v)]
    if pred is not None:
        parts.append(getattr(pred, "__name__", "pred"))
    return ", ".join(parts) or "any"


# ---------------------------------------------------------------- input group

class InView:
    """An input group: bench.signals.status."""

    def __init__(self, name: str, plan: Plan, signals: "Signals"):
        self.name, self.plan, self._signals = name, plan, signals
        self.side = plan.side
        self.model = plan.model
        self.absent = plan.absent_tokens()
        self.history = SignalHistory(self.side.history, f"signals.{name}")
        self._lock = threading.Lock()
        self._partial = bytearray(plan.size)                # every part at once (sync="latest" records this)
        self._partial_obj = self.model.from_buffer(self._partial)
        self._partial_times = [None] * len(plan.parts)
        self._current = bytearray(plan.size)                # the last complete group (other syncs)
        self._current_obj = self.model.from_buffer(self._current)
        self._current_times = [None] * len(plan.parts)
        self._pending: dict = {}                            # sync: group key -> {part index: (image, time, obj)}
        self._order: list = []                              # keys in arrival order
        self._listeners: list = []
        self._test_listeners: list = []
        self.sources = tuple(p.cls.__name__ for p in plan.parts)
        self.messages = []
        for i, part in enumerate(plan.parts):
            msg = part.cls(direction=Direction.RX)
            msg.on_receive(lambda m, i=i: self._on_part(i, m))
            self.messages.append(msg)

    # -------------------------------------------------------------- reading

    @property
    def value(self):
        """The model of the last record (a copy), or None."""
        rec = self.history.last()
        return rec.snapshot() if rec is not None else None

    @property
    def partial(self):
        """The model as the parts update it, one by one (a copy); with sync="latest" the same as value."""
        with self._lock:
            obj = self.model.from_buffer_copy(self._partial)
        return _Guard(obj, self.absent) if self.absent else obj

    def mark(self) -> int:
        return self.history.mark()

    def wait(self, pred: Optional[Callable] = None, timeout: float = 1.0, since="now", **fields):
        """First record after since ("now", "test" or a mark) whose model satisfies pred / fields; None on
        timeout. since="test" also finds one that came earlier in the test."""
        test = predicate(pred, fields)
        rec = self.history.wait_for(test, self.history._after(since), timeout)
        trace.note(f"signals.{self.name}.wait({_describe(pred, fields)}): "
                   f"{'found' if rec is not None else f'none in {timeout} s'}")
        return rec

    def on_update(self, fn: Callable) -> Callable:
        """fn(record) after every new record (RX thread). Added in a test: removed when the test ends."""
        (self._test_listeners if self._signals.in_test else self._listeners).append(fn)
        return fn

    def message(self, cls: type):
        """The bench's object of one part (raw message): its rx_history, has_new ..."""
        for m in self.messages:
            if type(m) is cls:
                return m
        raise KeyError(f"{cls.__name__} is not a part of signals.{self.name}")

    # -------------------------------------------------------------- RX thread

    def _on_part(self, i: int, msg) -> None:
        part = self.plan.parts[i]
        image = msg._last_rx_image
        t = msg.rx_timestamp if msg.rx_timestamp is not None else time.time()
        sync = self.side.sync
        with self._lock:
            part.to_model(image, msg, self._partial_obj, memoryview(self._partial))
            self._partial_times[i] = t
            if sync == "latest":
                done = all(x is not None for x in self._partial_times)
                rec = self._record(bytes(self._partial), t, tuple(self._partial_times), done)
                records = [rec]
            else:
                records = [self._emit(group, ok) for group, ok in self._collect(i, image, t, msg)]
        for rec in records:
            if rec is None:
                continue
            for fn in self._listeners + self._test_listeners:
                try:
                    fn(rec)
                except Exception:
                    _log.exception("signals.%s: on_update listener failed", self.name)

    def _record(self, image: bytes, t, times, complete) -> SignalRecord:
        rec = SignalRecord(next_seq(), t, time.time(), image, self.model, times, self.sources, complete, self)
        self.history.push(rec)
        return rec

    def _collect(self, i: int, image: bytes, t: float, msg) -> list:
        """Groups that are finished by this part: [(group, complete)]."""
        sync, n = self.side.sync, len(self.plan.parts)
        obj = type(msg).from_buffer_copy(image) if self.plan.parts[i].values else None
        out = []
        if isinstance(sync, Key):
            key = get(msg, self.plan.parts[i].key)
            group = self._pending.get(key)
            if group is None:
                group = self._pending[key] = {}
                self._order.append(key)
            group[i] = (image, t, obj)
            if len(group) == n:
                for older in self._order[:self._order.index(key)]:
                    out.append((self._pending.pop(older), False))
                self._order = self._order[self._order.index(key) + 1:]
                out.append((self._pending.pop(key), True))
            elif len(self._order) > 8:                      # a key that never completes
                out.append((self._pending.pop(self._order.pop(0)), False))
        elif isinstance(sync, Window):
            group = self._pending.get("open")
            if group is not None:
                start = min(v[1] for v in group.values())
                if i in group or t - start > sync.seconds:
                    out.append((self._pending.pop("open"), False))
                    group = None
            if group is None:
                group = self._pending["open"] = {}
            group[i] = (image, t, obj)
            if len(group) == n:
                out.append((self._pending.pop("open"), True))
        elif isinstance(sync, Last):
            group = self._pending.setdefault("open", {})
            group[i] = (image, t, obj)
            if self.plan.parts[i].cls is sync.message:
                out.append((self._pending.pop("open"), len(group) == n))
        return out

    def _emit(self, group: dict, complete: bool):
        if not complete:
            missing = [self.sources[i] for i in range(len(self.sources)) if i not in group]
            _log.warning("signals.%s: incomplete group (missing %s)%s", self.name, ", ".join(missing),
                         ", dropped" if self.side.sync.incomplete == "drop" else "")
            if self.side.sync.incomplete == "drop":
                return None
        buf = memoryview(self._current)
        for i, (image, t, obj) in group.items():
            self.plan.parts[i].to_model(image, obj, self._current_obj, buf)
            self._current_times[i] = t
        t = max(v[1] for v in group.values())
        return self._record(bytes(self._current), t, tuple(self._current_times), complete)

    # -------------------------------------------------------------- test window

    def begin_test(self) -> None:
        self.history.test_mark = self.history.mark()

    def end_test(self) -> None:
        self._test_listeners.clear()

    def reset(self) -> None:
        """A new test: listeners of the last one go; groups it left half-finished are forgotten."""
        self._test_listeners.clear()
        with self._lock:
            self._pending.clear()
            self._order.clear()


# ---------------------------------------------------------------- output group

class OutView:
    """An output group: bench.signals.command."""

    def __init__(self, name: str, plan: Plan, signals: "Signals"):
        self.name, self.plan, self._signals = name, plan, signals
        self.side = plan.side
        self.model = plan.model
        self._buf = bytearray(plan.size)
        self._obj = self.model.from_buffer(self._buf)
        self._key = 0
        self._periodic = False
        self._started_in_test = False
        self._initial = bytes(self._buf)
        self._test_start = bytes(self._buf)
        self.messages = [part.cls(direction=Direction.TX) for part in plan.parts]
        if self.side.key and self.messages:
            self.messages[0].on_send(self._next_key_periodic)

    @property
    def value(self):
        """The model as it is now (a copy)."""
        return self.model.from_buffer_copy(self._buf)

    def message(self, cls: type):
        for m in self.messages:
            if type(m) is cls:
                return m
        raise KeyError(f"{cls.__name__} is not a part of signals.{self.name}")

    def set(self, send: bool = True, **fields) -> bool:
        """Changes the model (nav_ref={"lat": 1} or **{"nav_ref.lat": 1}), writes the parts that changed (or all,
        send="all" in To) and sends them in order; send=False only writes (a periodic send takes them)."""
        before = bytes(self._buf)
        for path, value in fields.items():
            tokens = parse(path)
            for a in self.plan.absent_tokens():
                if tokens[:len(a)] == list(a) or list(a[:len(tokens)]) == tokens:
                    raise NotInVariant(f"signals.{self.name}.{path} is not in variant {self._signals.variant}")
            put(self._obj, tokens, value)
        changed = {i for i, (a, b) in enumerate(zip(before, self._buf)) if a != b}
        touched = [i for i, part in enumerate(self.plan.parts)
                   if self.side.send == "all" or any(a <= j < b for a, b in part.ranges for j in changed)]
        self._write(touched)
        trace.note(f"signals.{self.name}.set({', '.join(f'{k}={v!r}' for k, v in fields.items())})")
        if not send or not touched:
            return True
        return self._send(touched)

    def send(self) -> bool:
        """Writes and sends every part, in order."""
        everything = list(range(len(self.messages)))
        self._write(everything)
        return self._send(everything)

    def start(self, period: Optional[float] = None) -> None:
        """Sends every part periodically (period in seconds, else the messages' own); a start in a test stops
        when the test ends."""
        self._write(list(range(len(self.messages))))
        comm = self._signals.bench.comm
        for msg in self.messages:
            if period is not None:
                msg._tx.timing = Timing(period)
            elif not msg._tx.timing.is_periodic:
                raise SignalsError(f"{type(msg).__name__} has no period: start(period=...)")
        self._periodic = True
        if self._signals.in_test:
            self._started_in_test = True
        for msg in self.messages:
            comm.start(msg)

    def stop(self) -> None:
        comm = self._signals.bench.comm
        for msg in self.messages:
            comm.stop(msg)
        self._periodic = False
        self._started_in_test = False

    @property
    def running(self) -> bool:
        return self._periodic

    # -------------------------------------------------------------- inside

    def _write(self, indices) -> None:
        buf = memoryview(self._buf)
        for i in indices:
            msg = self.messages[i]
            with msg._lock:
                self.plan.parts[i].to_message(self._obj, buf, msg)

    def _send(self, indices) -> bool:
        if self.side.key:
            self._next_key([self.messages[i] for i in indices])
        comm, ok = self._signals.bench.comm, True
        for i in indices:
            ok = comm.send(self.messages[i]) and ok
        return ok

    def _next_key(self, msgs) -> None:
        self._key += 1
        for msg in msgs:
            with msg._lock:
                _set_wrapped(msg, self.side.key, self._key)

    def _next_key_periodic(self, msg) -> None:
        if self._periodic:
            self._next_key(self.messages)

    def begin_test(self) -> None:
        self._test_start = bytes(self._buf)
        self._started_in_test = False

    def end_test(self) -> None:
        if self._started_in_test:
            self.stop()
        if bytes(self._buf) != self._test_start:
            self._buf[:] = self._test_start
            self._write(range(len(self.messages)))

    def reset(self) -> None:
        self.end_test()
        self._buf[:] = self._initial
        self._write(range(len(self.messages)))

    def keep_begin(self) -> tuple:
        return bytes(self._buf), self._periodic

    def keep_since(self, token: tuple, run: bool) -> Optional[tuple]:
        """A bench.for_suite() / for_run() block ended: its outputs (the whole buffer) and the periodic send it
        started stay. Returns what undo_kept() needs (None: it changed nothing)."""
        buf, periodic = token
        started = self._periodic and not periodic
        if bytes(self._buf) == buf and not started:
            return None
        saved = (self._initial, self._test_start, buf, started)
        self._test_start = bytes(self._buf)
        self._initial = bytes(self._buf)
        if started:
            self._started_in_test = False
        return saved

    def undo_kept(self, saved: tuple) -> None:
        initial, _test_start, buf, started = saved
        if started:
            self.stop()
        self._initial = initial
        self._buf[:] = buf
        self._write(range(len(self.messages)))

    def opened(self) -> None:
        self._initial = bytes(self._buf)
        self._write(range(len(self.messages)))


def _set_wrapped(msg, name: str, value: int) -> None:
    size = ctypes.sizeof(dict((f[0], f[1]) for k in reversed(type(msg).__mro__)
                              for f in k.__dict__.get("_fields_", ()))[name])
    setattr(msg, name, value % (1 << (8 * size)))


# ---------------------------------------------------------------- the whole interface

class Signals:
    """bench.signals: the groups of the selected variant by name."""

    def __init__(self, interface: Interface, variant: str, bench):
        self.interface = interface
        self.variant = variant
        self.bench = bench
        self.in_test = False
        self._groups: dict = {}
        for name, plan in interface.plans(variant).items():
            view = (InView if name in interface.inputs else OutView)(name, plan, self)
            for msg in view.messages:
                bench.keep_message(msg)
            self._groups[name] = view

    def __getattr__(self, name: str):
        groups = self.__dict__.get("_groups", {})
        if name in groups:
            return groups[name]
        iface = self.__dict__.get("interface")
        if iface is not None and (name in iface.inputs or name in iface.outputs):
            raise NotInVariant(f"signals.{name} is not in variant {self.variant}")
        raise AttributeError(f"signals has no group {name!r}; groups: {', '.join(groups) or 'none'}")

    @property
    def groups(self) -> dict:
        return dict(self._groups)

    def encoder(self, group: str) -> "Encoder":
        """Builds the variant's messages of a group from a model (a simulated device): see Encoder."""
        return Encoder(self.interface.plans(self.variant)[group], self.bench)

    def decoder(self, group: str) -> "Decoder":
        """Makes a model from the variant's messages of a group (a simulated device reads commands): see Decoder."""
        return Decoder(self.interface.plans(self.variant)[group])

    def opened(self) -> None:
        for view in self._groups.values():
            if isinstance(view, OutView):
                view.opened()

    def begin_test(self) -> None:
        self.in_test = True
        for view in self._groups.values():
            view.begin_test()

    def end_test(self) -> None:
        for view in self._groups.values():
            view.end_test()
        self.in_test = False

    def reset(self) -> None:
        for view in self._groups.values():
            view.reset()
        self.in_test = False

    def keep_begin(self) -> dict:
        return {name: view.keep_begin() for name, view in self._groups.items() if isinstance(view, OutView)}

    def keep_since(self, token: dict, run: bool) -> dict:
        saved = {name: self._groups[name].keep_since(t, run) for name, t in token.items()}
        return {name: v for name, v in saved.items() if v is not None}

    def undo_kept(self, saved: dict) -> None:
        for name, part in saved.items():
            self._groups[name].undo_kept(part)

    def close(self) -> None:
        for view in self._groups.values():
            if isinstance(view, OutView) and view.running:
                view.stop()


class Encoder:
    """The messages of a group made from a model, the other way round (a simulated device sends them):

        enc = bench.signals.encoder("status")
        for msg in enc.encode(model, key=n): adapter.inject(msg.channel, msg.pack())
    """

    def __init__(self, plan: Plan, bench):
        self.plan = plan
        self.messages = [part.cls(direction=Direction.TX) for part in plan.parts]
        for msg in self.messages:
            bench.keep_message(msg)

    def encode(self, model, key: Optional[int] = None) -> list:
        buf = memoryview(bytearray(bytes(model)))
        obj = self.plan.model.from_buffer(buf)
        for part, msg in zip(self.plan.parts, self.messages):
            with msg._lock:
                part.to_message(obj, buf, msg)
                if key is not None and part.key:
                    _set_wrapped(msg, part.key[0], key)
        return list(self.messages)


class Decoder:
    """A model from the messages of a group, the other way round (a simulated device reads what the bench sent):

        dec = bench.signals.decoder("command")
        model = dec.feed(event.message, event.snapshot())    # the model when the last part came, else None
    """

    def __init__(self, plan: Plan):
        self.plan = plan
        self._buf = bytearray(plan.size)
        self._obj = plan.model.from_buffer(self._buf)
        self._index = {part.cls: i for i, part in enumerate(plan.parts)}

    def feed(self, msg, values=None):
        """values: the packet's values (event.snapshot()), default msg itself. Returns a copy of the model
        when msg is the last part of the group (the only one, or To(last=...)), else None."""
        i = self._index.get(type(msg))
        if i is None:
            return None
        values = msg if values is None else values
        self.plan.parts[i].to_model(bytes(values), values, self._obj, memoryview(self._buf))
        if i == len(self.plan.parts) - 1:
            return self.plan.model.from_buffer_copy(self._buf)
        return None
