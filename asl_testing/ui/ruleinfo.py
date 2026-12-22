"""The rules of a project as the interface shows them (Rules tab): what each one checks, read from the objects.

`python -m asl_testing.ui.ruleinfo <root>` (run by asl-ui in a process of its own, like the test collection) prints
JSON: the default rules of every bench, the project's common rules ([tool.asl] rules = "module:function") and, by variant,
the rules of its own (Variant(rules=...)) and the signals it does not have: a rule on one of those is not checked there.
stdin: {"signals": [...]}, the signals the rules of the tests name.
The rules of a test or class (@rules) come with the tests (asl_testing.ui.collect).
"""

__author__ = "İsmail Baysal"

import json
import sys


def _msg(rule) -> str:
    return getattr(rule, "msg_name", "") or ""


def _signal(rule) -> str:
    """The signal a rule names, "status.mode"; "" for a rule on a message."""
    msg, field = getattr(rule, "msg", None), getattr(rule, "field", None)
    if not isinstance(msg, str):
        return ""
    return f"{msg}.{field}" if field else msg


def describe(rule) -> dict:
    """key, name, group, severity, kind and a readable condition of one rule object."""
    kind = type(rule).__name__
    m = _msg(rule)
    if kind == "FunctionRule":
        kind = "@rule"
        doc = (getattr(rule.fn, "__doc__", "") or "").strip().splitlines()
        condition = doc[0] if doc else f"{rule.fn.__module__}.{rule.fn.__qualname__}"
    elif kind == "Range":
        condition = f"{rule.low} <= {m}.{rule.field} <= {rule.high}"
    elif kind == "InList":
        condition = f"{m}.{rule.field} in {list(rule.values)}"
    elif kind == "Counter":
        condition = f"{m}.{rule.field} +{rule.step}" + (f" (wrap {rule.wrap})" if rule.wrap else "")
    elif kind == "Periodic":
        condition = f"{m} every {rule.period} s (±{rule.tolerance:.0%})" if isinstance(rule.tolerance, float) \
            else f"{m} every {rule.period} s"
    elif kind == "NotReceived":
        condition = f"{m} is not received"
    elif kind == "ReceivedWithin":
        condition = f"{m} within {rule.seconds} s"
    else:
        doc = (type(rule).__doc__ or "").strip().splitlines()
        condition = doc[0] if doc else kind
    return {"key": rule.key, "name": rule.name, "group": rule.group, "severity": rule.severity, "kind": kind,
            "condition": condition, "signal": _signal(rule)}


def _safe(rule) -> dict:
    try:
        return describe(rule)
    except Exception as e:                                  # an odd rule: shown with its key only
        return {"key": getattr(rule, "key", "?"), "name": getattr(rule, "name", "?"), "group": "", "kind":
                type(rule).__name__, "severity": getattr(rule, "severity", "fail"), "condition": f"({e})"}


def variant_rules(settings: dict, signals: set) -> dict:
    """{name: {"rules", "absent", "error"}} of the project's variants; signals: named by the other rules."""
    from asl_testing.bench.variants import select_variant
    from asl_testing.ui.validate import _import
    from asl_testing.ui.variantinfo import has_signal, made_signals
    table = _import(settings["variants"])
    projects = [_import(p) for p in settings.get("projects") or []]
    out = {}
    for name in table:
        found = out[name] = {"rules": [], "absent": [], "error": ""}
        try:
            chosen = select_variant(name, table)
            found["rules"] = [_safe(r) for r in chosen.rule_list()]
            made = made_signals(chosen, name, projects, table)
        except Exception as e:                              # noqa: BLE001 - project code may fail in any way
            found["error"] = f"{type(e).__name__}: {e}"
            continue
        asked = signals | {r["signal"] for r in found["rules"] if r.get("signal")}
        found["absent"] = sorted(s for s in asked if has_signal(made, s) is False)
        if made is not None:
            made.close()
    return out


def project_rules(root: str, signals=()) -> dict:
    from pathlib import Path
    from asl_testing.bench.bench import default_rules
    from asl_testing.testing.rules import rule_list
    from asl_testing.ui.project import Project

    project = Project(Path(root))
    sys.path[:0] = [str(project.root)]
    out = {"defaults": [_safe(r) for r in default_rules()], "common": [], "variants": {}, "spec": "", "error": ""}
    spec = (project.settings or {}).get("rules") or ""
    out["spec"] = spec
    if spec:
        import importlib
        module, _, attr = spec.partition(":")
        try:
            for name in project.settings.get("messages", []) or []:
                importlib.import_module(name)
            out["common"] = [_safe(r) for r in rule_list(getattr(importlib.import_module(module), attr))]
        except Exception as e:
            out["error"] = f"[tool.asl] rules = {spec!r}: {type(e).__name__}: {e}"
    if (project.settings or {}).get("variants"):
        named = set(signals) | {r["signal"] for r in out["common"] if r.get("signal")}
        try:
            out["variants"] = variant_rules(project.settings, named)
        except Exception as e:                              # noqa: BLE001
            out["error"] = out["error"] or f"[tool.asl] variants: {type(e).__name__}: {e}"
    return out


if __name__ == "__main__":
    print(json.dumps(project_rules(sys.argv[1], json.loads(sys.stdin.read() or "{}").get("signals") or []), ensure_ascii=False))
