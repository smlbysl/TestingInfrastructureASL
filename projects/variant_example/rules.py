"""Rules checked in every test."""

__author__ = "İsmail Baysal"

from asl_testing import InList, Range


def project_rules():
    """Common to the variants (Bench(rules=...))."""
    return [InList("status", "mode", [0, 2, 4])]


def rules_b():
    """Only for variant B (its line in variants.py), beside the common ones."""
    return [Range("health", "voltage", 20, 32)]
