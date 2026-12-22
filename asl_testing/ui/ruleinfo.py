"""The rules of a project as the interface shows them (Rules tab): what each one checks, read from the objects.

`python -m asl_testing.ui.ruleinfo <root>` (run by asl-ui in a process of its own, like the test collection) prints
JSON: the default rules of every bench and the project's common rules ([tool.asl] rules = "module:function").
The rules of a test or class (@rules) come with the tests (asl_testing.ui.collect).
"""

__author__ = "İsmail Baysal"

import json
import sys


def _msg(rule) -> str:
    return getattr(rule, "msg_name", "") or ""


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
            "condition": condition}


def _safe(rule) -> dict:
    try:
        return describe(rule)
    except Exception as e:                                  # an odd rule: shown with its key only
        return {"key": getattr(rule, "key", "?"), "name": getattr(rule, "name", "?"), "group": "", "kind":
                type(rule).__name__, "severity": getattr(rule, "severity", "fail"), "condition": f"({e})"}


def project_rules(root: str) -> dict:
    from pathlib import Path
    from asl_testing.bench.bench import default_rules
    from asl_testing.testing.unittest_case import rule_list
    from asl_testing.ui.project import Project

    project = Project(Path(root))
    sys.path[:0] = [str(project.root)]
    out = {"defaults": [_safe(r) for r in default_rules()], "common": [], "spec": "", "error": ""}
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
    return out


if __name__ == "__main__":
    print(json.dumps(project_rules(sys.argv[1]), ensure_ascii=False))
