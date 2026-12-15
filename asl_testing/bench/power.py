"""Power of the DUT: one interface, the bench gives the one it has.

    bench.power.on()
    bench.power.off()
    bench.power.cycle(off_time=1.0)       # off, wait, on
    bench.power.is_on                     # last command (None: not known yet)

    PsuPower(psu, ...)         a power supply (asl_testing/psu/): switches the DUT's outputs, keeps their settings
                               (from the station file [power]); any object with output(on) works too
    ManualPower(manual)        no power supply: the operator switches it (bench.manual, a popup)
    SwitchPower(fn)            anything else: fn(on) (a relay, the simulated device)

The test does not change when a PSU comes: only the bench gives PsuPower instead of ManualPower
(Bench.create_power, or [power] of the station file). Every switch is a note in the trace of the test.

With a supply the test may also change and read the values; what a test changes goes back at its end:

    bench.power.set(voltage=24.0)                 # the switched outputs (or output=2)
    bench.power.set(voltage=12.0, current=0.5, output=2)
    bench.power.measure()                         # {1: Reading(voltage, current)}
    bench.power.psu                               # the supply itself (every output, ovp ...)
"""

__author__ = "İsmail Baysal"

import time
from typing import Callable, Optional

from asl_testing.testing import trace


class Power:
    def __init__(self):
        self.is_on: Optional[bool] = None

    def on(self) -> None:
        self._switch(True)

    def off(self) -> None:
        self._switch(False)

    def ensure_on(self) -> bool:
        """On if it is not known to be on (a precondition): never switches it off. True if it switched it on."""
        if self.read_on() is True:
            return False
        self.on()
        return True

    def read_on(self) -> Optional[bool]:
        """Is the power on? The last command (None: not known); PsuPower asks the supply."""
        return self.is_on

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

    def begin_test(self) -> None:
        """A test begins (the bench calls it)."""

    def end_test(self) -> None:
        """A test ended: put back what it changed."""

    def reset(self) -> None:
        """Clean state before a test (after end_test)."""

    def close(self) -> None:
        """The bench is closed."""


class PsuPower(Power):
    """A power supply: on / off switches its outputs `outputs` (default: psu.output(on), every output).

    defaults: {output: {"voltage": 28.0, "current": 1.5, "ovp": 30.0}} (the station file [power.output.N]),
    written when the power is made. set() changes them during a test; end_test() puts back what the test
    changed (to the values at its start), reset() back to the defaults.
    """

    def __init__(self, psu, outputs: Optional[list[int]] = None, defaults: Optional[dict] = None,
                 off_time: float = 1.0):
        super().__init__()
        self.psu = psu
        self.outputs = list(outputs) if outputs else None
        self.defaults = {int(k): dict(v) for k, v in (defaults or {}).items()}
        self.off_time = off_time
        self.values: dict[int, dict] = {}                   # what is set on the supply now (by us)
        self._start: Optional[dict[int, dict]] = None       # values when the test began
        for out, values in self.defaults.items():
            self._write(out, values)

    def switch(self, on: bool) -> None:
        if self.outputs is None:
            self.psu.output(on)
        else:
            for out in (self.outputs if on else reversed(self.outputs)):
                self.psu.output(on, out)

    def cycle(self, off_time: Optional[float] = None) -> None:
        super().cycle(self.off_time if off_time is None else off_time)

    def read_on(self) -> Optional[bool]:
        if self.is_on is not None:
            return self.is_on
        try:
            outs = self._targets(None)
            return all(self.psu.is_on(out) for out in outs)
        except Exception:
            return None

    def set(self, voltage: Optional[float] = None, current: Optional[float] = None, ovp: Optional[float] = None,
            output: Optional[int] = None) -> None:
        """Changes the values of an output (default: the switched ones); the end of the test puts them back."""
        values = {k: v for k, v in (("voltage", voltage), ("current", current), ("ovp", ovp)) if v is not None}
        for out in self._targets(output):
            trace.note(f"power output {out}: " + ", ".join(f"{k} {v}" for k, v in values.items()))
            self._write(out, values)

    def measure(self, output: Optional[int] = None) -> dict:
        """{output: Reading(voltage, current)} of one output or of the switched ones."""
        return {out: self.psu.measure(out) for out in self._targets(output)}

    # ---------------------------------------------------------------- test window (the bench calls these)

    def begin_test(self) -> None:
        self._start = {out: dict(v) for out, v in self.values.items()}

    def end_test(self) -> None:
        if self._start is not None:
            self._back_to(self._start)
        self._start = None

    def reset(self) -> None:
        self._back_to(self.defaults)

    def close(self) -> None:
        if hasattr(self.psu, "close"):
            self.psu.close()

    # ---------------------------------------------------------------- helpers

    def _targets(self, output: Optional[int]) -> list[int]:
        if output is not None:
            return [output]
        if self.outputs is not None:
            return self.outputs
        return list(range(1, getattr(self.psu, "outputs", 1) + 1))

    def _write(self, out: int, values: dict) -> None:
        if "ovp" in values:
            self.psu.set_ovp(out, values["ovp"])
        if "current" in values:
            self.psu.set_current(out, values["current"])
        if "voltage" in values:
            self.psu.set_voltage(out, values["voltage"])
        self.values.setdefault(out, {}).update(values)

    def _back_to(self, wanted: dict) -> None:
        for out, values in wanted.items():
            changed = {k: v for k, v in values.items() if self.values.get(out, {}).get(k) != v}
            if changed:
                self._write(out, changed)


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
