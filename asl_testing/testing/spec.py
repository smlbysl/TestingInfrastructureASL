"""@spec: the test case information (attribute block) on the test itself.

    @spec(title="Mod komutu sonrası durum",
          description="This test case verifies that; ...",
          requirements=["SRS-101", "SRS-104"],
          level=Level.HSI, technique=[Technique.EP, Technique.TIMING], kinds=[Kind.NORMAL],
          preconditions=["DUT is OPERATIONAL"], postconditions=["DUT is OPERATIONAL"],
          priority=Priority.HIGH, suite="DEV.Modes", version="1.1",
          history=[Change("1.0", "2026-10-02", "İlk sürüm"),
                   Change("1.1", "2026-11-15", "Süre 300 -> 200 ms", requirement="SRS-104 rev B")])
    def test_tc004_mode_command(comm, dut): ...

id: not written; derived from the file and the function: test_dev_modes.py::test_tc004_... -> DEV_MODES-TC004
(tc_id()). A test whose name has no tcNNN keeps id="..." if given, else its pytest node id.
kinds default NORMAL, priority default MEDIUM.

Works on pytest functions and on unittest methods. Enum fields also take their text ("HSI", "EP").
An unknown field is a TypeError, so a misspelled field is not lost. Checks of a project (wording of the
description, id pattern ...) are not here: the project appends them to spec.validators, each a function
Spec -> error text or None; spec() raises ValueError with every error. asl_testing.testing.strict.enable() appends
the checks of the test standard (STRICT_VALIDATORS below).

The pytest plugin adds the requirement marker (pytest -m requirement), the ids as keywords (pytest -k SRS-104)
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
    requirement: str = ""          # "SRS-104 rev B": the test follows revision B of SRS-104

    def requirement_revision(self) -> Optional[tuple[str, str]]:
        """("SRS-104", "B") from requirement="SRS-104 rev B"; None without a revision."""
        return parse_revision(self.requirement)


def parse_revision(text: str) -> Optional[tuple[str, str]]:
    """"SRS-104 rev B" -> ("SRS-104", "B"); None if the text has no revision."""
    found = re.fullmatch(r"\s*(\S+)\s+rev\.?\s*(\S+)\s*", text or "", re.IGNORECASE)
    return (found.group(1), found.group(2)) if found else None


@dataclass(frozen=True)
class Spec:
    id: str = ""                                    # id of the test case; empty: tc_id() of the test
    title: str = ""
    description: str = ""
    requirements: tuple[str, ...] = ()              # requirement ids; default: (id,)
    level: Optional[Level] = None
    technique: tuple[Technique, ...] = ()
    kinds: tuple[Kind, ...] = (Kind.NORMAL,)
    preconditions: tuple[str, ...] = ()             # text for the report; done by dut.ensure / fixtures
    postconditions: tuple[str, ...] = ()
    priority: Optional[Priority] = Priority.MEDIUM
    suite: str = ""                                 # grouping in the report, e.g. "DEV.Modes"
    version: str = ""
    history: tuple[Change, ...] = ()
    author: str = ""
    notes: str = ""
    extra: dict = field(default_factory=dict)       # project fields not above

    def revisions(self) -> dict[str, str]:
        """Requirement id -> revision the test follows (the latest entry of history that names one)."""
        return dict(rev for rev in (c.requirement_revision() for c in self.history) if rev)

    def as_dict(self) -> dict:
        d = {"id": self.id} if self.id else {}
        d.update({"title": self.title, "description": self.description,
             "requirements": list(self.requirements)})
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


def spec(id: str = "", title: str = "", description: str = "", requirements: Text = (),
         level: Union[Level, str, None] = None, technique: Sequence[Union[Technique, str]] = (),
         kinds: Sequence[Union[Kind, str]] = (Kind.NORMAL,), preconditions: Text = (), postconditions: Text = (),
         priority: Union[Priority, str, None] = Priority.MEDIUM, suite: str = "", version: str = "",
         history: Sequence[Change] = (), author: str = "", notes: str = "",
         extra: Optional[dict] = None) -> Callable:
    """Decorator: attaches a Spec to the test; runs spec.validators."""
    info = Spec(id=id, title=title, description=description,
                requirements=_texts(requirements) or ((id,) if id else ()),
                level=Level(level) if level else None,
                technique=tuple(Technique(t) for t in _texts(technique)),
                kinds=tuple(Kind(k) for k in _texts(kinds)),
                preconditions=_texts(preconditions), postconditions=_texts(postconditions),
                priority=Priority(priority) if priority else None, suite=suite, version=version,
                history=tuple(history), author=author, notes=notes, extra=dict(extra or {}))
    errors = [e for e in (check(info) for check in spec.validators) if e]
    if errors:
        raise ValueError(f"spec {id or description[:40]!r}: " + "; ".join(errors))

    def attach(test: Callable) -> Callable:
        setattr(test, ATTRIBUTE, info)
        return test

    return attach


spec.validators: list[Callable[[Spec], Optional[str]]] = []     # checks of the project


def spec_of(test: Callable) -> Optional[Spec]:
    """The Spec of a test function or method, or None."""
    return getattr(test, ATTRIBUTE, None)


TC_NAME = re.compile(r"^test_tc(\d{3})_[a-z][a-z0-9]*(_[a-z0-9]+)*$")     # test_tc001_mode_command


def tc_id(file: str, name: str) -> Optional[str]:
    """Id of a test case from its file and function: ("tests/test_dev_modes.py", "test_tc004_x") -> "DEV_MODES-TC004".
    None if the name is not test_tcNNN_..."""
    found = re.match(r"test_tc(\d{3})(_|$)", name or "")
    if not found:
        return None
    stem = re.sub(r"\.py$", "", str(file).replace("\\", "/").split("/")[-1])
    stem = stem[5:] if stem.startswith("test_") else stem
    return f"{stem.upper()}-TC{found.group(1)}"


def report_id(info: Optional[Spec], file: str, name: str, fallback: str = "") -> str:
    """Id of a test in the reports: spec id if written, else tc_id(), else fallback (pytest node id)."""
    return (info.id if info is not None and info.id else "") or tc_id(file, name) or fallback


# ---------------------------------------------------------------- checks of the test standard (strict mode)

DESCRIPTION_PREFIXES = ("This test case verifies that;", "Bu test durumu;")
REQUIREMENT_ID = r"^[A-Z]{2,6}-\d{1,6}$"


def strict_validators(requirement_id: str = REQUIREMENT_ID) -> list[Callable[[Spec], Optional[str]]]:
    """Checks of the standard's @spec table: description, requirements, level, technique, preconditions."""
    pattern = re.compile(requirement_id)

    def description(s: Spec) -> Optional[str]:
        problems = []
        if not s.description.startswith(DESCRIPTION_PREFIXES):
            problems.append(f"description starts with one of {DESCRIPTION_PREFIXES}")
        if len(s.description.split()) < 8:
            problems.append("description: at least 8 words")
        return "; ".join(problems) or None

    def requirements(s: Spec) -> Optional[str]:
        if not s.requirements:
            return "requirements: at least one"
        bad = [r for r in s.requirements if not pattern.match(r)]
        if bad:
            return f"requirements {bad}: not {requirement_id}"
        if len(set(s.requirements)) != len(s.requirements):
            return "requirements: an id is repeated"
        return None

    def level(s: Spec) -> Optional[str]:
        return None if s.level else "level is required (LLR / SWI / HSI / SYS)"

    def technique(s: Spec) -> Optional[str]:
        return None if s.technique else "technique is required"

    def preconditions(s: Spec) -> Optional[str]:
        if not s.preconditions or any(not p.strip() for p in s.preconditions):
            return "preconditions: at least one (the start state is a precondition too, e.g. 'DUT is OFF')"
        return None

    return [description, requirements, level, technique, preconditions]


def _texts(value) -> tuple:
    if isinstance(value, (str, Enum)):
        return (value,)
    return tuple(value or ())
