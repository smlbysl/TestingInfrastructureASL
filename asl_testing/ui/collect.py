"""Collection for asl-ui: `pytest --collect-only -p asl_testing.ui.collect` writes the tests as JSON.

The file is ASL_UI_COLLECT (a path the server gives). Each test: node id, the name the bench writes on its
TEST_BEGIN line (the node id, or module.Class.method for a unittest TestCase), file, class, name, line, the @spec
fields (of the test and of its class), @precondition, @after_event, @rules, @variant and the markers. The preconditions and
events the project defines (@precondition_def / @event_def) are listed too. Nothing runs and no bench is opened.
"""

__author__ = "İsmail Baysal"

import json
import os
import unittest


def _merged(value):
    """Fields of a Spec (merged: class, then the test's own)."""
    if value is None:
        return None
    out = {k: getattr(value, k) for k in ("id", "description", "type", "priority")}
    out["requirements"] = list(value.requirements)
    out.update(value.extra or {})
    return {k: v for k, v in out.items() if v not in ("", None, [], ())}


def _own(obj):
    """The @spec fields written on this function / class itself (not inherited)."""
    from asl_testing.testing.spec import SPEC_ATTR
    if obj is None:
        return None
    found = obj.__dict__.get(SPEC_ATTR) if isinstance(obj, type) else getattr(obj, SPEC_ATTR, None)
    if not found:
        return None
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in dict(found).items()}


def _rule_name(rule) -> str:
    return str(getattr(rule, "name", "") or type(rule).__name__)


def pytest_collection_finish(session):
    out = os.environ.get("ASL_UI_COLLECT")
    if not out:
        return
    from asl_testing.testing import conditions
    from asl_testing.testing.rules import rules_of
    from asl_testing.ui import ruleinfo
    from asl_testing.testing.spec import spec_of
    from asl_testing.testing.variant import variants_of
    tests = []
    for item in session.items:
        obj = getattr(item, "obj", None)
        cls = getattr(item, "cls", None)
        try:
            line = item.location[1] + 1 if item.location[1] is not None else None
        except Exception:                               # noqa: BLE001
            line = None
        dotted = item.nodeid
        if cls is not None and issubclass(cls, unittest.TestCase):
            dotted = f"{cls.__module__}.{cls.__qualname__}.{item.name}"
        try:
            merged = spec_of(item)
        except Exception:                               # noqa: BLE001
            merged = None
        try:
            path = item.path
            rel = str(path.relative_to(session.config.rootpath)).replace(os.sep, "/")
        except ValueError:
            rel = str(item.path)
        tests.append({
            "id": item.nodeid,
            "dotted": dotted,
            "file": rel,
            "class": cls.__name__ if cls is not None else "",
            "name": item.name,
            "line": line,
            "tc_id": (merged.id if merged is not None and merged.id else ""),
            "spec": _merged(merged),
            "spec_own": _own(getattr(obj, "__func__", obj)),
            "spec_class": _own(cls),
            "precondition": conditions.precondition_of(item) or "",
            "event": conditions.event_of(item) or "",
            "rules": [_rule_name(r) for r in rules_of(item)],
            "rule_info": [ruleinfo._safe(r) for r in rules_of(item)],
            "variant": [{"names": list(m.names), "has": m.has or ""} for m in variants_of(item)],
            "markers": sorted({m.name for m in item.iter_markers()} - {"parametrize", "usefixtures"}),
        })
    defined = {
        "preconditions": sorted(conditions.PRECONDITIONS),
        "events": [{"name": e.name, "requires": e.requires or "",
                    "until": e.until if isinstance(e.until, str) else getattr(e.until, "__name__", "") or "",
                    "timeout": e.timeout} for e in conditions.EVENTS.values()],
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"tests": tests, "conditions": defined}, f, ensure_ascii=False, default=str)
