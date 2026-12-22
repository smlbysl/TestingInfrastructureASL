"""Rules of variant B only, checked in every test beside the common ones (Bench(rules=...))."""

__author__ = "İsmail Baysal"

from asl_testing import Range
from projects.variant_example.icd.variant_b.messages import health_b


def rules_b():
    return [Range(health_b, "voltage", 20, 32)]
