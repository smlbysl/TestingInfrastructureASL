"""Lab bench 1: the example project on the real HttpCom (RealHttpComAdapter with the HttpClient of the lab).

Skeleton: fill in when asl_testing/adapter/httpcom/real.py exists (real_httpcom/README.md). Select it with
pytest --bench=lab1 (or ASL_BENCH=lab1 for unittest).
"""

__author__ = "İsmail Baysal"

import httpcom_config
from asl_testing import Bench
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lab1Bench(Bench):
    name = "lab1"
    projects = [ProjectBase]

    def adapters(self):
        try:
            from asl_testing.adapter.httpcom.real import RealHttpComAdapter
        except ImportError:
            raise NotImplementedError("lab1 needs asl_testing/adapter/httpcom/real.py (RealHttpComAdapter), "
                                      "see real_httpcom/README.md") from None
        wrapper = self.make_wrapper()
        return {"httpcom": RealHttpComAdapter(wrapper, channels=MyChannels, configs=httpcom_config.configs(self.name))}

    def make_wrapper(self):
        """The HttpClient of the lab: to be written with the real adapter (httpcom_config.STATIONS["lab1"]: host, port)."""
        raise NotImplementedError("Lab1Bench.make_wrapper: create the HttpClient of the lab here")
