"""Puts the tests of a run on the test cases of the procedure: PASS / FAIL / NOT RUN of each test case and step.

    PASSED                              PASS
    FAILED                              FAIL
    ERROR with a failed check           FAIL
    ERROR, SKIPPED, not in the run      NOT RUN, the reason in the comment (no evidence for or against)
    a step after the one that stopped the test    NOT RUN

A test with parameters is one test case: FAIL if one of them fails, NOT RUN if one of them did not run.
"""

__author__ = "İsmail Baysal"

import re
from dataclasses import dataclass, field

from asl_testing.report.procedure import Step, TestCase

PASS, FAIL, NOT_RUN = "PASS", "FAIL", "NOT RUN"


@dataclass
class StepResult:
    step: Step
    result: str = NOT_RUN
    actual: list = field(default_factory=list)      # "name = value" of the checks, the failed ones marked


@dataclass
class CaseResult:
    __test__ = False
    case: TestCase
    result: str = NOT_RUN
    comment: str = ""
    steps: list = field(default_factory=list)
    always: str = NOT_RUN                           # the result of @rules (the whole test)
    broken: list = field(default_factory=list)      # the violations of @rules
    runs: list = field(default_factory=list)        # the test records of the run


def worst(results) -> str:
    results = list(results)
    return FAIL if FAIL in results else NOT_RUN if NOT_RUN in results or not results else PASS


def first_line(text: str) -> str:
    return next((line.strip() for line in str(text).splitlines() if line.strip()), "")


def problems(test: dict) -> list[str]:
    """Why a test did not pass, in words: failed checks, rule violations, else the error."""
    out = [f"{e['name']}: expected {e['op']} {e['expected']}, actual {e['actual']}".replace("  ", " ")
           for e in test["events"] if e["kind"] == "check" and e["result"] == "FAILED"]
    out += [f"RULE {e['key']}: {e['reason']}" for e in test["events"]
            if e["kind"] == "rule" and e["severity"] in ("fail", "error")]
    if not out and test["error"]:
        out = [first_line(test["error"]).removeprefix("Skipped: ")]
    return list(dict.fromkeys(out))


def test_result(test: dict) -> str:
    if test["result"] == "PASSED":
        return PASS
    if test["result"] == "FAILED" or any(e["kind"] == "check" and e["result"] == "FAILED" for e in test["events"]):
        return FAIL
    return NOT_RUN


def _inside(event: dict, step_id) -> bool:
    return event.get("step") is not None and (event["step"] == step_id or event["step"].startswith(f"{step_id}."))


def _steps(case: TestCase, test: dict) -> list[tuple[str, list]]:
    """(result, actual texts) for each step of the case, in one run of it."""
    events = test["events"]
    ran = [e for e in events if e["kind"] == "step"]
    found: list[list] = [[] for _ in case.steps]
    at = 0
    for r in ran:                                       # in order; a step in a loop takes all its rounds
        depth = r["id"].count(".")
        for i in [*range(at, len(case.steps)), *range(at)]:
            s = case.steps[i]
            if s.pattern and s.id.count(".") == depth and re.fullmatch(s.pattern, r["title"], re.S):
                found[i].append(r)
                at = i
                break
    out = []
    whole = test_result(test)
    for s, rounds in zip(case.steps, found):
        if s.pattern:
            if not rounds:
                out.append((NOT_RUN, []))
                continue
            checks = [e for r in rounds for e in events if e["kind"] == "check" and _inside(e, r["id"])]
            failed = any(r["error"] for r in rounds) or any(
                e["error"] for r in rounds for e in ran if e["id"].startswith(f"{r['id']}."))
            own = [e for r in rounds for e in checks if e["step"] == r["id"]]
        elif len(case.steps) == 1:                      # a test without steps
            checks = own = [e for e in events if e["kind"] == "check"]
            out.append((whole, _actual(own)))
            continue
        else:                                           # the checks outside the steps
            checks = own = [e for e in events if e["kind"] == "check" and e["step"] is None]
            failed = False
            if not checks and whole != PASS:
                out.append((NOT_RUN, []))
                continue
        failed = failed or any(e["result"] == "FAILED" for e in checks)
        out.append((FAIL if failed else PASS, _actual(own)))
    return out


def _actual(checks: list) -> list[str]:
    return [f"{e['name']} = {e['actual']}" + (" [FAIL]" if e["result"] == "FAILED" else "") for e in checks]


def match(cases: list, tests: list) -> tuple[list, list]:
    """(one CaseResult per test case, the test records that belong to no test case)."""
    by_key: dict = {}
    for t in tests:
        by_key.setdefault(t["key"].partition("[")[0], []).append(t)
    results, used = [], set()
    for c in cases:
        key = c.key if c.key in by_key else None
        if key is None:                                 # another root folder: the end of the name, if only one fits
            near = [k for k in by_key if c.key.endswith("." + k) or k.endswith("." + c.key)]
            key = near[0] if len(near) == 1 else None
        used.add(key)
        results.append(_result(c, by_key.get(key, [])))
    return results, [t for k, group in by_key.items() if k not in used for t in group]


def _result(case: TestCase, tests: list) -> CaseResult:
    out = CaseResult(case, steps=[StepResult(s) for s in case.steps], runs=tests)
    if not tests:
        out.comment = "not in this run"
        return out
    out.result = worst(test_result(t) for t in tests)
    comments = []
    rounds = []
    for t in tests:
        param = t["key"].partition("[")[1] + t["key"].partition("[")[2]
        why = [] if t["result"] == "PASSED" else problems(t)
        if t["result"] in ("ERROR", "SKIPPED"):
            why = [f"{t['result']}: {'; '.join(why)}" if why else t["result"]]
        if why:
            comments.append(f"{param} {'; '.join(why)}".strip())
        steps = _steps(case, t)
        rounds.append([(r, [f"{param} {a}".strip() for a in actual]) for r, actual in steps])
    out.comment = "\n".join(comments)
    for i, s in enumerate(out.steps):
        s.result = worst(r[i][0] for r in rounds)
        s.actual = [a for r in rounds for a in r[i][1]]
    out.broken = [e["reason"] for t in tests for e in t["events"]
                  if e["kind"] == "rule" and e["severity"] in ("fail", "error") and e["key"] in t["rules"]]
    out.always = FAIL if out.broken else PASS if all(t["result"] in ("PASSED", "FAILED") for t in tests) else NOT_RUN
    return out
