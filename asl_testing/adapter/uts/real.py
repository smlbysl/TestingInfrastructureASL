"""RealUtsAdapter: the adapter of the real UTS; everything of UTS is here (no wrapper from outside).

A station names it with via = "httpcom"; [httpcom] holds only its settings:

    [httpcom]
    exe = "D:/other/HttpCom.exe"    # default: asl_testing/adapter/uts/service/ (EXE_NAME); relative: to the station
    ini = "D:/other/HttpCom.ini"    # default: the same folder (INI_NAME)
    start = true                    # start UTS if it does not answer (false: AdapterError instead)
    start_timeout = 10.0            # seconds UTS may take to answer after it is started
    stop_at_close = false           # stop the exe the adapter started when the bench closes
    poll_interval = 0.005           # and the other settings of UtsAdapter (timeout, manual, time_unit)
    [httpcom.client]                # free settings for make_wrapper() (address, port ...)

open() (comm.open(), bench.open()) does, in this order; a desk that is right already is not touched:

    1. wrapper    self.wrapper = make_wrapper()
    2. service    UTS does not answer (is_ready()) and there is an exe: start it, wait until it answers
    3. INI        the INI made from the lines (ini_text) differs from the file: write it, restart UTS
    4. config     per line with config = {...}: read it, write only the keys that differ, one log line per channel
    5. reading    flush, reading threads (the Adapter base)

TO DO (local AI, the user's knowledge; marked "TODO" below): make_wrapper, is_ready, ini_text, and the requests
post, get, read_config, write_config, read_filter, write_filter. The order, the comparisons, the logs and the errors
are here and tested with a fake (tests/test_real_uts_adapter.py). Until ini_text is written the INI step is skipped.
"""

__author__ = "İsmail Baysal"

import subprocess
import time
from pathlib import Path
from typing import Optional, Union

from asl_testing.adapter.base import AdapterError
from asl_testing.adapter.uts import service
from asl_testing.adapter.uts.adapter import UtsAdapter
from asl_testing.channel.channel import Channel


class RealUtsAdapter(UtsAdapter):
    path_settings = ("exe", "ini")          # a station resolves these relative to its file

    def __init__(self, lines: dict[Channel, dict], *, exe: Union[str, Path, None] = None,
                 ini: Union[str, Path, None] = None, start: bool = True, start_timeout: float = 10.0, stop_at_close: bool = False,
                 client: Optional[dict] = None, **settings):
        super().__init__(lines, **settings)
        self.exe = Path(exe) if exe is not None else service.default_exe()
        self.ini = Path(ini) if ini is not None else service.default_ini()
        self.start = start
        self.start_timeout = start_timeout
        self.stop_at_close = stop_at_close
        self.client = dict(client or {})
        self.wrapper = None
        self._process: Optional[subprocess.Popen] = None        # the exe this adapter started

    # ---------------------------------------------------------------- open / close

    def connect(self) -> None:
        self.wrapper = self.make_wrapper()
        self._ensure_running()
        self._apply_ini()
        self._apply_configs()

    def disconnect(self) -> None:
        if self.stop_at_close:
            self.stop_service()

    def _ensure_running(self) -> None:
        if self.is_ready():
            return
        if not self.start:
            raise AdapterError("UTS does not answer (start = false: the adapter does not start it)")
        if self.exe is None:
            raise AdapterError("UTS does not answer and no exe is known (put it in asl_testing/adapter/uts/service/ "
                               "or give [httpcom] exe)")
        self.start_service()

    def start_service(self) -> None:
        """Starts the exe and waits until UTS answers (start_timeout); AdapterError if it does not."""
        if self.exe is None or not self.exe.exists():
            raise AdapterError(f"UTS exe not found: {self.exe}")
        self.log.info("UTS: starting %s", self.exe)
        self._process = subprocess.Popen([str(self.exe)], cwd=str(self.exe.parent))
        deadline = time.monotonic() + self.start_timeout
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise AdapterError(f"UTS exe ended at start (exit code {self._process.returncode})")
            if self.is_ready():
                self.log.info("UTS: answers")
                return
            time.sleep(0.2)
        raise AdapterError(f"UTS does not answer {self.start_timeout} s after the start of {self.exe}")

    def stop_service(self) -> None:
        """Stops the exe this adapter started (an exe started by someone else is not touched)."""
        if self._process is None:
            return
        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self.log.info("UTS: stopped")
        self._process = None

    def _apply_ini(self) -> None:
        if self.ini is None:
            return
        old = self.ini.read_text(encoding="utf-8") if self.ini.exists() else ""
        try:
            new = self.ini_text(old)
        except NotImplementedError:
            self.log.info("UTS INI: not checked (ini_text is not written yet)")
            return
        if new == old:
            self.log.info("UTS INI: up to date")
            return
        if self._process is None and self.is_ready():
            raise AdapterError(f"UTS INI {self.ini} must change, but UTS runs and was not started by the adapter: "
                               f"close UTS and open again (the adapter then writes the INI and starts it)")
        self.ini.write_text(new, encoding="utf-8")
        self.log.info("UTS INI: written %s", self.ini)
        if self._process is not None:
            self.stop_service()
        self.start_service()

    def _apply_configs(self) -> None:
        for channel, line in self.lines.items():
            wanted = line.get("config") or {}
            if not wanted:
                continue
            path, interface = self._interface(channel)
            current = self.read_config(path, interface)
            changed = {key: value for key, value in wanted.items() if current.get(key) != value}
            if not changed:
                self.log.info("UTS config %s: up to date", channel)
                continue
            self.write_config(path, interface, changed)
            self.log.info("UTS config %s: %s", channel,
                          ", ".join(f"{k} {current.get(k)!r} -> {v!r}" for k, v in changed.items()))

    # ---------------------------------------------------------------- TODO (local AI)

    def make_wrapper(self):
        """TODO: import the ApiWrapper (script object) from asl_testing/adapter/uts/service/ and make it;
        self.client holds [httpcom.client] (address, port ...)."""
        raise NotImplementedError("RealUtsAdapter.make_wrapper: import and make the ApiWrapper (local AI)")

    def is_ready(self) -> bool:
        """TODO: True if UTS answers (a cheap request through self.wrapper); False on a connection error."""
        raise NotImplementedError("RealUtsAdapter.is_ready (local AI)")

    def ini_text(self, current: str) -> str:
        """TODO: the INI text UTS needs for self.lines (protocol, interface and line settings), made from the current
        text (keep what the lines do not set). Equal to current: nothing changes."""
        raise NotImplementedError

    def post(self, path: str, interface: int, body: dict, timeout: float) -> dict:
        """TODO: self.wrapper.set_protocol_type(path); status, header, answer = self.wrapper.post(interface, body);
        return self.answer(status, answer)."""
        raise NotImplementedError("RealUtsAdapter.post (local AI)")

    def get(self, path: str, interface: int, timeout: float) -> dict:
        """TODO: like post with self.wrapper.get_messages(interface)."""
        raise NotImplementedError("RealUtsAdapter.get (local AI)")
