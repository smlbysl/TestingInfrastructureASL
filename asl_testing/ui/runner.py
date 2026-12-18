"""Starts and stops a pytest run for asl-ui: one at a time (the hardware has one owner).

The run is a normal pytest process in the project root, the same as a run from VS Code or a terminal; its bench
writes <logs>/<run>/traffic.csv and the interface follows it from there. While any run is going (started here or
elsewhere) no other run is started.

The selected station is given as ASL_STATION (the path of its file) and the log folder as ASL_LOG_DIR: a conftest
that reads them runs on that station (Bench(os.environ.get("ASL_STATION", STATION), ..., log_dir=...)); one that
does not runs on its own station, and the interface still follows the newest run folder.
"""

__author__ = "İsmail Baysal"

import collections
import signal
import subprocess
import sys
import threading
import time
from typing import Optional

class Busy(RuntimeError):
    """A run is going already."""


class Runner:
    def __init__(self, project, runs):
        self.project = project
        self.runs = runs
        self.proc: Optional[subprocess.Popen] = None
        self.argv: list[str] = []
        self.started: Optional[float] = None
        self.output = collections.deque(maxlen=400)      # last lines of the pytest output
        self.returncode: Optional[int] = None
        self.selection: list = []                          # node ids / paths given to the last run ([] = all)
        self._lock = threading.Lock()

    def total(self, tests: list, run: Optional[str] = None) -> int:
        """How many of the collected tests the run selected (all of them for a run not started here)."""
        if not self.selection or self._my_run() != run:
            return len(tests)
        return sum(1 for t in tests if any(t["id"] == s or t["id"].startswith(s.rstrip("/") + ("::" if s.endswith(".py") else "/"))
                                           for s in self.selection))

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def status(self) -> dict:
        mine = self.running()
        other = None if mine else self.runs.latest_running()
        return {
            "busy": mine or other is not None,
            "owner": "ui" if mine else ("external" if other else "idle"),
            "pid": self.proc.pid if mine else (other or {}).get("pid"),
            "run": (other or {}).get("id") if other else self._my_run(),
            "argv": self.argv if mine else [],
            "returncode": self.returncode,
            "output": list(self.output)[-60:],
        }

    def start(self, station: str = "", tests: Optional[list] = None, keyword: str = "", **_ignored) -> dict:
        with self._lock:
            if self.running() or self.runs.latest_running():
                raise Busy("a run is going: the hardware has one owner")
            argv = [self.project.python, "-m", "pytest", "-p", "no:cacheprovider", "-q"]
            extra = {"ASL_LOG_DIR": str(self.project.results), "PYTHONUNBUFFERED": "1"}
            if station:
                if station not in self.project.station_names():
                    raise ValueError(f"no station {station!r}")
                extra["ASL_STATION"] = str(self.project.stations_dir / f"{station}.toml")
            if keyword:
                argv += ["-k", keyword]
            for t in tests or []:
                if not isinstance(t, str) or t.startswith("-"):
                    raise ValueError(f"test {t!r}")
                argv.append(t)
            self.selection = list(tests or [])
            env = self.project.env(**extra)
            flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
            self.output.clear()
            self.returncode = None
            self.proc = subprocess.Popen(argv, cwd=self.project.root, env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                         creationflags=flags)
            self.argv = argv[1:]
            self.started = time.time()
            threading.Thread(target=self._read, args=(self.proc,), daemon=True, name="asl-ui-run").start()
            return {"pid": self.proc.pid, "argv": self.argv}

    def stop(self, wait: float = 15.0) -> dict:
        """Asks pytest to stop like Ctrl+C (teardown runs, the bench closes); kills it after wait seconds."""
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return {"stopped": False}
        try:
            proc.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT)
        except (OSError, ValueError):
            proc.terminate()

        def killer():
            try:
                proc.wait(wait)
            except subprocess.TimeoutExpired:
                proc.kill()
        threading.Thread(target=killer, daemon=True).start()
        return {"stopped": True}

    def _read(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            self.output.append(line.rstrip("\n"))
        self.returncode = proc.wait()

    def _my_run(self) -> Optional[str]:
        """The newest run folder made after our process started."""
        if self.proc is None or self.started is None or not self.runs.folder.is_dir():
            return None
        found = [p for p in self.runs.folder.iterdir()
                 if p.is_dir() and (p / "traffic.csv").is_file() and p.stat().st_ctime >= self.started - 1]
        return max(found, key=lambda p: p.stat().st_ctime).name if found else None
