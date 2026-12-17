"""Manual steps: a yes / no question to the operator, and the power of a desk without a power supply.

    manual.ask("Switch the device on. Is it on?")    # True / False
    manual.use(my_popup)                              # your own window: my_popup(question) -> bool (conftest)

The default is a tkinter yes / no window (in Python, also on Windows). Without a display it raises and says to
call manual.use(...). ManualPower is bench.power when the station has no [power]: on() / off() / cycle() ask the
operator; "no" fails the test (AssertionError: FAILED; in a fixture pytest shows an ERROR).
"""

__author__ = "İsmail Baysal"

from typing import Callable, Optional

_ask: Optional[Callable[[str], bool]] = None


def use(fn: Optional[Callable[[str], bool]]) -> None:
    """The function that asks the operator (None: the default tkinter window)."""
    global _ask
    _ask = fn


def ask(question: str) -> bool:
    """Asks the operator; True for yes."""
    if _ask is not None:
        return bool(_ask(question))
    return _tk_ask(question)


def _tk_ask(question: str) -> bool:
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
    except Exception as error:
        raise RuntimeError(f"manual step {question!r}: no window can be opened ({error}); "
                           f"give one with asl_testing.bench.manual.use(fn)") from None
    try:
        root.withdraw()
        root.attributes("-topmost", True)
        return bool(messagebox.askyesno("Manual step", question, parent=root))
    finally:
        root.destroy()


class ManualPower:
    """bench.power without a power supply: the operator switches the device; set / measure are not possible."""

    off_time = 0.0
    outputs = None

    def __init__(self):
        self.is_on: Optional[bool] = None

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def on(self) -> None:
        self._step("Switch the power of the device ON. Is it on?", True)

    def off(self) -> None:
        self._step("Switch the power of the device OFF. Is it off?", False)

    def cycle(self, off_time: Optional[float] = None) -> None:
        self.off()
        self.on()

    def set(self, *args, **kwargs) -> None:
        raise NotImplementedError("bench.power.set(): the station has no [power] (manual power: on / off only)")

    def measure(self, *args, **kwargs) -> dict:
        raise NotImplementedError("bench.power.measure(): the station has no [power] (manual power: on / off only)")

    def mark(self) -> None:
        pass

    def restore(self) -> None:
        pass

    def _step(self, question: str, on: bool) -> None:
        if not ask(question):
            raise AssertionError(f"manual step: {question} -> no")
        self.is_on = on
