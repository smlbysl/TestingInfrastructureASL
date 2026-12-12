"""Starts and stops a pytest run for asl-ui: one at a time (the hardware has one owner).

The run is a normal pytest process in the project root, the same as a run from VS Code or a terminal; it writes
results/<run>/live.jsonl and the interface follows it from there. While any run is going (started here or
elsewhere) no other run is started.
"""

__author__ = "İsmail Baysal"

import collections
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

PHASE_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")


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
        self._lock = threading.Lock()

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

    def start(self, station: str = "", tests: Optional[list] = None, phase: str = "", strict: bool = False,
              keyword: str = "") -> dict:
        with self._lock:
            if self.running() or self.runs.latest_running():
                raise Busy("a run is going: the hardware has one owner")
            argv = [self.project.python, "-m", "pytest", "-p", "no:cacheprovider", "-q"]
            argv.append(f"--asl-results={self.project.results}")      # where the interface reads the runs
            if station:
                if station not in self.project.station_names():
                    raise ValueError(f"no station {station!r}")
                argv.append(f"--station={station}")
            if phase:
                if not set(phase) <= PHASE_CHARS:
                    raise ValueError(f"phase {phase!r}")
                argv.append(f"--phase={phase}")
            if strict:
                argv.append("--asl-strict")
            if keyword:
                argv += ["-k", keyword]
            for t in tests or []:
                if not isinstance(t, str) or t.startswith("-"):
                    raise ValueError(f"test {t!r}")
                argv.append(t)
            env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
            here = str(Path(__file__).resolve().parents[2])
            env["PYTHONPATH"] = os.pathsep.join(p for p in (here, env.get("PYTHONPATH", "")) if p)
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
        """The run folder whose live.jsonl names our process."""
        if self.proc is None:
            return None
        for run in self.runs.list(limit=5):
            if run.get("pid") == self.proc.pid:
                return run["id"]
        return None
