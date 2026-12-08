"""Simulated device of the example project (for the sim bench): powers up, runs PBIT, answers IBIT.

    device = SimDevice(adapter)          # FakeHttpComAdapter
    device.attach(comm)                  # listens to dut_cmd (IBIT)
    device.power(True)                   # boots: silent, BOOTING, PBIT, OPERATIONAL (dut_status every period)
    device.fail_pbit = True              # the next power up ends in FAULT
    device.silent = True                 # stops the heartbeat (LOST)
    device.close()

Off by default, so tests without a DUT see no traffic from it.
"""

__author__ = "İsmail Baysal"

import threading
import time

from asl_testing import Direction, MessageSent
from projects.example_project.dut import CMD_ID, DEVICE, HOST, IBIT, STATUS_ID
from projects.example_project.messages import dut_cmd, dut_status


class SimDevice:
    period = 0.02
    boot_delay = 0.02           # silent after power on
    booting = 0.04              # mode 0
    pbit_time = 0.04            # mode 1
    ibit_time = 0.04            # mode 3

    def __init__(self, adapter):
        self.adapter = adapter
        self.fail_pbit = False
        self.silent = False
        self._on_since = None
        self._ibit_since = None
        self._ibit = 0
        self._stop = threading.Event()
        self._thread = None

    def attach(self, comm):
        """Listens to the commands; returns the subscription (the bench keeps it)."""
        self._thread = threading.Thread(target=self._run, name="SimDevice", daemon=True)
        self._thread.start()
        return comm.bus.subscribe(MessageSent, self._on_sent, name="SimDevice")

    def power(self, on: bool) -> None:
        self._on_since = time.monotonic() if on else None
        self._ibit_since, self._ibit, self.silent = None, 0, False

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()

    def _on_sent(self, event) -> None:
        msg = event.message
        if isinstance(msg, dut_cmd) and msg.messageId == CMD_ID and event.snapshot().command == IBIT:
            self._ibit_since, self._ibit = time.monotonic(), 0

    def status(self):
        """(mode, pbit, ibit) now; None while silent."""
        if self._on_since is None or self.silent:
            return None
        t = time.monotonic() - self._on_since - self.boot_delay
        if t < 0:
            return None
        if t < self.booting:
            return 0, 0, 0
        if t < self.booting + self.pbit_time:
            return 1, 0, 0
        if self.fail_pbit:
            return 7, 2, 0
        if self._ibit_since is not None:
            if time.monotonic() - self._ibit_since < self.ibit_time:
                return 3, 1, 0
            self._ibit_since, self._ibit = None, 1
        return 2, 1, self._ibit

    def _run(self) -> None:
        tx = dut_status(DEVICE, HOST, STATUS_ID, direction=Direction.TX)
        while not self._stop.wait(self.period):
            status = self.status()
            if status is None:
                continue
            tx.mode, tx.pbit, tx.ibit = status
            self.adapter.inject(tx.channel, tx.pack())
