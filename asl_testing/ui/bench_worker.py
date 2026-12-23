"""Interactive Bench for asl-ui: one Bench opened on a station, driven by JSON lines on stdin.

Started by the asl-ui server as a separate process (the project code never runs inside the server):

    python -m asl_testing.ui.bench_worker --root R --station stations/sim.toml --log-dir logs/runs

The bench is made like a test run makes it (Bench(station, channels, projects, log_dir)), so its traffic goes to a
run folder of its own and the page follows it in Trace and Measurement like any run. One command per line:
    {"id": 1, "cmd": "status"}
answered by {"id": 1, "ok": true, "result": ...} or {"id": 1, "ok": false, "error": "..."}. Commands run in threads
of their own, so a manual step can be answered while power on waits: the question goes out as
{"event": "question", "text": ...} and comes back as {"cmd": "answer", "yes": true}.

Commands: status, power {on}, power_cycle, dut_request {state}, node_set {name, attr, value}, node_close {name},
node_open {name}, create {class, args, period}, set {key, fields}, send {key}, start {key}, stop {key},
remove {key}, answer {yes}, run {args}, run_stop, close.

run: pytest inside this bench (asl_testing.ui.inbench): {"event": "run_begin"}, {"event": "run_output", "line"} ...,
{"event": "run_end", "code"}. While it goes, the commands that change the bench are refused (status, answer and
run_stop are not). The protocol has a file descriptor of its own, so what pytest and the tests print never mixes
with it.
"""

__author__ = "İsmail Baysal"

import argparse
import importlib
import os
import inspect
import json
import queue
import re
import sys
import threading
import traceback
from pathlib import Path

from asl_testing.ui.decode import _import_neighbours, _subclasses
from asl_testing.ui.project import Project

_out_lock = threading.Lock()
SIMPLE = (int, float, str, bool, type(None))
_proto = None                                           # the protocol stream (a copy of the first stdout)
_proto_in = None                                        # the commands (a copy of the first stdin)
READ_ONLY = {"status", "answer", "run_stop"}
SERVICES = ("CommLogger", "ErrorLog", "MonitorService")


def _protocol_stream():
    """The protocol keeps the original stdin / stdout on descriptors of its own: descriptor 1 then goes to stderr
    and descriptor 0 to the null device, so a print of the project never writes into the protocol and pytest
    (which takes descriptors 0, 1 and 2 while it captures) never closes the commands."""
    global _proto, _proto_in
    if _proto is None:
        try:
            _proto = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1)
            _proto_in = os.fdopen(os.dup(sys.stdin.fileno()), "r", encoding="utf-8")
            os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
            null = os.open(os.devnull, os.O_RDONLY)
            os.dup2(null, sys.stdin.fileno())
            os.close(null)
        except (OSError, ValueError, AttributeError):    # no real descriptors (tests): plain streams
            _proto, _proto_in = sys.stdout, sys.stdin
    return _proto


def emit(obj: dict) -> None:
    with _out_lock:
        out = _proto or sys.stdout
        out.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
        out.flush()


class _Lines:
    """A text stream that sends every line as a run_output event."""

    encoding = "utf-8"

    def __init__(self):
        self._buf = ""

    def write(self, text: str) -> int:
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            emit({"event": "run_output", "line": line})
        return len(text)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False

    def fileno(self) -> int:
        raise OSError("not a file")

    def close_line(self) -> None:
        if self._buf:
            emit({"event": "run_output", "line": self._buf})
            self._buf = ""


def _from_bytes(cls, raw: bytes):
    """A TX object of cls with the bytes of a received / sent packet: the header values of its constructor are
    taken from the bytes (parameter name = header field name, case ignored), then every byte is copied."""
    import ctypes
    from asl_testing import Direction
    from asl_testing.ui.decode import _value
    size = ctypes.sizeof(cls)
    image = cls.from_buffer_copy(raw[:size].ljust(size, b"\0"))
    fields = {f.lower(): f for klass in cls.__mro__ for f, *_ in klass.__dict__.get("_fields_", []) or []}
    args = []
    for p in list(inspect.signature(cls.__init__).parameters.values())[1:]:
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty:
            name = fields.get(p.name.lower())
            if name is None:
                raise ValueError(f"{cls.__name__}({p.name}): no header field of that name to take it from")
            args.append(_value(getattr(image, name)))
    msg = cls(*args, direction=Direction.TX)
    with msg._lock:
        ctypes.memmove(ctypes.addressof(msg), raw, min(len(raw), size))
    return msg


def _load(spec: str):
    module, _, attr = spec.partition(":")
    return getattr(importlib.import_module(module), attr)


# ------------------------------------------------------------------------ field paths ("a.b[2]")

_PART = re.compile(r"([A-Za-z_]\w*)|\[(\d+)\]")


def _parts(path: str) -> list:
    out = [int(i) if i else n for n, i in _PART.findall(path)]
    if not out:
        raise ValueError(f"field path {path!r}")
    return out


def set_path(msg, path: str, value) -> None:
    parts = _parts(path)
    obj = msg
    for p in parts[:-1]:
        obj = obj[p] if isinstance(p, int) else getattr(obj, p)
    last = parts[-1]
    current = obj[last] if isinstance(last, int) else getattr(obj, last)
    if hasattr(current, "val"):                         # a special field (length, counter, checksum ...)
        current.val = value
    elif isinstance(last, int):
        obj[last] = value
    else:
        setattr(obj, last, value)


class Worker:
    def __init__(self, root: Path, station: Path, log_dir: Path):
        self.project = Project(root)
        sys.path[:0] = [str(self.project.root)]
        settings = self.project.settings
        from asl_testing import Bench
        from asl_testing.bench import manual
        for name in settings.get("messages", []) or []:
            importlib.import_module(name)
        self.bases = []
        for spec in settings.get("projects", []) or []:
            _import_neighbours(spec.partition(":")[0])
            self.bases.append(_load(spec))
        channels = _load(settings["channels"]) if settings.get("channels") else None
        if channels is None:
            raise ValueError("[tool.asl] channels is not set: the bench needs the channel class")
        self._answers: "queue.Queue[bool]" = queue.Queue()
        self.question = ""
        manual.use(self._ask)
        from asl_testing.testing.rules import rule_list
        # [tool.asl] rules: the project's rules of every test (what its conftest gives Bench(rules=...))
        rules = rule_list(_load(settings["rules"])) if settings.get("rules") else []
        # [tool.asl] variants: the variants of the device (what its conftest gives Bench(variants=...))
        variants = _load(settings["variants"]) if settings.get("variants") else None
        self.bench = Bench(station, channels, self.bases, rules=rules, log_dir=log_dir, variants=variants)
        self.bench.open()
        self.mine: dict = {}                            # key -> message made from the page
        self.closed_nodes: set = set()
        self.down: dict = {}                            # id(adapter) -> (adapter, the periodics stopped with it)
        self.services_off: set = set()                  # "CommLogger", "ErrorLog", "MonitorService"
        self._quiet = None                              # rules.suspended(...) while an adapter is down
        self.rules_off: dict = {}                       # key -> rules.suspended(key) the user turned off on the page
        self.rules_allowed: set = set()                 # keys the user allowed on the page (they only warn)
        self.testing = False
        self._run_lock = threading.Lock()

    # ---------------------------------------------------------------- manual steps

    def _ask(self, text: str) -> bool:
        while not self._answers.empty():
            self._answers.get_nowait()
        self.question = text
        emit({"event": "question", "text": text})
        try:
            return self._answers.get(timeout=600)
        finally:
            self.question = ""

    # ---------------------------------------------------------------- what the page shows

    def _messages(self) -> list:
        from asl_testing import Direction
        from asl_testing.services.monitor.signals import signal_paths
        owners = {}
        for node in self.bench.nodes.values():
            for key, value in vars(node).items():
                if not key.startswith("_") and hasattr(value, "_registry"):
                    owners[id(value)] = node.name
        seen, rows = set(), []
        for base in self.bases:
            for reg in base.families():
                for msg in list(reg.all):
                    if id(msg) in seen or msg._direction is None or Direction.TX not in msg._direction:
                        continue
                    seen.add(id(msg))
                    fields = []
                    for path, get in signal_paths(type(msg)):
                        try:
                            v = get(msg)
                        except Exception:               # noqa: BLE001
                            v = None
                        fields.append({"path": path, "value": v if isinstance(v, SIMPLE) else str(v)})
                    timing = msg._tx.timing if msg._tx is not None else None
                    rows.append({
                        "key": str(id(msg)), "name": type(msg).__name__, "channel": str(msg._channel),
                        "signature": f"0x{msg._signature_id:X}" if msg._signature_id is not None else "",
                        "period": timing.period if timing is not None else None,
                        "running": self.bench.comm.tx.is_running(msg),
                        "owner": "ui" if str(id(msg)) in self.mine else owners.get(id(msg), ""),
                        "fields": fields,
                    })
        return rows

    def _channels(self) -> list:
        """Each channel with its adapter and whether that adapter is connected (Bench → Kanal bağlan / kes)."""
        out = []
        for ch in self.bench.adapters.channels:
            ad = self.bench.adapters.adapter_of(ch)
            out.append({"channel": str(ch), "adapter": type(ad).__name__, "connected": id(ad) not in self.down})
        return out

    # ---------------------------------------------------------------- adapter link and services

    def _quiet_rules(self, on: bool) -> None:
        """While an adapter the user disconnected is down, LinkOk and the RX timeout warning stay quiet."""
        if on and self._quiet is None:
            from asl_testing.testing.rules import LinkOk, RxTimeoutWarning
            keys = [r.key for r in self.bench.rules.all if isinstance(r, (LinkOk, RxTimeoutWarning))]
            self._quiet = self.bench.rules.suspended(*keys)
            self._quiet.__enter__()
        elif not on and self._quiet is not None:
            self._quiet.__exit__(None, None, None)
            self._quiet = None

    def filter(self, channel_name: str, op: str, req: dict) -> dict:
        """The adapter filter of a channel on the open bench: get / set {kind, groups} / clear. groups is a list of
        groups (OR), a group a list of [byte position, value] (AND). Goes through bench.adapters, so a test run in
        this bench puts back what it changes; the page's filter stays until it is cleared or the bench closes.
        Only adapters with filters (HttpCom) take it; the others answer 'filters not supported'."""
        b = self.bench
        ch = next((c for c in b.adapters.channels if str(c) == channel_name), None)
        if ch is None:
            raise ValueError(f"no channel {channel_name!r} on the bench")
        if op == "set":
            kind = str(req.get("kind") or "INCLUSIVE").upper()
            if kind not in ("INCLUSIVE", "EXCLUSIVE"):
                raise ValueError("kind: INCLUSIVE or EXCLUSIVE")
            groups = [[(int(pos), int(value)) for pos, value in group] for group in req.get("groups") or []]
            if not groups or any(not g for g in groups):
                raise ValueError("a filter needs at least one group with at least one (byte, value)")
            b.adapters.set_filter(ch, groups, kind)
            b.marker("FILTER_SET", f"{ch} {kind} {groups}")
        elif op == "clear":
            b.adapters.clear_filter(ch)
            b.marker("FILTER_CLEAR", str(ch))
        elif op != "get":
            raise ValueError("op: get, set or clear")
        kind, groups = b.adapters.get_filter(ch)
        return {"channel": str(ch), "kind": kind, "groups": [[list(e) for e in g] for g in groups]}

    def rule_state(self, key: str, suspended=None, allowed=None) -> dict:
        """Suspends / allows a rule (its name, group or key) on the open bench until the page takes it back or the
        bench closes. Tests run in this bench start with this state: a suspended rule stays off in them too."""
        rules = self.bench.rules
        if suspended is not None:
            if suspended and key not in self.rules_off:
                ctx = rules.suspended(key)
                ctx.__enter__()
                self.rules_off[key] = ctx
            elif not suspended and key in self.rules_off:
                self.rules_off.pop(key).__exit__(None, None, None)
            self.bench.marker("RULE_SUSPENDED" if suspended else "RULE_RESUMED", key)
        if allowed is not None:
            if allowed:
                rules.allow(key)
                self.rules_allowed.add(key)
            else:
                rules.disallow(key)
                self.rules_allowed.discard(key)
            self.bench.marker("RULE_ALLOWED" if allowed else "RULE_DISALLOWED", key)
        return self.status()

    def link(self, channel_name: str, connect: bool) -> dict:
        """Disconnects / connects the adapter of a channel (all its channels); the bench stays open.

        Disconnect: the periodics on its channels stop (they start again on connect), the adapter's reading stops
        and disconnect() is called; the boundary line ADAPTER_DOWN goes to traffic.csv. Connect: open() again.
        """
        from asl_testing.adapter.set import _HostTimeSink
        b = self.bench
        ch = next((c for c in b.adapters.channels if str(c) == channel_name), None)
        if ch is None:
            raise ValueError(f"no channel {channel_name!r} in this station")
        ad = b.adapters.adapter_of(ch)
        mine = set(map(str, ad.channels))
        name = type(ad).__name__
        if not connect:
            if id(ad) in self.down:
                return {"connected": False}
            stopped = [m for m in self._all_tx() if str(m._channel) in mine and b.comm.tx.is_running(m)]
            for m in stopped:
                b.comm.stop(m)
            self._quiet_rules(True)
            ad.close()
            if ad in b.adapters._opened:
                b.adapters._opened.remove(ad)
            self.down[id(ad)] = (ad, stopped)
            b.marker("ADAPTER_DOWN", f"{name}: {', '.join(sorted(mine))}")
            return {"connected": False}
        if id(ad) not in self.down:
            return {"connected": True}
        _, stopped = self.down[id(ad)]
        clock = b.adapters._clocks.get(id(ad))
        sink = b.comm.rx.sink
        ad.open(sink if clock is None else _HostTimeSink(sink, clock))      # an error here: stays down, says why
        b.adapters._opened.append(ad)
        del self.down[id(ad)]
        for m in stopped:
            b.comm.start(m)
        b.marker("ADAPTER_UP", f"{name}: {', '.join(sorted(mine))}")
        if not self.down:
            self._quiet_rules(False)
        return {"connected": True}

    def service(self, name: str, on: bool) -> dict:
        """CommLogger / ErrorLog: their subscription off / on; MonitorService: spec.csv lines off / on."""
        b = self.bench
        if name not in SERVICES:
            raise ValueError(f"no service {name!r}")
        if on == (name not in self.services_off):
            return {"on": on}
        if name == "MonitorService":
            if on:
                b._spec_csv, self._spec_off = getattr(self, "_spec_off", None), None
            else:
                self._spec_off, b._spec_csv = b._spec_csv, None
        else:
            logger = next((x for x in b._loggers if type(x).__name__ == name), None)
            if logger is None:
                raise ValueError(f"{name} does not run in this bench (no log folder)")
            if on:
                logger._sub = b.comm.subscribe(object, logger._on_event)
            else:
                b.marker("SERVICE_OFF", name)          # written before CommLogger stops
                b.comm.bus.unsubscribe(logger._sub)
        (self.services_off.discard if on else self.services_off.add)(name)
        if on:
            b.marker("SERVICE_ON", name)
        return {"on": on}

    def _classes(self) -> list:
        out, seen = [], set()
        for base in self.bases:
            for cls in [base, *_subclasses(base)]:
                if cls in seen or cls.__dict__.get("_fields_") is None or cls is base:
                    continue
                seen.add(cls)
                params = []
                try:
                    for p in list(inspect.signature(cls.__init__).parameters.values())[1:]:
                        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty:
                            params.append(p.name)
                except (TypeError, ValueError):
                    pass
                out.append({"name": cls.__name__, "params": params})
        return sorted(out, key=lambda c: c["name"])

    def status(self) -> dict:
        b = self.bench
        power = b.power
        dut = None
        if b.dut is not None:
            dut = {"class": type(b.dut).__name__, "state": b.dut.state,
                   "requests": sorted(a[3:] for a in dir(type(b.dut)) if a.startswith("go_"))}
        nodes = []
        for name, node in b.nodes.items():
            attrs = {k: v for k, v in {**vars(type(node)), **vars(node)}.items()
                     if not k.startswith("_") and isinstance(v, SIMPLE) and not callable(v)}
            nodes.append({"name": name, "class": type(node).__name__, "open": name not in self.closed_nodes,
                          "attrs": attrs})
        return {
            "station": b._station_name(), "run": b.run_dir.name if b.run_dir else "",
            "power": {"kind": "manual" if type(power).__name__ == "ManualPower" else "psu",
                      "is_on": power.is_on, "outputs": getattr(power, "outputs", None)},
            "dut": dut, "nodes": nodes, "messages": self._messages(), "classes": self._classes(),
            "question": self.question,
            "channels": self._channels(),
            "services": [{"name": n, "on": n not in self.services_off} for n in SERVICES],
            "rule_state": {"suspended": sorted(self.rules_off), "allowed": sorted(self.rules_allowed)},
            "rules": [{"key": r.key, "severity": r.severity} for r in b.rules.all],
        }

    # ---------------------------------------------------------------- commands

    def _msg(self, key: str):
        for row_msg in self._all_tx():
            if str(id(row_msg)) == key:
                return row_msg
        raise KeyError(f"message {key} is gone")

    def _all_tx(self):
        for base in self.bases:
            for reg in base.families():
                yield from list(reg.all)

    def run_tests(self, args: list) -> dict:
        """pytest inside this bench; one run at a time."""
        from asl_testing.ui import inbench
        for a in args:
            if not isinstance(a, str):
                raise ValueError(f"pytest argument {a!r}")
        if not self._run_lock.acquire(blocking=False):
            raise ValueError("a run is going inside the bench already")
        try:
            self.testing = True
            emit({"event": "run_begin", "args": args})
            self.bench.marker("UI_RUN_BEGIN", " ".join(args) or "all")
            out = _Lines()
            code = 3
            try:
                code = inbench.run(self.bench, self.project.root, args, out)
            except BaseException as e:                  # noqa: BLE001
                out.write(f"asl-ui: the run failed: {type(e).__name__}: {e}\n")
            finally:
                out.close_line()
                self.bench.marker("UI_RUN_END", str(code))
            emit({"event": "run_end", "code": code})
            return {"code": code}
        finally:
            self.testing = False
            self._run_lock.release()

    def _send(self, msg) -> dict:
        """comm.send(msg); a failed send (adapter error) is an error with its reason, not a silent False."""
        import logging
        caught: list = []

        class Catch(logging.Handler):
            def emit(self, record):
                caught.append(record)

        log = self.bench.comm.tx.log
        handler = Catch(logging.ERROR)
        log.addHandler(handler)
        try:
            sent = bool(self.bench.comm.send(msg))
        finally:
            log.removeHandler(handler)
        if not sent:
            why = ""
            for record in caught:
                if record.exc_info and record.exc_info[1] is not None:
                    why = f"{type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
            raise ValueError(f"{type(msg).__name__} could not be sent on {msg._channel}"
                             + (f": {why}" if why else " (the adapter refused it; see the log)"))
        return {"sent": True}

    def handle(self, cmd: str, req: dict):
        b = self.bench
        if self.testing and cmd not in READ_ONLY:
            raise ValueError("a test run is going inside the bench: wait for it or stop it")
        if cmd == "status":
            return {**self.status(), "testing": self.testing}
        if cmd == "run":
            return self.run_tests(list(req.get("args") or []))
        if cmd == "run_stop":
            from asl_testing.ui import inbench
            inbench.stop()
            return {"stopping": self.testing}
        if cmd == "power":
            (b.dut.power_on if req.get("on") and b.dut else b.power.on if req.get("on") else
             b.dut.power_off if b.dut else b.power.off)()
            return {"is_on": b.power.is_on}
        if cmd == "power_cycle":
            (b.dut.restart if b.dut else b.power.cycle)()
            return {"is_on": b.power.is_on}
        if cmd == "dut_request":
            if b.dut is None:
                raise ValueError("the station has no [dut]")
            b.dut.request(str(req["state"]), timeout=req.get("timeout"))
            return {"state": b.dut.state}
        if cmd == "link":
            return self.link(str(req["channel"]), bool(req.get("connect")))
        if cmd == "service":
            return self.service(str(req["name"]), bool(req.get("on")))
        if cmd == "filter":
            return self.filter(str(req["channel"]), str(req.get("op") or "get"), req)
        if cmd == "rule_state":
            return self.rule_state(str(req["key"]), req.get("suspended"), req.get("allowed"))
        if cmd == "node_set":
            node = b.node(str(req["name"]))
            setattr(node, str(req["attr"]), req.get("value"))
            return {}
        if cmd == "node_close":
            node = b.node(str(req["name"]))
            node.close()
            for value in vars(node).values():
                if hasattr(value, "_registry") and b.comm.tx.is_running(value):
                    b.comm.stop(value)
            self.closed_nodes.add(node.name)
            return {}
        if cmd == "node_open":
            node = b.node(str(req["name"]))
            if node.name in self.closed_nodes:
                node.attach()
                self.closed_nodes.discard(node.name)
            return {}
        if cmd == "create":
            from asl_testing import Direction, Timing
            cls = next((c for base in self.bases for c in _subclasses(base) if c.__name__ == req.get("class")), None)
            if cls is None:
                raise ValueError(f"no message class {req.get('class')!r}")
            period = req.get("period")
            kw = {"direction": Direction.TX}
            if period:
                kw["tx"] = Timing(period=float(period))
            msg = cls(*req.get("args", []), **kw)
            self.mine[str(id(msg))] = msg
            return {"key": str(id(msg))}
        if cmd == "set":
            msg = self._msg(str(req["key"]))
            with msg._lock:
                for path, value in (req.get("fields") or {}).items():
                    set_path(msg, path, value)
            return {}
        if cmd == "send":
            return self._send(self._msg(str(req["key"])))
        if cmd == "send_raw":                           # Trace → send(): the bytes of a row, again
            cls = next((c for base in self.bases for c in _subclasses(base) if c.__name__ == req.get("class")), None)
            if cls is None:
                raise ValueError(f"no message class {req.get('class')!r}")
            msg = _from_bytes(cls, bytes.fromhex(str(req.get("data") or "").replace(" ", "")))
            self.mine[str(id(msg))] = msg
            return {**self._send(msg), "key": str(id(msg))}
        if cmd == "start":
            b.comm.start(self._msg(str(req["key"])))
            return {}
        if cmd == "stop":
            b.comm.stop(self._msg(str(req["key"])))
            return {}
        if cmd == "remove":
            key = str(req["key"])
            msg = self.mine.pop(key, None)
            if msg is None:
                raise ValueError("only messages made from the page can be removed")
            if b.comm.tx.is_running(msg):
                b.comm.stop(msg)
            msg._registry.remove(msg)
            return {}
        raise ValueError(f"unknown command {cmd!r}")

    def close(self) -> None:
        if getattr(self, "_spec_off", None) is not None:      # spec.csv turned off: closed with the others
            self.bench._spec_csv, self._spec_off = self._spec_off, None
        self._quiet_rules(False)
        for ctx in self.rules_off.values():
            ctx.__exit__(None, None, None)
        self.rules_off.clear()
        self.bench.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--station", required=True)
    ap.add_argument("--log-dir", required=True)
    args = ap.parse_args(argv)
    _protocol_stream()
    try:
        worker = Worker(Path(args.root), Path(args.station), Path(args.log_dir))
    except Exception as e:                              # noqa: BLE001
        emit({"event": "failed", "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-2000:]})
        return 1
    emit({"event": "ready", "run": worker.bench.run_dir.name if worker.bench.run_dir else ""})

    def run(req: dict) -> None:
        try:
            emit({"id": req.get("id"), "ok": True, "result": worker.handle(str(req.get("cmd")), req)})
        except BaseException as e:                      # noqa: BLE001  (verify failures are AssertionError)
            emit({"id": req.get("id"), "ok": False, "error": f"{type(e).__name__}: {e}"})

    for line in (_proto_in or sys.stdin):
        try:
            req = json.loads(line)
        except ValueError:
            continue
        cmd = req.get("cmd")
        if cmd == "answer":
            worker._answers.put(bool(req.get("yes")))
            emit({"id": req.get("id"), "ok": True, "result": {}})
        elif cmd == "close":
            break
        else:
            threading.Thread(target=run, args=(req,), daemon=True).start()
    try:
        worker.close()
    finally:
        emit({"event": "closed"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
