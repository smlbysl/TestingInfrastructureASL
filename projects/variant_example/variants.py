"""The variants of the device: every difference between them is here. A station picks one: variant = "B"."""

__author__ = "İsmail Baysal"

from asl_testing import Variant

VARIANTS = {
    "A": Variant(signals="projects.variant_example.icd.variant_a:SignalsA",
                 values={"boot_time": 0.5, "temp_max": 85}),

    "B": Variant(signals="projects.variant_example.icd.variant_b:SignalsB",
                 values={"boot_time": 1.0, "temp_max": 70},
                 dut="projects.variant_example.dut:DutB",
                 rules="projects.variant_example.rules:rules_b"),

    "C": Variant(base="A", values={"temp_max": 95}),            # like A, one limit differs
}
