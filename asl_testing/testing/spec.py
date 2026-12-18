"""@spec: the identity of a test (id, requirements, description, type, priority), written to the log when it starts.

    @spec(id="TC-012", requirements=["SRS-101", "SRS-102"], description="IBIT on command",
          type="normal", priority="high")
    def test_ibit(bench): ...

On a test function, a test method or a test class (its fields go to every test of it; the test's own fields win).
Any other keyword is kept too (spec(..., level="system")). The same for pytest and unittest.

bench.begin_test() writes the lines (log.info, so the report shows them under the first step of the test) and, with
a run folder, bench.end_test() adds a line to spec.csv with the result.

The look of the lines is decided in ONE place, format_lines(); to match an existing log style (for example the lines
of pytest marks "requirement" / "description"), replace it:

    from asl_testing.testing import spec
    spec.use_format(lambda s: [f"Requirement: {r}" for r in s.requirements] + [f"Description: {s.description}"])
"""

__author__ = "İsmail Baysal"

import unittest
from dataclasses import dataclass, field
from typing import Callable, Optional

SPEC_ATTR = "__asl_spec__"
FIELDS = ("id", "requirements", "description", "type", "priority")


@dataclass(frozen=True)
class Spec:
    id: str = ""
    requirements: tuple = ()
    description: str = ""
    type: str = ""
    priority: str = ""
    extra: dict = field(default_factory=dict)            # any other keyword of @spec


def spec(**fields):
    """Marks a test function, method or class with its spec fields (see the module doc)."""
    if "requirements" in fields and isinstance(fields["requirements"], str):
        fields["requirements"] = [fields["requirements"]]

    def mark(target):
        own = target.__dict__.get(SPEC_ATTR, {})          # a class: not the one of its base class
        setattr(target, SPEC_ATTR, {**own, **fields})
        return target
    return mark


def spec_of(test) -> Optional[Spec]:
    """The Spec of a test: a unittest TestCase (self), a pytest item (request.node), a function or a class; None if
    it has none. Class fields (base classes first), then the test's own."""
    if test is None:
        return None
    if isinstance(test, unittest.TestCase):
        fn, cls = getattr(test, test._testMethodName, None), type(test)
    elif isinstance(test, type):
        fn, cls = None, test
    else:
        fn, cls = getattr(test, "function", test), getattr(test, "cls", None)
    fields: dict = {}
    for klass in (reversed(cls.__mro__) if cls is not None else ()):
        fields.update(klass.__dict__.get(SPEC_ATTR, {}))
    if fn is not None:
        fields.update(getattr(getattr(fn, "__func__", fn), SPEC_ATTR, {}))
    if not fields:
        return None
    known = {k: v for k, v in fields.items() if k in FIELDS}
    known["requirements"] = tuple(known.get("requirements", ()))
    return Spec(**known, extra={k: v for k, v in fields.items() if k not in FIELDS})


def _default_format(s: Spec) -> list[str]:
    lines = [f"SPEC id: {s.id}"] if s.id else []
    if s.requirements:
        lines.append(f"SPEC requirements: {', '.join(s.requirements)}")
    for name in ("description", "type", "priority"):
        if getattr(s, name):
            lines.append(f"SPEC {name}: {getattr(s, name)}")
    lines += [f"SPEC {k}: {v}" for k, v in s.extra.items()]
    return lines


_format: Callable[[Spec], list] = _default_format


def use_format(fn: Optional[Callable[[Spec], list]]) -> None:
    """Replaces how the spec lines look (fn(Spec) -> list of lines); None: back to the default."""
    global _format
    _format = fn or _default_format


def format_lines(s: Spec) -> list[str]:
    return list(_format(s))


CSV_HEADER = ["test", "id", "requirements", "description", "type", "priority", "result"]


def csv_row(test_name: str, s: Optional[Spec], result: str) -> list[str]:
    if s is None:
        return [test_name, "", "", "", "", "", result]
    return [test_name, s.id, "; ".join(s.requirements), s.description, s.type, s.priority, result]
