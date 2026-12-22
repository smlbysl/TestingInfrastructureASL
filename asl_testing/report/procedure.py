"""Reads the test cases of a project from its test files: identity, precondition, steps, expected results.

Nothing is imported or run (only the text of the files is read), so the procedure can be written before the first run
and without the device. What becomes what:

    @spec(id=, requirements=, description=, type=, priority=)     the test case (class fields go to its tests)
    @pytest.mark.requirement("..") / description("..")            the same, for a test without @spec
    the docstring                                                 the description, if none is given
    @precondition("operational"), @after_event("powerup")         the precondition
    with step("title"):  with soft_step("title"):                 a step; a step inside it: 1.1
    verify_equal(actual, expected, "name") and the others         an expected result of the step
    verify_wait(status, mode=4, timeout=1.0)                      an expected result: status: mode == 4 within 1.0 s
    assert actual(x) == y, "name"                                 an expected result of the step
    bench.dut.request("IBIT", timeout=1.0)                        an expected result: DUT state == "IBIT"
    @rules(NotReceived(msg))                                      an expected result of the whole test

A test without a step gets one step with the description of the test. Calls of helper functions are not followed.
"""

__author__ = "İsmail Baysal"

import ast
import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

STEPS = {"step", "soft_step"}
OPS = {"equal": "==", "not_equal": "!=", "less": "<", "greater": ">", "in": "in"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.In: "in",
           ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}


@dataclass
class Step:
    id: str                                     # "1", "1.1"
    title: str
    expected: list = field(default_factory=list)    # texts
    pattern: str = ""                           # regex of the title at run time (an f-string has changing parts)


@dataclass
class TestCase:
    __test__ = False                            # not a test class of pytest
    key: str                                    # tests.test_a.TestB.test_c, as record.key_of() without [param]
    file: str
    line: int
    name: str
    id: str = ""
    requirements: list = field(default_factory=list)
    description: str = ""
    type: str = ""
    priority: str = ""
    extra: dict = field(default_factory=dict)
    precondition: list = field(default_factory=list)
    always: list = field(default_factory=list)      # expected during the whole test (@rules)
    params: str = ""
    steps: list = field(default_factory=list)

    @property
    def tc_id(self) -> str:
        """The id in the outputs: @spec id, else the name of the test."""
        return self.id or self.key


def _name(node) -> str:
    """verify_equal, v.verify_equal and pytest.mark.requirement -> their last part."""
    node = node.func if isinstance(node, ast.Call) else node
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def _value(node):
    """The value of a literal, else its source text."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return ast.unparse(node)


def _title(node) -> tuple[str, str]:
    """(text, regex) of a title; the changing parts of an f-string are shown as {name}."""
    if isinstance(node, ast.JoinedStr):
        text = pattern = ""
        for part in node.values:
            if isinstance(part, ast.Constant):
                text += part.value
                pattern += re.escape(part.value)
            else:
                text += "{" + ast.unparse(part.value) + "}"
                pattern += ".*"
        return text, pattern
    if isinstance(node, ast.Constant):
        return str(node.value), re.escape(str(node.value))
    return ast.unparse(node), ".*"


def _expected(call_or_assert) -> Optional[str]:
    """The expected result a statement checks, None if it checks nothing."""
    if isinstance(call_or_assert, ast.Assert):
        test, msg = call_or_assert.test, call_or_assert.msg
        name = _title(msg)[0] if msg is not None else ""
        if isinstance(test, ast.Compare) and len(test.ops) == 1:
            left = test.left
            if isinstance(left, ast.Call) and _name(left) == "actual" and left.args:
                left = left.args[0]
            return f"{name or ast.unparse(left)} {COMPARE[type(test.ops[0])]} {ast.unparse(test.comparators[0])}"
        return name or ast.unparse(test)
    call = call_or_assert
    fn = _name(call)
    args = {k.arg: k.value for k in call.keywords if k.arg}
    if fn == "request" and isinstance(call.func, ast.Attribute) and _name(call.func.value) == "dut" and call.args:
        reached = args.get("reached")
        op = "!=" if reached is not None and _value(reached) is False else "=="
        within = f" ({ast.unparse(args['timeout'])} s)" if "timeout" in args else ""
        return f"DUT state {op} {_value(call.args[0])}{within}"
    kind = fn.removeprefix("soft_")
    if not kind.startswith("verify_"):
        return None
    kind = kind.removeprefix("verify_")
    if kind == "wait":
        return _expected_wait(call, args)
    order = {"approx": ("actual", "expected", "tol", "name"), "between": ("actual", "low", "high", "name"),
             "in": ("actual", "values", "name"), "true": ("actual", "name"),
             "false": ("actual", "name")}.get(kind, ("actual", "expected", "name"))
    given = {**dict(zip(order, call.args)), **args}
    text = {k: ast.unparse(v) for k, v in given.items()}
    name = _title(given["name"])[0] if "name" in given else text.get("actual", "")
    if kind == "approx":
        return f"{name} == {text.get('expected')} ± {text.get('tol')}"
    if kind == "between":
        return f"{text.get('low')} <= {name} <= {text.get('high')}"
    if kind in ("true", "false"):
        return f"{name}: {kind.capitalize()}"
    if kind in OPS:
        return f"{name} {OPS[kind]} {text.get('expected', text.get('values'))}"
    return None


def _expected_wait(call, args: dict) -> str:
    condition = call.args[1] if len(call.args) > 1 else args.get("condition")
    parts = [f"{k} == {ast.unparse(v)}" for k, v in args.items() if k not in ("condition", "timeout", "after", "name")]
    if condition is not None:
        parts.append(ast.unparse(condition.body if isinstance(condition, ast.Lambda) else condition))
    name = _title(args["name"])[0] if "name" in args else ast.unparse(call.args[0]) if call.args else ""
    timeout = ast.unparse(args["timeout"]) if "timeout" in args else "1.0"
    return f"{name}: {', '.join(parts)} within {timeout} s"


class _Body:
    """The steps of a test body, in source order."""

    def __init__(self):
        self.steps: list[Step] = []
        self.outside: list[str] = []            # expected results outside every step
        self._open: list[Step] = []
        self._numbers: list[int] = []

    def walk(self, node) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(node, (ast.With, ast.AsyncWith)):
            made = [self._begin(i.context_expr) for i in node.items
                    if isinstance(i.context_expr, ast.Call) and _name(i.context_expr) in STEPS and i.context_expr.args]
            for child in node.body:
                self.walk(child)
            for _ in made:
                self._open.pop()
            return
        if isinstance(node, (ast.Assert, ast.Call)):
            text = _expected(node)
            if text is not None:
                (self._open[-1].expected if self._open else self.outside).append(text)
                return
        for child in ast.iter_child_nodes(node):
            self.walk(child)

    def _begin(self, call) -> None:
        depth = len(self._open)
        self._numbers = self._numbers[:depth + 1] + [0] * (depth + 1 - len(self._numbers))
        self._numbers[depth] += 1
        title, pattern = _title(call.args[0])
        step = Step(".".join(map(str, self._numbers)), title, pattern=pattern)
        self.steps.append(step)
        self._open.append(step)


def _decorators(node) -> dict:
    """The fields the decorators of a test or class give."""
    out: dict = {"spec": {}, "requirements": [], "description": "", "precondition": "", "event": "", "rules": [],
                 "params": []}
    for dec in node.decorator_list:
        name = _name(dec)
        if not isinstance(dec, ast.Call):
            continue
        if name == "spec":
            out["spec"].update({k.arg: _value(k.value) for k in dec.keywords if k.arg})
        elif name == "requirement":
            out["requirements"] += [str(_value(a)) for a in dec.args]
        elif name == "description" and dec.args:
            out["description"] = _title(dec.args[0])[0]
        elif name == "precondition" and dec.args:
            out["precondition"] = str(_value(dec.args[0]))
        elif name == "after_event" and dec.args:
            out["event"] = str(_value(dec.args[0]))
        elif name == "rules":
            out["rules"] += [ast.unparse(a) for a in dec.args]
        elif name == "parametrize" and len(dec.args) > 1:
            out["params"].append(f"{_value(dec.args[0])}: {ast.unparse(dec.args[1])}")
    return out


def _case(module: str, file: str, cls: Optional[ast.ClassDef], fn) -> TestCase:
    own, group = _decorators(fn), _decorators(cls) if cls is not None else _decorators_none()
    spec = {**group["spec"], **own["spec"]}
    reqs = spec.pop("requirements", None) or group["requirements"] + own["requirements"]
    doc = (ast.get_docstring(fn) or "").split("\n\n")[0].replace("\n", " ")
    pre = own["precondition"] or group["precondition"]
    event = own["event"] or group["event"]
    case = TestCase(
        key=".".join(p for p in (module, cls.name if cls is not None else "", fn.name) if p), file=file, line=fn.lineno,
        name=fn.name, id=str(spec.pop("id", "")), requirements=[reqs] if isinstance(reqs, str) else [str(r) for r in reqs],
        description=str(spec.pop("description", "") or own["description"] or group["description"] or doc),
        type=str(spec.pop("type", "")), priority=str(spec.pop("priority", "")), extra=spec,
        precondition=([pre] if pre else []) + ([f"after event: {event}"] if event else []),
        always=group["rules"] + own["rules"], params="; ".join(own["params"]))
    body = _Body()
    for node in fn.body:
        body.walk(node)
    case.steps = body.steps
    if body.outside or not body.steps:
        # no step in the test: the test is one step; checks outside the steps: a last step for them
        title = "Checks outside the steps" if body.steps else case.description or fn.name
        case.steps.append(Step(str(len([s for s in body.steps if "." not in s.id]) + 1), title, body.outside, ""))
    return case


def _decorators_none() -> dict:
    return {"spec": {}, "requirements": [], "description": "", "precondition": "", "event": "", "rules": []}


def read_file(path, root) -> list[TestCase]:
    path, root = Path(path).resolve(), Path(root).resolve()
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
    module = rel.removesuffix(".py").replace("/", ".")
    found = []
    for node in ast.parse(path.read_text(encoding="utf-8-sig"), str(path)).body:
        if isinstance(node, ast.ClassDef):
            found += [_case(module, rel, node, fn) for fn in node.body if _is_test(fn)]
        elif _is_test(node):
            found.append(_case(module, rel, None, node))
    return found


def _is_test(node) -> bool:
    return isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test")


def read_tests(root, paths: Iterable, patterns: Iterable[str] = ("test_*.py", "*_test.py")) -> list[TestCase]:
    """The test cases of the files and folders, in file order. ValueError: an id used twice."""
    cases: list[TestCase] = []
    for path in paths:
        path = Path(root) / path
        files = [path] if path.is_file() else sorted(
            p for p in path.rglob("*.py") if any(fnmatch.fnmatch(p.name, pat) for pat in patterns))
        for file in files:
            cases += read_file(file, root)
    cases = list({c.key: c for c in cases}.values())
    seen: dict = {}
    for c in cases:
        if c.tc_id in seen:
            raise ValueError(f"test case id {c.tc_id!r} is used twice: {seen[c.tc_id]} and {c.key}")
        seen[c.tc_id] = c.key
    return cases
