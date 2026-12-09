"""Simüle DUT (sim_a ve sim_b istasyonları): donanım yokken DUT'un yerine konuşur. Variant'tan bağımsız
yazılmıştır: modeli doldurur, o variant'ın mesajlarını bench.signals.encoder(...) üretir (A'da 1, B'de 6).

    güç açılınca        açılış (mode 0) -> PBIT (1) -> çalışıyor (2); durum her period'da
    command 1           IBIT (3) -> ibit geçti (1)
    command 2           yeniden başlatma: mode 0'dan tekrar
    mode_req            submode'a yansır; nav_ref.lat nav.lat'a yansır (komutun geldiği görülsün)

Senaryolar (B'de parça senkronizasyonunu göstermek için):
    drop = "status_b3"  bu parça her ikinci çevrimde gönderilmez (eksik grup: complete=False)
    shuffle = True      parçalar karışık sırayla gönderilir (Key senkronizasyonu yine birleştirir)
"""

import random
import threading
import time

from asl_testing import MessageSent
from dev.signals.model import Command, Status


class SimDut:
    period = 0.05
    boot_time = 0.1
    pbit_time = 0.1
    ibit_time = 0.1

    def __init__(self, bench):
        self.bench = bench
        self.adapter = bench.adapter
        self.status = Status()
        self.status.sw_version = b"1.4.2"
        self.status.serial = b"SN-000123"
        self.on = False
        self.fail_pbit = False
        self.drop = ""
        self.shuffle = False
        self.cycle = 0
        self.commands: list = []                            # gelen komutlar (model kopyaları)
        self._since = None
        self._ibit_since = None
        self._ibit = 0
        self._stop = threading.Event()
        self._thread = None
        self._encoder = bench.signals.encoder("status")     # model -> variant'ın durum mesajları
        self._decoder = bench.signals.decoder("command")    # variant'ın komut mesajları -> model

    def attach(self, comm):
        self._thread = threading.Thread(target=self._run, name="SimDut", daemon=True)
        self._thread.start()
        return comm.bus.subscribe(MessageSent, self._on_sent, name="SimDut")

    def power(self, on: bool) -> None:
        self.on = on
        self._since = time.monotonic() if on else None
        self._ibit_since, self._ibit = None, 0

    def reset(self) -> None:
        self.fail_pbit, self.drop, self.shuffle = False, "", False
        self.commands.clear()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()

    # ---------------------------------------------------------------- DUT davranışı

    def mode(self):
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
        command = self._decoder.feed(event.message, event.snapshot())
        if command is None or not self.on:              # komutun tamamı (tetik parçası) gelmedi
            return
        self.commands.append(Command.from_buffer_copy(command))
        if command.command == 1:
            self._ibit_since, self._ibit = time.monotonic(), 0
        elif command.command == 2:
            self._since = time.monotonic()
        self.status.submode = command.mode_req
        self.status.nav.lat = command.nav_ref.lat

    def _fill(self) -> None:
        s = self.status
        s.mode, s.pbit, s.ibit = self.mode()
        s.uptime = int((time.monotonic() - self._since) * 1000)
        s.nav.speed = 12 if s.mode == 2 else 0
        s.nav.heading = (s.nav.heading + 10) % 36000
        s.nav.quality, s.nav.satellites = 2, 9
        for i in range(8):
            s.temps[i] = 250 + i
        for i in range(16):
            s.voltages[i], s.currents[i] = 5000 + i, 100 + i
        for i in range(24):
            s.counters[i] = self.cycle * (i + 1)

    def _run(self) -> None:
        while not self._stop.wait(self.period):
            if not self.on:
                continue
            self._fill()
            self.cycle += 1
            msgs = self._encoder.encode(self.status, key=self.cycle)
            if self.drop and self.cycle % 2 == 0:
                msgs = [m for m in msgs if type(m).__name__ != self.drop]
            if self.shuffle:
                random.shuffle(msgs)
            for msg in msgs:
                self.adapter.inject(msg.channel, msg.pack())
