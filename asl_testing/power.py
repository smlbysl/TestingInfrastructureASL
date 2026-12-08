"""Power of the DUT: one interface, the bench gives the one it has.

    bench.power.on()
    bench.power.off()
    bench.power.cycle(off_time=1.0)       # off, wait, on
    bench.power.is_on                     # last command (None: not known yet)

    PsuPower(psu)              a power supply: psu.output(True / False) (an instrument driver of the lab)
    ManualPower(manual)        no power supply: the operator switches it (bench.manual, a popup)
    SwitchPower(fn)            anything else: fn(on) (a relay, the simulated device)

The test does not change when a PSU comes: only the bench gives PsuPower instead of ManualPower
(Bench.create_power). Every switch is a note in the trace of the test.
"""

__author__ = "İsmail Baysal"

import time
from typing import Callable, Optional

from asl_testing import trace


class Power:
    def __init__(self):
        self.is_on: Optional[bool] = None

    def on(self) -> None:
        self._switch(True)

    def off(self) -> None:
        self._switch(False)

    def cycle(self, off_time: float = 1.0) -> None:
        """Off, off_time seconds, on."""
        self.off()
        time.sleep(off_time)
        self.on()

    def _switch(self, on: bool) -> None:
        trace.note(f"power {'on' if on else 'off'} ({type(self).__name__})")
        self.switch(on)
        self.is_on = on

    def switch(self, on: bool) -> None:
        """Turns the power on / off; written by each kind."""
        raise NotImplementedError


class PsuPower(Power):
    """A power supply: psu.output(on). Voltage / current limits are set by the bench on the psu itself."""

    def __init__(self, psu):
        super().__init__()
        self.psu = psu

    def switch(self, on: bool) -> None:
        self.psu.output(on)


class ManualPower(Power):
    """No power supply: the operator switches the power (manual.step, e.g. a popup)."""

    def __init__(self, manual, what: str = "the DUT"):
        super().__init__()
        self.manual, self.what = manual, what

    def switch(self, on: bool) -> None:
        self.manual.step(f"Turn {'ON' if on else 'OFF'} the power of {self.what}, then press OK")


class SwitchPower(Power):
    """fn(on) switches the power (a relay, the simulated device)."""

    def __init__(self, fn: Callable[[bool], None]):
        super().__init__()
        self.fn = fn

    def switch(self, on: bool) -> None:
        self.fn(on)
