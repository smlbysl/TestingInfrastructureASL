"""Manual steps: what the operator does or sees during a test (a popup, or the console).

    manual = Manual(ask=popup_ok, confirm=popup_yes_no)     # the project's popups (not part of asl_testing)
    manual.step("Connect the loopback cable")               # shows the text, waits for OK
    assert manual.verify("Is the LED green?")               # Yes / No; the answer is a check in the trace

The bench gives one (bench.manual, Bench.create_manual): a lab with popups, the console by default, an automatic
operator in simulation (Manual.auto()). Every step and answer is in the trace of the test.
"""

__author__ = "İsmail Baysal"

from typing import Callable, Optional

from asl_testing.testing import trace


def _console_ok(text: str) -> None:
    input(f"\n[MANUAL] {text}  (Enter) ")


def _console_yes_no(question: str) -> bool:
    return input(f"\n[MANUAL] {question}  [y/n] ").strip().lower() in ("y", "yes", "e", "evet")


class Manual:
    def __init__(self, ask: Optional[Callable[[str], None]] = None,
                 confirm: Optional[Callable[[str], bool]] = None):
        """ask(text): shows the text, returns when the operator presses OK; confirm(question) -> True for Yes.
        Not given: the console (pytest needs -s for input)."""
        self.ask = ask or _console_ok
        self.confirm = confirm or _console_yes_no

    @classmethod
    def auto(cls, answer: bool = True) -> "Manual":
        """An operator that presses OK at once and always answers `answer` (simulation, unattended runs)."""
        return cls(ask=lambda text: None, confirm=lambda question: answer)

    def step(self, text: str) -> None:
        """An action of the operator; returns when it is done (OK)."""
        trace.note(f"manual step: {text}")
        self.ask(text)

    def verify(self, question: str) -> bool:
        """A check by the operator: True for Yes. Recorded as a check (No: failed); the test decides what to do."""
        answer = bool(self.confirm(question))
        trace.check(f"manual: {question}", answer, "" if answer else "operator answered No")
        return answer
