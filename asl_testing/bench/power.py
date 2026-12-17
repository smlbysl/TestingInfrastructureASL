"""PsuPower: the power of the DUT on a power supply (asl_testing/psu/), as the bench gives it (bench.power).

    bench.power.on()                              # the switched outputs, in order
    bench.power.off()                             # in reverse order
    bench.power.cycle(off_time=1.0)               # off, wait, on
    bench.power.set(voltage=24.0)                 # the switched outputs (or output=2)
    bench.power.set(voltage=12.0, current=0.5, output=2)
    bench.power.measure()                         # {1: Reading(voltage, current)}
    bench.power.is_on                             # last command (None: not known yet)
    bench.power.psu                               # the supply itself (every output, ovp ...)

The station file gives the supply and its values:

    [power]
    type = "cpx400dp"
    host = "192.168.1.60"
    switch = [1]                                  # outputs on / off switch (default: every output)
    [power.output.1]
    voltage = 28.0
    current = 3.0

open() writes the values of [power.output.N]; it does not switch an output on.
Per test or suite (bench.begin_test / begin_suite: mark(), end_test / end_suite: restore()): before the first set() of
an output in a layer, its voltage and current are read from the supply (and its ovp noted, if known); restore()
writes them back. On / off is not put back.
"""

__author__ = "İsmail Baysal"

import time
from typing import Optional

from asl_testing.psu import Psu, defaults, make_psu, switched


class PsuPower:
    def __init__(self, psu: Psu, outputs: Optional[list[int]] = None, defaults: Optional[dict] = None,
                 off_time: float = 1.0):
        self.psu = psu
        self.outputs = list(outputs) if outputs else None        # None: every output, together
        self.defaults = {int(k): dict(v) for k, v in (defaults or {}).items()}
        self.off_time = off_time
        self.is_on: Optional[bool] = None
        self._ovp = {out: v["ovp"] for out, v in self.defaults.items() if "ovp" in v}   # last ovp written
        self._before: list[dict[int, dict]] = []                # one per open layer (suite, test)

    @classmethod
    def from_station(cls, settings: dict) -> "PsuPower":
        """The power of a [power] section (the supply is not connected yet; PsuError for a wrong section)."""
        psu = make_psu(settings)
        return cls(psu, switched(settings, psu.outputs), defaults(settings), settings.get("off_time", 1.0))

    def open(self) -> None:
        """Writes the values of the station file ([power.output.N]); the outputs stay as they are."""
        for out, values in self.defaults.items():
            self._write(out, values)

    def close(self) -> None:
        """Closes the connection to the supply; the outputs stay as they are."""
        self.psu.close()

    def on(self) -> None:
        self._switch(True)

    def off(self) -> None:
        self._switch(False)

    def cycle(self, off_time: Optional[float] = None) -> None:
        """Off, off_time seconds (default: [power] off_time, 1 s), on."""
        self.off()
        time.sleep(self.off_time if off_time is None else off_time)
        self.on()

    def set(self, voltage: Optional[float] = None, current: Optional[float] = None, ovp: Optional[float] = None,
            output: Optional[int] = None) -> None:
        """Changes the values of an output (default: the switched ones)."""
        values = {k: v for k, v in (("voltage", voltage), ("current", current), ("ovp", ovp)) if v is not None}
        for out in self._targets(output):
            missing = [layer for layer in self._before if out not in layer]
            if missing:
                setting = self.psu.settings(out)
                saved = {"voltage": setting.voltage, "current": setting.current}
                if out in self._ovp:
                    saved["ovp"] = self._ovp[out]
                for layer in missing:
                    layer[out] = dict(saved)
            self._write(out, values)

    def mark(self) -> None:
        """Opens a layer: from now on, an output's values are noted before its first set()."""
        self._before.append({})

    def restore(self) -> None:
        """Closes the last layer: writes back the values of the outputs set() changed in it; on / off stays."""
        before = self._before.pop() if self._before else {}
        for out, values in before.items():
            self._write(out, values)

    def measure(self, output: Optional[int] = None) -> dict:
        """{output: Reading(voltage, current)} of one output or of the switched ones."""
        return {out: self.psu.measure(out) for out in self._targets(output)}

    # ---------------------------------------------------------------- helpers

    def _switch(self, on: bool) -> None:
        if self.outputs is None:
            self.psu.output(on)
        else:
            for out in (self.outputs if on else reversed(self.outputs)):
                self.psu.output(on, out)
        self.is_on = on

    def _targets(self, output: Optional[int]) -> list[int]:
        if output is not None:
            return [output]
        if self.outputs is not None:
            return self.outputs
        return list(range(1, self.psu.outputs + 1))

    def _write(self, out: int, values: dict) -> None:
        if "ovp" in values:
            self.psu.set_ovp(out, values["ovp"])
            self._ovp[out] = values["ovp"]
        if "current" in values:
            self.psu.set_current(out, values["current"])
        if "voltage" in values:
            self.psu.set_voltage(out, values["voltage"])
