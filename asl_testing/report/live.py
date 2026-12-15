"""live.jsonl: what a run is doing, line by line, while it runs (the asl-ui interface follows it).

The pytest plugin writes results/<run>/live.jsonl next to report.json. Every line is one JSON object with
"type" and "t" (host time, seconds since the epoch):

    run_start   station, bench, total (collected tests), pid, argv
    test_start  id (pytest node id), tc_id, title, requirements
    record      id, record (a trace record as it happens: step, step_end, check, send, wait_*, violation ...)
    test_end    id, tc_id, outcome (passed / failed / error / skipped), duration_s, message
    run_end     summary {passed, failed, error, skipped}

Lines are flushed at once, so a reader sees a test while it runs. A run that stops without run_end (killed)
leaves the lines it wrote. The file is only appended; readers keep their offset and read what is new.
"""

__author__ = "İsmail Baysal"

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from asl_testing.testing import trace

FILE_NAME = "live.jsonl"


class LiveLog:
    def __init__(self, folder: Path):
        self.path = Path(folder) / FILE_NAME
        self._file = open(self.path, "a", encoding="utf-8")
        self._lock = threading.Lock()
        self._test: Optional[str] = None
        trace.listeners.append(self._on_record)

    def write(self, type_: str, **fields) -> None:
        line = json.dumps({"type": type_, "t": round(time.time(), 3), **fields}, ensure_ascii=False, default=str)
        with self._lock:
            if self._file.closed:
                return
            self._file.write(line + "\n")
            self._file.flush()

    def run_start(self, station: str = "", bench: str = "", total: int = 0) -> None:
        self.write("run_start", station=station, bench=bench, total=total, pid=os.getpid(), argv=sys.argv[1:])

    def test_start(self, id: str, tc_id: str = "", title: str = "", requirements=()) -> None:
        self._test = id
        self.write("test_start", id=id, tc_id=tc_id or id, title=title, requirements=list(requirements))

    def test_end(self, id: str, tc_id: str, outcome: str, duration_s: float, message: str = "") -> None:
        self.write("test_end", id=id, tc_id=tc_id or id, outcome=outcome, duration_s=round(duration_s, 4),
                   message=message[:500])
        if self._test == id:
            self._test = None

    def run_end(self, summary: dict) -> None:
        self.write("run_end", summary=summary)

    def close(self) -> None:
        if self._on_record in trace.listeners:
            trace.listeners.remove(self._on_record)
        with self._lock:
            self._file.close()

    def _on_record(self, t: "trace.Trace", record: dict) -> None:
        self.write("record", id=t.name, record=record)
