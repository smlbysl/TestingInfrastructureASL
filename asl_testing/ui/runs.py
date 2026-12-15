"""The runs of the results folder: list, report, and the live tail of a run (live.jsonl, traffic.csv).

A run is a folder under the results folder with a report.json or a live.jsonl. A run is "running" while its
live.jsonl has run_start but no run_end and the process that wrote it is alive (pytest started by asl-ui, by
VS Code or by hand: the interface follows them all the same way).
"""

__author__ = "İsmail Baysal"

import csv
import io
import json
import os
import sys
from pathlib import Path
from typing import Optional

from asl_testing.report.live import FILE_NAME as LIVE


class Runs:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._states: dict = {}                     # run -> ((mtime, size), state): live.jsonl read once per change

    def _path(self, run: str) -> Path:
        path = (self.folder / run).resolve()
        if path.parent != self.folder.resolve() or not path.is_dir():
            raise FileNotFoundError(run)
        return path

    def list(self, limit: int = 50) -> list[dict]:
        if not self.folder.is_dir():
            return []
        found = [p for p in self.folder.iterdir() if p.is_dir() and ((p / "report.json").is_file()
                                                                       or (p / LIVE).is_file())]
        found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return [self.summary(p.name) for p in found[:limit]]

    def summary(self, run: str) -> dict:
        path = self._path(run)
        state = self.live_state(run)
        out = {"id": run, "running": state["running"], "pid": state.get("pid"), "station": state.get("station", ""),
               "total": state.get("total"), "done": state.get("done", 0), "summary": state.get("summary")}
        report = path / "report.json"
        if report.is_file():
            try:
                run_info = json.loads(report.read_text(encoding="utf-8")).get("run", {})
                out.update(started=run_info.get("started"), duration_s=run_info.get("duration_s"),
                           bench=run_info.get("bench"), variant=run_info.get("variant", ""))
                if not out["summary"]:
                    out["summary"] = run_info.get("summary")
            except (OSError, ValueError):
                pass
        return out

    def report(self, run: str) -> Optional[dict]:
        path = self._path(run) / "report.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def live_state(self, run: str) -> dict:
        """run_start / run_end and how many tests ended, from live.jsonl."""
        path = self._path(run) / LIVE
        state: dict = {"running": False}
        if not path.is_file():
            return state
        stamp = (path.stat().st_mtime_ns, path.stat().st_size)
        cached = self._states.get(run)
        if cached and cached[0] == stamp:
            state = dict(cached[1])
            if state.get("running"):
                state["running"] = pid_alive(state.get("pid"))
            return state
        done = 0
        started = ended = None
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                kind = entry.get("type")
                if kind == "run_start":
                    started = entry
                elif kind == "test_end":
                    done += 1
                elif kind == "run_end":
                    ended = entry
        if started:
            state.update(pid=started.get("pid"), station=started.get("station", ""), total=started.get("total"),
                         done=done)
            state["running"] = ended is None and pid_alive(started.get("pid"))
        if ended:
            state["summary"] = ended.get("summary")
        self._states[run] = (stamp, dict(state))
        return state

    def tail(self, run: str, name: str, offset: int = 0, limit: int = 512 * 1024) -> dict:
        """New bytes of live.jsonl or traffic.csv from offset: complete lines only (the next offset)."""
        if name not in (LIVE, "traffic.csv"):
            raise FileNotFoundError(name)
        path = self._path(run) / name
        if not path.is_file():
            return {"offset": 0, "lines": [], "size": 0}
        size = path.stat().st_size
        if offset > size:                               # file replaced: start again
            offset = 0
        with open(path, "rb") as f:
            f.seek(offset)
            data = f.read(limit)
        end = data.rfind(b"\n") + 1                     # complete lines only
        chunk = data[:end].decode("utf-8", errors="replace")
        if name == LIVE:
            lines = []
            for line in chunk.splitlines():
                try:
                    lines.append(json.loads(line))
                except ValueError:
                    pass
        else:
            rows = list(csv.reader(io.StringIO(chunk)))
            if offset == 0 and rows and rows[0] and rows[0][0] == "host_time":
                rows = rows[1:]
            lines = rows
        return {"offset": offset + end, "lines": lines, "size": size}

    def latest_running(self) -> Optional[dict]:
        for run in self.list(limit=10):
            if run["running"]:
                return run
        return None


def pid_alive(pid) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return code.value == 259                                    # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
