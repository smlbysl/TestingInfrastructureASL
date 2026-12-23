"""The runs of the log folder (Bench(log_dir=...)): list, results, and the live tail of a run.

A run is a folder <logs>/<date_time>_<station>/ with traffic.csv (and errors.log, spec.csv) that the bench writes:
RX / TX rows of the traffic and the boundary rows RUN_BEGIN / SUITE_BEGIN / TEST_BEGIN / TEST_END <result> /
SUITE_END / RUN_END (direction column), EVENT rows. The interface reads only these files, so a run started by
asl-ui, by VS Code or by hand is followed the same way.

A run is "running" while its traffic.csv has RUN_BEGIN and no RUN_END and the file changed in the last
STALE_S seconds (a run that was killed leaves no RUN_END; it stops counting as running when its file stops growing).
"""

__author__ = "İsmail Baysal"

import csv
import io
import os
import sys
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

TRAFFIC = "traffic.csv"
STALE_S = 30.0
BOUNDARIES = {"RUN_BEGIN", "RUN_END", "SUITE_BEGIN", "SUITE_END", "TEST_BEGIN", "TEST_END", "EVENT_BEGIN", "EVENT_END"}
TRAFFIC_KINDS = ("RX", "TX")                            # the rest of the direction column marks a boundary
RESULTS = ("PASSED", "FAILED", "ERROR", "SKIPPED", "UNKNOWN")


def split_result(text: str) -> tuple[str, str]:
    """ "name PASSED" -> ("name", "PASSED")."""
    name, _, last = text.rpartition(" ")
    return (name, last) if last in RESULTS else (text, "")


def split_station(text: str) -> tuple[str, str]:
    """ "sim_b (variant B)" -> ("sim_b", "B"); without variants the text is the station."""
    m = re.fullmatch(r"(.*) \(variant (.*)\)", text)
    return (m[1], m[2]) if m else (text, "")


class Runs:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._in_test: dict = {}                    # (run, offset) -> test the traffic rows up to there fell in
        self._states: dict = {}                     # run -> ((mtime, size), state): traffic.csv read once per change

    def _path(self, run: str) -> Path:
        path = (self.folder / run).resolve()
        if path.parent != self.folder.resolve() or not path.is_dir():
            raise FileNotFoundError(run)
        return path

    def list(self, limit: int = 50) -> list[dict]:
        if not self.folder.is_dir():
            return []
        found = [p for p in self.folder.iterdir() if p.is_dir() and (p / TRAFFIC).is_file()]
        found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return [self.summary(p.name) for p in found[:limit]]

    def summary(self, run: str) -> dict:
        state = self.state(run)
        folder = self._path(run)
        return {"id": run, **{k: v for k, v in state.items() if k not in ("tests", "times", "packets")},
                "has_report": (folder / "report.html").is_file(), "has_results": (folder / "results.jsonl").is_file()}

    def state(self, run: str) -> dict:
        """What the boundary rows of traffic.csv say: station, started, ended, tests and their results."""
        path = self._path(run) / TRAFFIC
        st = path.stat()
        stamp = (st.st_mtime_ns, st.st_size)
        cached = self._states.get(run)
        if cached and cached[0] == stamp:
            state = dict(cached[1])
        else:
            state = self._read_state(path)
            self._states[run] = (stamp, dict(state))
        state["running"] = state["begun"] and not state["ended"] and time.time() - st.st_mtime < STALE_S
        return state

    def _read_state(self, path: Path) -> dict:
        state = {"station": "", "variant": "", "started": None, "finished": None, "begun": False, "ended": False,
                 "done": 0, "summary": {}, "tests": {}, "current": "", "times": {}, "packets": {}}
        begun_at: dict = {}
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.reader(f):
                if len(row) < 5:
                    continue
                if row[2].startswith(TRAFFIC_KINDS):
                    if state["current"]:
                        counts = state["packets"].setdefault(state["current"], [0, 0])
                        counts[0 if row[2] == "RX" else 1] += 1
                    continue
                if row[2] not in BOUNDARIES:
                    continue
                kind, text = row[2], row[4]
                if kind == "RUN_BEGIN":
                    station, variant = split_station(text)
                    state.update(begun=True, ended=False, station=station, variant=variant, started=row[0])
                elif kind == "RUN_END":
                    state.update(ended=True, finished=row[0], current="")
                elif kind == "TEST_BEGIN":
                    state["current"] = text
                    state["tests"].setdefault(text, "")
                    begun_at[text] = row[0]
                elif kind == "TEST_END":
                    name, result = split_result(text)
                    state["tests"][name] = result or "UNKNOWN"
                    state["times"][name] = (begun_at.get(name, row[0]), row[0])
                    state["done"] += 1
                    state["current"] = ""
        summary: dict = {}
        for result in state["tests"].values():
            if result:
                summary[result] = summary.get(result, 0) + 1
        state["summary"] = summary
        return state

    def report(self, run: str) -> dict:
        """Results of a run: the tests with their result (TEST_END), spec.csv rows, errors.log."""
        path = self._path(run)
        state = self.state(run)
        spec = {}
        if (path / "spec.csv").is_file():
            with open(path / "spec.csv", encoding="utf-8", errors="replace", newline="") as f:
                for row in csv.DictReader(f):
                    spec[row.get("test", "")] = row
        errors = ""
        if (path / "errors.log").is_file():
            errors = (path / "errors.log").read_text(encoding="utf-8", errors="replace")[-200_000:]
        tests = []
        for name, result in state["tests"].items():
            begin, end = state.get("times", {}).get(name, (None, None))
            rx, tx = state.get("packets", {}).get(name, (0, 0))
            tests.append({"name": name, "result": result, "spec": spec.get(name), "begin": begin, "end": end,
                          "duration_s": _seconds(begin, end), "rx": rx, "tx": tx})
        return {"run": self.summary(run), "tests": tests, "errors": errors, "violations": violations(errors)}

    def results(self, run: str) -> dict:
        """results.jsonl of a run (asl_testing.report.record): the steps, checks, rule violations and log lines of
        each test that has ended. {"run": {}, "tests": []} while there is none yet."""
        from asl_testing.report import record
        path = self._path(run)
        if not (path / record.FILE).is_file():
            return {"run": {}, "tests": []}
        meta, tests = record.read(path)
        return {"run": meta, "tests": tests}

    def tail(self, run: str, kind: str, offset: int = 0, limit: int = 512 * 1024) -> dict:
        """New rows of traffic.csv from offset (complete lines only): kind "live" = the boundary rows,
        kind "traffic" = the RX / TX rows."""
        path = self._path(run) / TRAFFIC
        if not path.is_file():
            return {"offset": 0, "lines": [], "size": 0}
        size = path.stat().st_size
        if offset > size:                               # file replaced: start again
            offset = 0
        with open(path, "rb") as f:
            f.seek(offset)
            data = f.read(limit)
        end = data.rfind(b"\n") + 1
        rows = list(csv.reader(io.StringIO(data[:end].decode("utf-8", errors="replace"))))
        if offset == 0 and rows and rows[0] and rows[0][0] == "host_time":
            rows = rows[1:]
        if kind == "live":
            lines = [row for row in rows if len(row) >= 5 and not row[2].startswith(TRAFFIC_KINDS)]
        else:                                           # each RX / TX row gets the test it fell in (9th column)
            current = self._in_test.pop((run, offset), "") if offset else ""
            lines = []
            for row in rows:
                if len(row) < 5:
                    continue
                if row[2] == "TEST_BEGIN":
                    current = row[4]
                elif row[2] == "TEST_END":
                    current = ""
                elif row[2].startswith(TRAFFIC_KINDS):
                    lines.append([*row[:8], current])
            if len(self._in_test) > 64:
                self._in_test.clear()
            self._in_test[(run, offset + end)] = current
        return {"offset": offset + end, "lines": lines, "size": size}

    def latest_running(self) -> Optional[dict]:
        for run in self.list(limit=5):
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


def _seconds(begin, end):
    try:
        return round((datetime.fromisoformat(end) - datetime.fromisoformat(begin)).total_seconds(), 3)
    except (TypeError, ValueError):
        return None


_RULE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:,\d+)?) \w+ RULE (\S+?): (.*) \((fail|error|warn|expected)\)$")


def violations(errors_log: str) -> list:
    """The RULE lines of errors.log: {time (epoch s), key, severity, reason}."""
    out = []
    for line in errors_log.splitlines():
        m = _RULE.match(line.strip())
        if not m:
            continue
        try:
            t = datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S,%f" if "," in m[1] else "%Y-%m-%d %H:%M:%S").timestamp()
        except ValueError:
            t = None
        out.append({"t": t, "key": m[2], "reason": m[3], "severity": m[4]})
    return out
