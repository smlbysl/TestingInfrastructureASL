"""The rules of the project that every test is checked with (one list for every way the bench is opened).

The conftest gives them to Bench(rules=project_rules()), BenchTestCase takes them from its `rules` attribute, and
asl-ui finds them in [tool.asl] rules of pyproject.toml when it opens the bench itself. A function, so that every
bench gets rule objects of its own.
"""

__author__ = "İsmail Baysal"

from asl_testing.testing.rules import rule

SRC = 0x0001                                    # the test side (nodes.py)


@rule(severity="warn")
def to_the_test_side(event):
    """What the device sends is addressed to the test side."""
    destination = getattr(event.message, "destinationId", SRC)
    if destination != SRC:
        return f"{type(event.message).__name__} to 0x{destination:04X}, not to the test side 0x{SRC:04X}"
    return None


def project_rules() -> list:
    return [to_the_test_side]
