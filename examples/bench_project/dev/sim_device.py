"""Simüle DUT (sim istasyonu ve hand-sim bench'i): donanım yokken DUT'un yerine konuşur.

    güç açılınca        açılış (mode 0) -> PBIT (1) -> çalışıyor (2); ctrl_status her period'da
    ctrl_command 1      IBIT (3) -> geçti
    data_request        data_report (item, value = item * 1000)
    clock_tick          clock_ack (aynı zaman)
    poll_period         bus_poll ile sensöre sorar (sensör düğümü cevaplar)

Gelenleri bench'in gönderdiklerinden (MessageSent) görür, cevabı adaptöre inject eder (FakeHttpComAdapter).
"""

import threading
import time

from asl_testing import Direction, MessageSent
from asl_testing.adapter.base import Adapter
from dev.messages import bus_poll, clock_ack, clock_tick, ctrl_command, ctrl_status, data_report, data_request


class SimDut:
    period = 0.05
    boot_time = 0.1
    pbit_time = 0.1
    ibit_time = 0.1
    poll_period = 0.2

    def __init__(self, adapter: Adapter):
        self.adapter = adapter
        self.on = False
        self.fail_pbit = False
        self.polls = 0
        self._since = None
        self._ibit_since = None
        self._ibit = 0
        self._stop = threading.Event()
        self._thread = None
        tx = {"direction": Direction.TX}            # cihaz tarafı: RX mesajlarını o gönderir
        self._status, self._poll = ctrl_status(**tx), bus_poll(**tx)
        self._report, self._ack = data_report(**tx), clock_ack(**tx)

    def attach(self, comm):
        self._thread = threading.Thread(target=self._run, name="SimDut", daemon=True)
        self._thread.start()
        return comm.bus.subscribe(MessageSent, self._on_sent, name="SimDut")

    def power(self, on: bool) -> None:
        self.on = on
        self._since = time.monotonic() if on else None
        self._ibit_since, self._ibit = None, 0

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()

    def send(self, msg) -> None:
        self.adapter.inject(msg.channel, msg.pack())

    def mode(self):
        if not self.on:
            return None
        t = time.monotonic() - self._since
        if t < self.boot_time:
            return 0, 0, 0
        if t < self.boot_time + self.pbit_time:
            return 1, 0, 0
        if self.fail_pbit:
            return 7, 2, 0
        if self._ibit_since is not None:
            if time.monotonic() - self._ibit_since < self.ibit_time:
                return 3, 1, 0
            self._ibit_since, self._ibit = None, 1
        return 2, 1, self._ibit

    def _on_sent(self, event) -> None:
        if not self.on:
            return
        msg, values = event.message, event.snapshot()
        if isinstance(msg, ctrl_command) and values.command == 1:
            self._ibit_since, self._ibit = time.monotonic(), 0
        elif isinstance(msg, data_request):
            self._report.item, self._report.value = values.item, values.item * 1000
            self.send(self._report)
        elif isinstance(msg, clock_tick):
            self._ack.time = values.time
            self.send(self._ack)

    def _run(self) -> None:
        status, poll = self._status, self._poll
        last_poll = 0.0
        while not self._stop.wait(self.period):
            mode = self.mode()
            if mode is None:
                continue
            status.mode, status.pbit, status.ibit = mode
            self.send(status)
            if mode[0] == 2 and time.monotonic() - last_poll >= self.poll_period:
                last_poll = time.monotonic()
                poll.sensor = self.polls % 3
                self.polls += 1
                self.send(poll)

