"""@spec: the requirement information of a test, on the test itself.

    @spec(id="SRS-123", title="Motor mod komutu",
          description="Mod 2 komutu gönderildiğinde cihaz 100 ms içinde mode=2 bildirir.",
          verifies=["SRS-123", "SRS-124"])
    def test_motor_mode(comm): ...

Works on pytest functions and on unittest methods. The pytest plugin adds the requirement marker
(pytest -m requirement), the ids as keywords (pytest -k SRS-123) and writes the spec to report.json.
An unknown field is a TypeError, so a misspelled field is not lost. This module does not know pytest.
"""

__author__ = "İsmail Baysal"

from dataclasses import asdict, dataclass, field
from typing import Callable, Optional, Sequence

ATTRIBUTE = "__asl_spec__"


@dataclass(frozen=True)
class Spec:
    id: str                                         # id of the test case or of its main requirement
    title: str = ""
    description: str = ""
    verifies: tuple[str, ...] = ()                  # requirement ids; default: (id,)
    preconditions: str = ""
    author: str = ""
    notes: str = ""
    extra: dict = field(default_factory=dict)       # project fields not above (spec(..., extra={...}))

    def as_dict(self) -> dict:
        d = asdict(self)
        d["verifies"] = list(self.verifies)
        if not self.extra:
            del d["extra"]
        return d


def spec(id: str, title: str = "", description: str = "", verifies: Sequence[str] = (),
         preconditions: str = "", author: str = "", notes: str = "", extra: Optional[dict] = None) -> Callable:
    """Decorator: attaches a Spec to the test."""
    if not id:
        raise ValueError("spec: id is required")
    if isinstance(verifies, str):
        verifies = (verifies,)
    info = Spec(id=id, title=title, description=description, verifies=tuple(verifies) or (id,),
                preconditions=preconditions, author=author, notes=notes, extra=dict(extra or {}))

    def attach(test: Callable) -> Callable:
        setattr(test, ATTRIBUTE, info)
        return test

    return attach


def spec_of(test: Callable) -> Optional[Spec]:
    """The Spec of a test function or method, or None."""
    return getattr(test, ATTRIBUTE, None)
