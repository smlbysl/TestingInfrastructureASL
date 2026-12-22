"""Simulation: plays the device of any variant, through bench.signals (a real desk has no [nodes])."""

__author__ = "İsmail Baysal"

import time

from asl_testing import MessageSent, Node, on
from projects.variant_example.header import ProjectBase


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
        self.device_sends(self.bench.signals.status, mode=0 if booting else self.mode, temp=60)

    def device_sends(self, msg, **values) -> None:
        """A packet like msg arrives with these values, as if the device had sent it."""
        packet = msg.snapshot()
        for name, value in values.items():
            setattr(packet, name, value)
        self.bench.adapters.adapter_of(msg.channel).inject(msg.channel, bytes(packet))

    @on(ProjectBase, MessageSent)
    def command(self, values):
        if hasattr(values, "mode_req"):
            self.mode = int(values.mode_req)
