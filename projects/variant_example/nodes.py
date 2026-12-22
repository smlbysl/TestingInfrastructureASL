"""Simulation: plays the device of every variant (a real desk has no [nodes])."""

__author__ = "İsmail Baysal"

import time

from asl_testing import MessageSent, Node, on


class DeviceNode(Node):
    mode = 2                                # after the start; a mode_req of the test changes it, back after the test
    boot = 0.2                              # seconds in mode 0 after power on

    def on_open(self):
        self._on_since = None
        self.every(0.05, self.play_status)

    def play_status(self):
        if not self.bench.power.is_on:
            self._on_since = None
            return
        if self._on_since is None:
            self._on_since = time.time()
        booting = time.time() - self._on_since < self.boot
        signals = self.bench.signals
        if signals.health is not None:                                                  # in B a message of status too:
            signals.health.play(voltage=28)                                             # its voltage first
        signals.status.play(mode=0 if booting else self.mode, temp=60, serial=123)      # what this variant has of them

    @on("command", MessageSent)
    def command(self, values):
        self.mode = values.mode_req
