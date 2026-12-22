"""The interactive Bench of asl-ui: one asl_testing.ui.bench_worker process, opened and closed from the page.

One owner of the hardware: a session cannot open while a run goes, and a run cannot start while a session is open.
Commands wait up to `wait` seconds; one that takes longer (a manual power step waits for the operator) answers
{"pending": true} and its result shows in the log of the status.
"""

__author__ = "İsmail Baysal"

import collections
import itertools
import json
import subprocess
import threading
import time
from typing import Optional

from asl_testing.ui.runner import Busy


class BenchSession:
    def __init__(self, project, runner):
        self.project = project
        self.runner = runner
        self.proc: Optional[subprocess.Popen] = None
        self.station = ""
        self.run = ""
        self.question = ""
        self.error = ""
        self.log = collections.deque(maxlen=60)         # {t, cmd, ok, text}: what the page did and what came back
        self.stderr = collections.deque(maxlen=80)
        self._ids = itertools.count(1)
        self._pending: dict = {}                        # id -> [Event, answer, cmd]
        self._lock = threading.Lock()
        self._ready = threading.Event()
        # a test run inside this bench (asl_testing.ui.inbench)
        self.testing = False
        self.test_output = collections.deque(maxlen=400)
        self.test_code: Optional[int] = None
        self.test_args: list = []
        self.selection: list = []

    @property
    def is_open(self) -> bool:
        return self.proc is not None and self.proc.poll() is None and self._ready.is_set()

    # ---------------------------------------------------------------- open / close

    def open(self, station: str, timeout: float = 60.0) -> dict:
        with self._lock:
            if self.proc is not None and self.proc.poll() is None:
                raise Busy("the bench is open already")
            if self.runner.status()["busy"]:
                raise Busy("a run is going: the hardware has one owner")
            if station not in self.project.station_names():
                raise ValueError(f"no station {station!r}")
            self.station, self.run, self.error, self.question = station, "", "", ""
            self._ready.clear()
            self.stderr.clear()
            argv = [self.project.python, "-m", "asl_testing.ui.bench_worker", "--root", str(self.project.root),
                    "--station", str(self.project.stations_dir / f"{station}.toml"),
                    "--log-dir", str(self.project.results)]
            self.proc = subprocess.Popen(argv, cwd=self.project.root, env=self.project.env(PYTHONUNBUFFERED="1"),
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         text=True, encoding="utf-8", errors="replace", bufsize=1)
            proc = self.proc
            threading.Thread(target=self._read, args=(proc,), daemon=True).start()
            threading.Thread(target=self._read_err, args=(proc,), daemon=True).start()
        end = time.time() + timeout
        while time.time() < end and not self._ready.is_set() and proc.poll() is None and not self.error:
            time.sleep(0.05)
        if not self._ready.is_set():
            self.close()
            raise RuntimeError(self.error or "the bench did not open: " + " | ".join(list(self.stderr)[-5:]))
        self._note("open", True, f"{station} → {self.run}")
        return {"open": True, "station": station, "run": self.run}

    def close(self, wait: float = 15.0) -> dict:
        proc = self.proc
        if proc is None:
            return {"open": False}
        if self.testing and proc.poll() is None:        # the run inside stops first (its teardowns run)
            try:
                self.request("run_stop", wait=5.0)
            except Exception:                           # noqa: BLE001
                pass
            end = time.time() + wait
            while self.testing and time.time() < end and proc.poll() is None:
                time.sleep(0.1)
        if proc.poll() is None:
            try:
                proc.stdin.write(json.dumps({"cmd": "close"}) + "\n")
                proc.stdin.flush()
                proc.wait(wait)
            except Exception:                           # noqa: BLE001
                proc.kill()
        self.proc = None
        self._ready.clear()
        self.question = ""
        for item in list(self._pending.values()):
            item[0].set()
        self._note("close", True, self.station)
        return {"open": False}

    # ---------------------------------------------------------------- commands

    def request(self, cmd: str, wait: float = 20.0, **args) -> dict:
        if not self.is_open:
            raise ValueError("the bench is not open")
        rid = next(self._ids)
        item = [threading.Event(), None, cmd, False]     # done, answer, command, abandoned
        self._pending[rid] = item
        try:
            self.proc.stdin.write(json.dumps({"id": rid, "cmd": cmd, **args}) + "\n")
            self.proc.stdin.flush()
        except Exception as e:                          # noqa: BLE001
            self._pending.pop(rid, None)
            raise RuntimeError(f"the bench process is gone: {e}") from None
        if not item[0].wait(wait):
            item[3] = True
            if item[0].is_set():                        # answered just now
                self._pending.pop(rid, None)
            return {"pending": True, "id": rid}
        self._pending.pop(rid, None)
        answer = item[1] or {"ok": False, "error": "the bench closed"}
        if not answer.get("ok"):
            raise ValueError(answer.get("error", "failed"))
        return answer.get("result") or {}

    def run_tests(self, tests: Optional[list] = None, keyword: str = "") -> dict:
        """pytest inside the open bench (instead of a run of its own): same selection as Runner.start()."""
        if not self.is_open:
            raise ValueError("the bench is not open")
        if self.testing:
            raise Busy("a run is going inside the bench already")
        args = []
        if keyword:
            args += ["-k", keyword]
        for t in tests or []:
            if not isinstance(t, str) or t.startswith("-"):
                raise ValueError(f"test {t!r}")
            args.append(t)
        self.selection = list(tests or [])
        self.test_output.clear()
        self.test_code = None
        self.test_args = args
        self.testing = True                             # until run_end comes
        try:
            answer = self.request("run", wait=0.5, args=args)
        except Exception:
            self.testing = False
            raise
        return {"in_bench": True, "run": self.run, "argv": args, **({} if answer.get("pending") else answer)}

    def stop_tests(self) -> dict:
        if not self.testing:
            return {"stopped": False}
        self.request("run_stop", wait=5.0)
        return {"stopped": True, "in_bench": True}

    def answer(self, yes: bool) -> dict:
        if not self.is_open:
            raise ValueError("the bench is not open")
        self.proc.stdin.write(json.dumps({"cmd": "answer", "yes": bool(yes)}) + "\n")
        self.proc.stdin.flush()
        self.question = ""
        self._note("answer", True, "yes" if yes else "no")
        return {}

    def status(self) -> dict:
        out = {"open": self.is_open, "station": self.station, "run": self.run, "question": self.question,
               "error": self.error, "log": list(self.log)[-30:], "testing": self.testing}
        if out["open"]:
            try:
                out["bench"] = self.request("status", wait=5.0)
            except Exception as e:                      # noqa: BLE001
                out["bench_error"] = str(e)
        elif self.stderr and self.error:
            out["stderr"] = list(self.stderr)[-20:]
        return out

    # ---------------------------------------------------------------- the worker's output

    def _note(self, cmd: str, ok: bool, text: str) -> None:
        self.log.append({"t": time.time(), "cmd": cmd, "ok": ok, "text": text[:500]})

    def _read(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            event = msg.get("event")
            if event == "ready":
                self.run = msg.get("run", "")
                self._ready.set()
            elif event == "failed":
                self.error = msg.get("error", "failed")
            elif event == "question":
                self.question = msg.get("text", "")
            elif event == "run_begin":
                self.testing = True
                self._note("run", True, " ".join(msg.get("args") or []) or "all tests")
            elif event == "run_output":
                self.test_output.append(str(msg.get("line", "")))
            elif event == "run_end":
                self.test_code = msg.get("code")
                self.testing = False
                self._note("run", self.test_code in (0, 5), f"pytest exit {self.test_code}")
            elif "id" in msg:
                item = self._pending.get(msg["id"])
                if item is not None:
                    item[1] = msg
                    item[0].set()
                    if item[2] != "status":
                        self._note(item[2], bool(msg.get("ok")),
                                   msg.get("error", "") if not msg.get("ok") else json.dumps(msg.get("result"))[:200])
                    if item[3]:                         # answered after the page stopped waiting
                        self._pending.pop(msg["id"], None)
        if self.testing:                                # the process ended in the middle of a run
            self.test_code = self.test_code if self.test_code is not None else 3
            self._note("run", False, "the bench process ended during the run: " + " | ".join(list(self.stderr)[-3:]))
        self._ready.clear()
        self.testing = False

    def _read_err(self, proc: subprocess.Popen) -> None:
        for line in proc.stderr:
            self.stderr.append(line.rstrip("\n"))
