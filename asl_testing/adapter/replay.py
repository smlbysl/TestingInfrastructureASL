"""ReplayAdapter: gives back the received packets of a recorded run (traffic.csv of Bench(log_dir=...)).

    # stations/replay_fault.toml
    [interfaces]
    "rs422.p0"    = { via = "replay" }
    "ethernet.p1" = { via = "replay", recorded = "ethernet.p9" }   # the channel had another name in the recording
    [replay]
    file  = "records/2026-12-18_08-00-18_lab1/traffic.csv"         # relative: to the station's folder
    speed = 1.0                                                     # 2.0 twice as fast, 0 all at once

Per test: when a test starts (bench.begin_test), the RX packets between the TEST_BEGIN and TEST_END lines of the same
test in the recording are played, with the time gaps of the recording (divided by speed), on the channels of the
lines. So the order of the tests does not matter and one test can be run alone. A test is found by its full name
(pytest node id / unittest id); if the names differ (another folder), by its last part (the function name) when that
is unique in the recording. A test with no recording plays nothing (a warning in the log). What is left unplayed at
the end of the test is dropped. Between the tests nothing is played.

What the test sends goes nowhere: a log line ("REPLAY TX ...") and no time. RX-INVALID and RX-UNKNOWN lines are played
as they are (the frame decides again what they are).
"""

__author__ = "İsmail Baysal"

import csv
import logging
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Optional, Union

from asl_testing.adapter.base import Adapter, AdapterError, Polled, Received
from asl_testing.channel.channel import Channel

RX_KINDS = ("RX", "RX-INVALID", "RX-UNKNOWN")


def _seconds(text: str) -> float:
    from datetime import datetime
    return datetime.fromisoformat(text).timestamp()


def read_recording(path: Union[str, Path]) -> dict[str, list[tuple[float, str, bytes]]]:
    """test name -> [(seconds after its TEST_BEGIN, recorded channel name, bytes)] of the RX lines of traffic.csv."""
    tests: dict[str, list] = {}
    current: Optional[str] = None
    start = 0.0
    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            kind = row["direction"]
            if kind == "TEST_BEGIN":
                current, start = row["message"], _seconds(row["host_time"])
                tests[current] = []
            elif kind == "TEST_END":
                current = None
            elif kind in RX_KINDS and current is not None:
                tests[current].append((_seconds(row["host_time"]) - start, row["channel"],
                                       bytes.fromhex(row["data"])))
    return tests


class ReplayAdapter(Adapter):
    host_clock = True
    line_keys = ("recorded",)
    path_settings = ("file",)               # a station resolves it relative to its file

    def __init__(self, lines: dict[Channel, dict], *, file: Union[str, Path], speed: float = 1.0,
                 manual: bool = False, poll_interval: float = 0.002, log=None):
        super().__init__(lines, manual=manual, poll_interval=poll_interval, log=log or logging.getLogger(__name__))
        for channel, line in self.lines.items():
            unknown = set(line) - set(self.line_keys)
            if unknown:
                raise ValueError(f"{channel}: unknown replay line settings {sorted(unknown)} (known: recorded)")
        if speed < 0:
            raise ValueError("replay speed is 0 (all at once) or more")
        self.file = Path(file)
        self.speed = speed
        try:
            self.tests = read_recording(self.file)
        except OSError as error:
            raise ValueError(f"replay file {self.file}: {error}") from None
        self._by_recorded = {line.get("recorded", channel.name): channel for channel, line in self.lines.items()}
        self._lock = threading.Lock()
        self._due: dict[Channel, list[tuple[float, bytes]]] = defaultdict(list)    # (monotonic time, bytes)

    # ---------------------------------------------------------------- the test

    def find(self, name: str) -> Optional[str]:
        """The recorded test of a test name: the same name, else the same last part if only one has it."""
        if name in self.tests:
            return name
        last = _last_part(name)
        same = [t for t in self.tests if _last_part(t) == last]
        return same[0] if len(same) == 1 else None

    def begin_test(self, name: str) -> None:
        recorded = self.find(name)
        with self._lock:
            self._due.clear()
            if recorded is None:
                self.log.warning("REPLAY: no recording for %s in %s", name, self.file)
                return
            now = time.monotonic()
            count = 0
            for offset, channel_name, data in self.tests[recorded]:
                channel = self._by_recorded.get(channel_name)
                if channel is None:
                    continue                                    # a channel this adapter does not carry
                at = now + (offset / self.speed if self.speed else 0.0)
                self._due[channel].append((at, data))
                count += 1
        self.log.info("REPLAY: %s: %d packets from %s", name, count, recorded)

    def end_test(self, name: str) -> None:
        with self._lock:
            left = sum(len(v) for v in self._due.values())
            self._due.clear()
        if left:
            self.log.info("REPLAY: %s ended, %d recorded packets not played", name, left)

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        self.line(channel)
        self.log.info("REPLAY TX %s: %s (not sent)", channel, wire.hex(" "))
        return None

    def receive(self, channel) -> Polled:
        self.line(channel)
        now = time.monotonic()
        with self._lock:
            queue = self._due.get(channel)
            if not queue:
                return Polled([])
            ready = [data for at, data in queue if at <= now]
            if ready:
                del queue[:len(ready)]
        wall = time.time()
        return Polled([Received(data, wall) for data in ready])

    def flush(self) -> None:
        """Nothing waits outside a test."""


def _last_part(name: str) -> str:
    return name.replace("::", ".").rsplit(".", 1)[-1]
