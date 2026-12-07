"""@spec: the test case information (attribute block) on the test itself.

    @spec(id="TC-EOS-104", title="NFOV komutu sonrası görüş alanı",
          description="This test case verifies that; ...",
          requirements=["EOS-101", "EOS-104"],
          level=Level.HSI, technique=[Technique.EP, Technique.TIMING], kinds=[Kind.NORMAL],
          preconditions=["EOS is OPERATIONAL"], postconditions=["EOS is OPERATIONAL"],
          priority=Priority.HIGH, suite="EOS.FieldOfView", version="1.1",
          history=[Change("1.0", "2026-10-02", "İlk sürüm"),
                   Change("1.1", "2026-11-15", "Süre 300 -> 200 ms", requirement="EOS-104 rev B")])
    def test_nfov_command(comm, dut): ...

Works on pytest functions and on unittest methods. Enum fields also take their text ("HSI", "EP").
An unknown field is a TypeError, so a misspelled field is not lost. Checks of a project (wording of the
description, id pattern ...) are not here: the project appends them to spec.validators, each a function
Spec -> error text or None; spec() raises ValueError with every error.

The pytest plugin adds the requirement marker (pytest -m requirement), the ids as keywords (pytest -k EOS-104)
and writes the spec to report.json. This module does not know pytest.
"""

__author__ = "İsmail Baysal"

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional, Sequence, Union

ATTRIBUTE = "__asl_spec__"


class Level(str, Enum):
    """Test level."""
    LLR = "LLR"                 # low level requirement
    SWI = "SWI"                 # software integration
    HSI = "HSI"                 # hardware / software integration
    SYS = "SYS"                 # system


class Technique(str, Enum):
    """Test design technique."""
    EP = "EP"                                   # equivalence partitioning
    BVA = "BVA"                                 # boundary value analysis
    DOMAIN = "DOMAIN"
    DECISION_TABLE = "DECISION_TABLE"
    STATE_TRANSITION = "STATE_TRANSITION"
    SCENARIO = "SCENARIO"
    COMBINATORIAL = "COMBINATORIAL"
    FUNCTIONAL = "FUNCTIONAL"
    FAULT_INJECTION = "FAULT_INJECTION"
    TIMING = "TIMING"
    ERROR_GUESSING = "ERROR_GUESSING"
    METAMORPHIC = "METAMORPHIC"
    RANDOM = "RANDOM"


class Kind(str, Enum):
    """Normal range or robustness test case."""
    NORMAL = "NORMAL"
    ROBUSTNESS = "ROBUSTNESS"


class Priority(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


@dataclass(frozen=True)
class Change:
    """One entry of the history of a test: version, date, what changed, the requirement revision it follows."""
    version: str
    date: str
    text: str
    requirement: str = ""          # "EOS-104 rev B": the test follows revision B of EOS-104

    def requirement_revision(self) -> Optional[tuple[str, str]]:
        """("EOS-104", "B") from requirement="EOS-104 rev B"; None without a revision."""
        return parse_revision(self.requirement)


def parse_revision(text: str) -> Optional[tuple[str, str]]:
    """"EOS-104 rev B" -> ("EOS-104", "B"); None if the text has no revision."""
    found = re.fullmatch(r"\s*(\S+)\s+rev\.?\s*(\S+)\s*", text or "", re.IGNORECASE)
    return (found.group(1), found.group(2)) if found else None


@dataclass(frozen=True)
class Spec:
    id: str                                         # id of the test case
    title: str = ""
    description: str = ""
    requirements: tuple[str, ...] = ()              # requirement ids; default: (id,)
    level: Optional[Level] = None
    technique: tuple[Technique, ...] = ()
    kinds: tuple[Kind, ...] = ()
    preconditions: tuple[str, ...] = ()             # text for the report; done by dut.ensure / fixtures
    postconditions: tuple[str, ...] = ()
    priority: Optional[Priority] = None
    suite: str = ""                                 # grouping in the report, e.g. "EOS.FieldOfView"
    version: str = ""
    history: tuple[Change, ...] = ()
    author: str = ""
    notes: str = ""
    extra: dict = field(default_factory=dict)       # project fields not above

    def revisions(self) -> dict[str, str]:
        """Requirement id -> revision the test follows (the latest entry of history that names one)."""
        return dict(rev for rev in (c.requirement_revision() for c in self.history) if rev)

    def as_dict(self) -> dict:
        d = {"id": self.id, "title": self.title, "description": self.description,
             "requirements": list(self.requirements)}
        optional = {
            "level": self.level.value if self.level else None,
            "technique": [t.value for t in self.technique],
            "kinds": [k.value for k in self.kinds],
            "preconditions": list(self.preconditions),
            "postconditions": list(self.postconditions),
            "priority": self.priority.value if self.priority else None,
            "suite": self.suite,
            "version": self.version,
            "history": [{k: v for k, v in vars(c).items() if v} for c in self.history],
            "author": self.author,
            "notes": self.notes,
            "extra": self.extra,
        }
        d.update({k: v for k, v in optional.items() if v})
        return d


Text = Union[str, Sequence[str]]


def spec(id: str, title: str = "", description: str = "", requirements: Text = (),
         level: Union[Level, str, None] = None, technique: Sequence[Union[Technique, str]] = (),
         kinds: Sequence[Union[Kind, str]] = (), preconditions: Text = (), postconditions: Text = (),
         priority: Union[Priority, str, None] = None, suite: str = "", version: str = "",
         history: Sequence[Change] = (), author: str = "", notes: str = "",
         extra: Optional[dict] = None) -> Callable:
    """Decorator: attaches a Spec to the test; runs spec.validators."""
    if not id:
        raise ValueError("spec: id is required")
    info = Spec(id=id, title=title, description=description, requirements=_texts(requirements) or (id,),
                level=Level(level) if level else None,
                technique=tuple(Technique(t) for t in _texts(technique)),
                kinds=tuple(Kind(k) for k in _texts(kinds)),
                preconditions=_texts(preconditions), postconditions=_texts(postconditions),
                priority=Priority(priority) if priority else None, suite=suite, version=version,
                history=tuple(history), author=author, notes=notes, extra=dict(extra or {}))
    errors = [e for e in (check(info) for check in spec.validators) if e]
    if errors:
        raise ValueError(f"spec {id}: " + "; ".join(errors))

    def attach(test: Callable) -> Callable:
        setattr(test, ATTRIBUTE, info)
        return test

    return attach


spec.validators: list[Callable[[Spec], Optional[str]]] = []     # checks of the project


def spec_of(test: Callable) -> Optional[Spec]:
    """The Spec of a test function or method, or None."""
    return getattr(test, ATTRIBUTE, None)


def _texts(value) -> tuple:
    if isinstance(value, (str, Enum)):
        return (value,)
    return tuple(value or ())
