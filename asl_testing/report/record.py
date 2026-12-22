"""RunRecorder: results.jsonl of a run folder, one line per test, written while the tests run.

    {"kind": "run",  "station": "sim", "variant": null, "started": 1766433000.1, "python": "3.12.1", ...}
    {"kind": "test", "name": "tests/test_a.py::test_b", "key": "tests.test_a.test_b", "result": "FAILED",
     "begin": ..., "end": ..., "error": "...", "spec": {...}, "events": [...]}

events, in the order they happened (t: seconds since 1970, step: the open step, null outside a step):

    {"t", "kind": "step",  "id": "1.2", "title", "end", "error"}
    {"t", "kind": "check", "step", "name", "op", "expected", "actual", "result", "soft"}
    {"t", "kind": "rule",  "step", "key", "reason", "severity"}
    {"t", "kind": "log",   "step", "level", "logger", "text"}

The Bench makes one when it has a log_dir. What it hears: verify_* and rule violations (a Listener of testing/log.py),
the steps (log.step_begin / step_end) and every standard logging record of the test, also those of the project's own
modules. Three such records, "EXPECTED  name == 1", "ACTUAL  name = 1", "RESULT  PASSED", are one check.
"""

__author__ = "İsmail Baysal"

import json
import logging
import platform
import re
import threading
import time
from pathlib import Path
from typing import Optional

from asl_testing.testing import log
from asl_testing.testing.conditions import event_of, precondition_of
from asl_testing.testing.rules import rules_of
from asl_testing.testing.spec import spec_of

FILE = "results.jsonl"
MAX_EVENTS = 20_000                             # of one test; the rest is counted, not kept
_EXPANDED = re.compile(r"^\W*(EXPECTED|ACTUAL|RESULT)\b[\s:\]]*(.*)$", re.S)
_open: list = []                                # the recorders of the open benches
_on_close = None


def outcome(name: str, test, result: str, error: str = "", trace: str = "") -> None:
    """What the test framework says of a test, to the recorder that has it (else to the bench opened last)."""
    key = key_of(name)
    having = [r for r in _open if r.has(key)] or _open[-1:]
    for recorder in having:
        recorder.outcome(name, test, result, error, trace)


def on_close(fn) -> None:
    """fn(run folder) is called when a run record closes; None: nobody."""
    global _on_close
    _on_close = fn


def key_of(name: str) -> str:
    """The same key for a pytest node id and a unittest id: tests/test_a.py::TestB::test_c[1] -> tests.test_a.TestB.test_c[1]."""
    head, bracket, param = name.partition("[")
    if "::" in head:
        path, _, rest = head.partition("::")
        head = path.removesuffix(".py").replace("\\", "/").strip("/").replace("/", ".") + "." + rest.replace("::", ".")
    return head + bracket + param


def _spec_fields(test) -> dict:
    """@spec as a dict; without it the marks requirement / description of pytest."""
    s = spec_of(test)
    if s is not None:
        return {"id": s.id, "requirements": list(s.requirements), "description": s.description, "type": s.type,
                "priority": s.priority, **s.extra}
    marks = list(test.iter_markers()) if hasattr(test, "iter_markers") else []
    return {"id": "", "requirements": [str(a) for m in marks if m.name == "requirement" for a in m.args],
            "description": next((str(m.args[0]) for m in marks if m.name == "description" and m.args), "")}


class _Handler(logging.Handler):
    def __init__(self, recorder: "RunRecorder"):
        super().__init__()
        self.recorder = recorder

    def emit(self, record: logging.LogRecord) -> None:
        if log.writing():                               # a line of our own sinks: the listener has it as data
            return
        try:
            self.recorder.logged(record)
        except Exception:                               # noqa: BLE001
            self.handleError(record)


class RunRecorder(log.Listener):
    def __init__(self, path, **run):
        self.path = Path(path)
        self._file = open(self.path, "w", encoding="utf-8")
        self._lock = threading.RLock()
        self._test: Optional[dict] = None               # the running test
        self._last: Optional[dict] = None               # ended, not written yet: its outcome may still come
        self._steps: list[dict] = []                    # open steps, outermost first
        self._numbers: list[int] = []
        self._expanded: dict = {}
        self._write({"kind": "run", "started": time.time(), "python": platform.python_version(),
                     "computer": platform.node(), **run})
        self._handler = _Handler(self)
        logging.getLogger().addHandler(self._handler)
        log.add_listener(self)
        _open.append(self)

    def close(self) -> None:
        log.remove_listener(self)
        logging.getLogger().removeHandler(self._handler)
        with self._lock:
            self._flush()
            self._write({"kind": "end", "finished": time.time()})
            self._file.close()
        if self in _open:
            _open.remove(self)
        if _on_close is not None:
            _on_close(self.path.parent)

    # ---------------------------------------------------------------- tests

    def _new(self, name: str, test) -> dict:
        return {"kind": "test", "name": name, "key": key_of(name), "result": "", "begin": time.time(), "end": None,
                "error": "", "trace": "", "spec": _spec_fields(test), "precondition": precondition_of(test) or "",
                "event": event_of(test) or "", "rules": [r.key for r in rules_of(test)], "events": [], "dropped": 0}

    def begin_test(self, name: str, test) -> None:
        with self._lock:
            self._flush()
            self._test = self._new(name, test)
            self._steps, self._numbers, self._expanded = [], [], {}

    def end_test(self, result: str) -> None:
        with self._lock:
            if self._test is None:
                return
            while self._steps:
                self.on_step_end("")
            self._test["result"], self._test["end"] = result, time.time()
            self._last, self._test = self._test, None

    def has(self, key: str) -> bool:
        """The test runs now, or ended last."""
        with self._lock:
            return any(t is not None and t["key"] == key for t in (self._test, self._last))

    def outcome(self, name: str, test, result: str, error: str = "", trace: str = "") -> None:
        """What the test framework says. For a test that never reached begin_test() (skipped, its precondition or
        event failed) this is its only record; for the others it adds the error."""
        with self._lock:
            key = key_of(name)
            found = next((t for t in (self._test, self._last) if t is not None and t["key"] == key), None)
            if found is None:
                if result == "PASSED":
                    return
                self._flush()
                found = self._last = self._new(name, test)
                found["end"] = found["begin"]
            if result in ("ERROR", "FAILED", "SKIPPED") and found["result"] in ("", "PASSED", "UNKNOWN"):
                found["result"] = result
            if error and not found["error"]:
                found["error"], found["trace"] = error, trace

    def _flush(self) -> None:
        if self._last is not None:
            self._write(self._last)
            self._last = None

    def _write(self, record: dict) -> None:
        self._file.write(json.dumps(record, ensure_ascii=False, default=repr) + "\n")
        self._file.flush()

    # ---------------------------------------------------------------- events

    def _add(self, kind: str, **fields) -> Optional[dict]:
        with self._lock:
            if self._test is None:
                return None
            if len(self._test["events"]) >= MAX_EVENTS and kind == "log":
                self._test["dropped"] += 1
                return None
            event = {"t": time.time(), "kind": kind, **fields}
            if kind != "step":
                event["step"] = self._steps[-1]["id"] if self._steps else None
            self._test["events"].append(event)
            return event

    def on_check(self, c) -> None:
        self._add("check", name=c.name, op=c.op, expected=_text(c.expected), actual=_text(c.actual), result=c.result,
                  soft=c.soft)

    def on_rule(self, key: str, reason: str, severity: str) -> None:
        self._add("rule", key=key, reason=reason, severity=severity)

    def on_note(self, level: int, text: str) -> None:
        if not text.startswith("SPEC "):                # the fields are in "spec"
            self._add("log", level=logging.getLevelName(level), logger="", text=text)

    def on_step_begin(self, title: str) -> None:
        with self._lock:
            depth = len(self._steps)
            self._numbers = self._numbers[:depth + 1]
            if len(self._numbers) == depth:
                self._numbers.append(0)
            self._numbers[depth] += 1
            step = self._add("step", id=".".join(map(str, self._numbers)), title=str(title), end=None, error="")
            if step is not None:
                self._steps.append(step)

    def on_step_end(self, error: str) -> None:
        with self._lock:
            if self._steps:
                step = self._steps.pop()
                step["end"], step["error"] = time.time(), str(error or "")

    def logged(self, record: logging.LogRecord) -> None:
        text = record.getMessage()
        if record.exc_info and record.exc_info[1] is not None:
            text += f"\n{type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
        m = _EXPANDED.match(text)
        if m is None:
            self._add("log", level=record.levelname, logger=record.name, text=text)
            return
        word, rest = m[1], m[2].strip()
        if word != "RESULT":
            self._expanded[word] = rest
            return
        name, _, actual = self._expanded.get("ACTUAL", "").partition(" = ")
        expected = self._expanded.get("EXPECTED", "")
        expected = expected[len(name):].strip() if name and expected.startswith(name) else expected
        op, _, value = expected.partition(" ")
        if op not in ("==", "!=", "<", ">", "<=", ">=", "in", "is", "not", "between", "~="):
            op, value = "", expected
        self._expanded = {}
        self._add("check", name=name.strip(), op=op, expected=value, actual=actual,
                  result="PASSED" if "PASS" in rest.upper() else "FAILED", soft=False)


def _text(value) -> str:
    if isinstance(value, float):
        return f"{value:.9g}"
    return value if isinstance(value, str) else repr(value)


def read(run_dir) -> tuple[dict, list[dict]]:
    """(run, tests) of a run folder. A test that ran twice: the last time. A cut last line is left out."""
    run: dict = {}
    tests: dict = {}
    with open(Path(run_dir) / FILE, encoding="utf-8") as f:
        for line in f:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if record["kind"] == "test":
                tests.pop(record["key"], None)
                tests[record["key"]] = record
            else:
                run.update({k: v for k, v in record.items() if k != "kind"})
    return run, list(tests.values())
