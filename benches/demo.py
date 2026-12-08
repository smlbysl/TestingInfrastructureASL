"""Demo bench: the simulation bench with a simulated motor unit (MotorNode). The usage examples run on it:

    pytest examples/usage                              # examples/usage/conftest.py selects it
    ASL_BENCH=demo ASL_BENCHES=benches.demo python -m unittest examples.usage.test_usage_unittest
"""

__author__ = "İsmail Baysal"

from benches.sim import SimBench
from projects.example_project.nodes import MotorNode


class DemoBench(SimBench):
    name = "demo"

    def nodes(self):
        return [MotorNode(self)]
