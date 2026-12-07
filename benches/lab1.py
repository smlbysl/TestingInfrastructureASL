"""Lab bench 1: the example project on the real UTS (RealUtsAdapter with the ApiWrapper of the lab).

Skeleton: fill in when asl_testing/adapter/uts/real.py exists (real_uts/README.md). Select it with
pytest --bench=lab1 (or ASL_BENCH=lab1 for unittest).
"""

__author__ = "İsmail Baysal"

import uts_config
from asl_testing import Bench
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lab1Bench(Bench):
    name = "lab1"
    projects = [ProjectBase]

    def adapters(self):
        try:
            from asl_testing.adapter.uts.real import RealUtsAdapter
        except ImportError:
            raise NotImplementedError("lab1 needs asl_testing/adapter/uts/real.py (RealUtsAdapter), "
                                      "see real_uts/README.md") from None
        wrapper = self.make_wrapper()
        return {"uts": RealUtsAdapter(wrapper, channels=MyChannels, configs=uts_config.configs(self.name))}

    def make_wrapper(self):
        """The ApiWrapper of the lab: to be written with the real adapter (uts_config.STATIONS["lab1"]: host, port)."""
        raise NotImplementedError("Lab1Bench.make_wrapper: create the ApiWrapper of the lab here")
