"""Strict mode: the rules of the test standard checked by the infrastructure. Off by default.

    from asl_testing.testing import strict
    strict.enable()                       # tests/__init__.py or conftest.py
    # pytest / unittest: strict = true in [tool.asl] of pyproject.toml (or the station file)

When on:
    @spec    description starts with "This test case verifies that;" / "Bu test durumu;" (8 words or more);
             requirements: at least one, pattern ^[A-Z]{2,6}-\\d{1,6}$, no repeat; level, technique and
             preconditions are required (ValueError when the test file is imported)
    step     names its requirements: step(requirements=["SRS-101"]); at least one check inside
    check    only inside a step
    pytest   before the run (all problems in one list): a test without @spec, a name that is not
             test_tcNNN_<purpose>, a repeated test case id, a requirement not in the requirements export ([tool.asl] requirements)

Without it the same functions work, only these checks are not made (old tests keep running).
"""

__author__ = "İsmail Baysal"

from asl_testing.testing.spec import REQUIREMENT_ID, spec, strict_validators

enabled = False
requirement_id = REQUIREMENT_ID
_added: list = []


def enable(requirement_pattern: str = REQUIREMENT_ID) -> None:
    """Turns strict mode on (again: with another requirement id pattern)."""
    global enabled, requirement_id
    disable()
    enabled, requirement_id = True, requirement_pattern
    _added[:] = strict_validators(requirement_pattern)
    spec.validators.extend(_added)


def disable() -> None:
    global enabled
    for check in _added:
        if check in spec.validators:
            spec.validators.remove(check)
    _added.clear()
    enabled = False
