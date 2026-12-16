"""A power supply, independent of its model: outputs numbered from 1, voltage / current set and measured.

    psu.set_voltage(1, 28.0)          psu.set_current(1, 1.5)          psu.set_ovp(1, 30.0)
    psu.output(True, 1)               psu.output(False)                # None: every output
    psu.is_on(1)                      psu.measure(1)                   # Reading(voltage, current)
    psu.settings(1)                   # Setting(voltage, current) as set on the supply
    psu.identify()                    psu.close()

A model is one file with one class: @psu_type("cpx400dp") class Cpx400dp(Psu), with its commands (the
_methods below). It is chosen in the station file:

    [power]
    type = "cpx400dp"
    host = "10.0.0.5"                 # transport = "tcp" (default of the model), "serial", "visa"

type is the name of a model of the library (a file asl_testing/psu/<name>.py, found without importing it
anywhere), or "module:Class" for a model written outside the library (a Psu subclass on the Python path):

    type = "lab_psus.my_supply:MySupply"
"""

__author__ = "İsmail Baysal"

import importlib
import inspect
import pkgutil
from dataclasses import dataclass
from typing import Iterable, Optional, Union

from asl_testing.psu.errors import PsuError
from asl_testing.psu.transport import TRANSPORTS, Transport

PSU_TYPES: dict[str, type] = {}


def psu_type(name: str):
    """Registers a model under the name the station file gives in [power] type = ..."""
    def register(cls):
        PSU_TYPES[name] = cls
        cls.type_name = name
        return cls
    return register


@dataclass(frozen=True)
class Reading:
    voltage: float                  # measured at the output (V)
    current: float                  # measured at the output (A)


@dataclass(frozen=True)
class Setting:
    voltage: float                  # set voltage (V)
    current: float                  # current limit (A)


class Psu:
    """Common interface of every power supply. A model writes the _methods; the rest is here."""
    type_name = ""
    outputs = 1                     # number of outputs
    max_voltage = float("inf")      # per output, checked before a command is sent
    max_current = float("inf")
    default_transport = "tcp"
    default_port: Optional[int] = None
    tolerance = 0.011               # a set value read back must be this close (V / A)
    terminator = "\n"               # end of a command / an answer line (see terminator_for)

    def __init__(self, transport: Optional[Transport] = None, verify: bool = True):
        self.transport = transport
        self.verify = verify        # read the setting back after a set

    @classmethod
    def rated(cls, settings: dict) -> tuple[int, float, float]:
        """(outputs, max voltage, max current) of a [power] section, before anything is opened; a model whose
        ratings depend on a setting (model = "GEN60-40") answers from it."""
        return cls.outputs, cls.max_voltage, cls.max_current

    @classmethod
    def terminator_for(cls, kind: Optional[str]) -> str:
        """Line end on a transport kind ("tcp", "serial" ...); a model whose serial protocol ends lines with
        a carriage return answers "\r" for "serial"."""
        return cls.terminator

    # ---------------------------------------------------------------- interface

    def identify(self) -> str:
        return self._identify()

    def set_voltage(self, out: int, volts: float) -> None:
        self._check(out, voltage=volts)
        self._set_voltage(out, float(volts))
        if self.verify:
            self._verify(out, "voltage", float(volts), self._settings(out).voltage)

    def set_current(self, out: int, amps: float) -> None:
        self._check(out, current=amps)
        self._set_current(out, float(amps))
        if self.verify:
            self._verify(out, "current", float(amps), self._settings(out).current)

    def set_ovp(self, out: int, volts: float) -> None:
        """Over-voltage trip point of the output (a model without one: PsuError)."""
        self._check(out)
        self._set_ovp(out, float(volts))

    def output(self, on: bool, out: Optional[int] = None) -> None:
        """Switches one output, or every output (out = None)."""
        if out is None:
            self._output_all(bool(on))
        else:
            self._check(out)
            self._output(out, bool(on))

    def is_on(self, out: int) -> bool:
        self._check(out)
        return self._is_on(out)

    def measure(self, out: int) -> Reading:
        self._check(out)
        return Reading(self._measure_voltage(out), self._measure_current(out))

    def settings(self, out: int) -> Setting:
        self._check(out)
        return self._settings(out)

    def close(self) -> None:
        if self.transport is not None:
            self.transport.close()

    def __str__(self) -> str:
        return f"{self.type_name or type(self).__name__} ({self.transport})" if self.transport else type(self).__name__

    # ---------------------------------------------------------------- a model writes these

    def _identify(self) -> str:
        return type(self).__name__

    def _set_voltage(self, out: int, volts: float) -> None:
        raise NotImplementedError

    def _set_current(self, out: int, amps: float) -> None:
        raise NotImplementedError

    def _set_ovp(self, out: int, volts: float) -> None:
        raise PsuError(f"{self}: no over-voltage protection setting")

    def _output(self, out: int, on: bool) -> None:
        raise NotImplementedError

    def _output_all(self, on: bool) -> None:
        for out in range(1, self.outputs + 1):
            self._output(out, on)

    def _is_on(self, out: int) -> bool:
        raise NotImplementedError

    def _measure_voltage(self, out: int) -> float:
        raise NotImplementedError

    def _measure_current(self, out: int) -> float:
        raise NotImplementedError

    def _settings(self, out: int) -> Setting:
        raise NotImplementedError

    # ---------------------------------------------------------------- helpers

    def _check(self, out: int, voltage: Optional[float] = None, current: Optional[float] = None) -> None:
        if not isinstance(out, int) or not 1 <= out <= self.outputs:
            raise PsuError(f"{self}: no output {out!r} (outputs: 1..{self.outputs})")
        if voltage is not None and not 0 <= voltage <= self.max_voltage:
            raise PsuError(f"{self}: {voltage} V out of range (0..{self.max_voltage} V)")
        if current is not None and not 0 <= current <= self.max_current:
            raise PsuError(f"{self}: {current} A out of range (0..{self.max_current} A)")

    def _verify(self, out: int, what: str, wanted: float, read: float) -> None:
        if abs(read - wanted) > self.tolerance:
            raise PsuError(f"{self}: output {out} {what} set to {wanted}, the supply reads {read}")


# ---------------------------------------------------------------- from the station file

POWER_KEYS = {"type", "transport", "switch", "output", "off_time", "verify"}


def model_names() -> list[str]:
    """Models of the library: the registered ones and the files of asl_testing/psu that are not helpers."""
    import asl_testing.psu as package
    helpers = {"base", "errors", "transport"}
    files = {m.name for m in pkgutil.iter_modules(package.__path__) if m.name not in helpers}
    return sorted(set(PSU_TYPES) | files)


def psu_class(settings: dict) -> type:
    """[power] type = "name" (a model of the library) or "module:Class" (a model anywhere on the Python path)."""
    name = settings.get("type")
    if not isinstance(name, str) or not name:
        raise PsuError(f"[power] type = {name!r}: a model name or \"module:Class\" expected")
    if ":" in name:
        module, _, attr = name.partition(":")
        try:
            cls = getattr(importlib.import_module(module), attr)
        except (ImportError, AttributeError) as error:
            raise PsuError(f"[power] type = {name!r}: {error}") from None
        if not (isinstance(cls, type) and issubclass(cls, Psu)):
            raise PsuError(f"[power] type = {name!r}: not a Psu subclass")
        if not cls.__dict__.get("type_name"):
            cls.type_name = name
        return cls
    if name not in PSU_TYPES and name.replace("_", "").isalnum():
        try:                                           # a model file of the library: psu/<name>.py
            importlib.import_module(f"asl_testing.psu.{name}")
        except ModuleNotFoundError as error:
            if error.name != f"asl_testing.psu.{name}":
                raise
    if name not in PSU_TYPES:
        raise PsuError(f"[power] type = {name!r}: unknown (types: {', '.join(model_names())}, or \"module:Class\")")
    return PSU_TYPES[name]


def check_power(settings: dict) -> list[str]:
    """Problems of a [power] section (nothing is opened)."""
    try:
        cls = psu_class(settings)
    except PsuError as error:
        return [str(error)]
    problems = []
    try:
        outputs, max_voltage, max_current = cls.rated(settings)
    except PsuError as error:
        return [f"[power] {error}"]
    kind = settings.get("transport", cls.default_transport)
    keys = set(POWER_KEYS) | set(getattr(cls, "keys", ()))
    if kind is not None:
        if kind not in TRANSPORTS:
            return [f"[power] transport = {kind!r}: unknown (transports: {', '.join(sorted(TRANSPORTS))})"]
        keys |= set(TRANSPORTS[kind].keys)
        missing = [k for k in TRANSPORTS[kind].required if k not in settings]
        if missing:
            problems.append(f"[power] transport {kind} needs {', '.join(missing)}")
    unknown = set(settings) - keys
    if unknown:
        problems.append(f"[power] {cls.type_name} with {kind} does not take {', '.join(sorted(unknown))} "
                        f"(it takes: {', '.join(sorted(keys))})")
    for out in switched(settings, outputs):
        if not 1 <= out <= outputs:
            problems.append(f"[power] switch: no output {out} (outputs: 1..{outputs})")
    for name, values in (settings.get("output") or {}).items():
        if not str(name).isdigit() or not 1 <= int(name) <= outputs:
            problems.append(f"[power.output.{name}]: no such output (outputs: 1..{outputs})")
            continue
        for key, value in values.items():
            if key not in ("voltage", "current", "ovp"):
                problems.append(f"[power.output.{name}] {key}: voltage, current or ovp expected")
            elif key == "voltage" and not 0 <= value <= max_voltage:
                problems.append(f"[power.output.{name}] voltage {value} out of range (0..{max_voltage})")
            elif key == "current" and not 0 <= value <= max_current:
                problems.append(f"[power.output.{name}] current {value} out of range (0..{max_current})")
    return problems


def switched(settings: dict, outputs: int) -> list[int]:
    """Outputs that bench.power switches: switch = [1, 2] (default: every output)."""
    value = settings.get("switch")
    if value is None:
        return list(range(1, outputs + 1))
    return [value] if isinstance(value, int) else list(value)


def defaults(settings: dict) -> dict[int, dict]:
    """[power.output.N] voltage / current / ovp of the station file: {N: {...}}."""
    return {int(n): dict(values) for n, values in (settings.get("output") or {}).items()}


def make_psu(settings: dict) -> Psu:
    """The supply of a [power] section: its model with its transport (not connected yet)."""
    problems = check_power(settings)
    if problems:
        raise PsuError("; ".join(problems))
    cls = psu_class(settings)
    kind = settings.get("transport", cls.default_transport)
    transport = None
    if kind is not None:
        tcls = TRANSPORTS[kind]
        args = {k: settings[k] for k in tcls.keys if k in settings}
        if "terminator" in inspect.signature(tcls).parameters:
            args.setdefault("terminator", cls.terminator_for(kind))
        if kind == "tcp" and "port" not in args and cls.default_port is not None:
            args["port"] = cls.default_port
        transport = tcls(**args)
    extra = {k: settings[k] for k in getattr(cls, "keys", ()) if k in settings}
    return cls(transport=transport, verify=settings.get("verify", True), **extra)
