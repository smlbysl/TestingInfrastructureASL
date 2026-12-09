"""Lab bench 1: the example project on the real HttpCom (RealHttpComAdapter with the HttpClient of the lab).

Skeleton: fill in when asl_testing/adapter/httpcom/real.py exists (real_httpcom/README.md). Select it with
pytest --station=lab1 (or ASL_STATION=lab1 for unittest): stations/lab1.toml gives the interfaces to driver
httpcom and the address of HttpCom.
"""

__author__ = "İsmail Baysal"

import httpcom_config
from asl_testing import Bench
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lab1Bench(Bench):
    name = "lab1"
    projects = [ProjectBase]
    channels = MyChannels
    default_station = "lab1"

    def create_httpcom(self, channels, settings):
        """The HttpCom adapter for the interfaces of the station file (settings: its [adapters.httpcom] section: host, port)."""
        try:
            from asl_testing.adapter.httpcom.real import RealHttpComAdapter
        except ImportError:
            raise NotImplementedError("lab1 needs asl_testing/adapter/httpcom/real.py (RealHttpComAdapter), "
                                      "see real_httpcom/README.md") from None
        wrapper = self.make_wrapper(settings)
        configs = {ch: c for ch, c in httpcom_config.configs(self.name).items() if ch in channels}
        return RealHttpComAdapter(wrapper, channels=channels, configs=configs)

    def make_wrapper(self, settings):
        """The HttpClient of the lab (settings: host, port of the station file)."""
        raise NotImplementedError("Lab1Bench.make_wrapper: create the HttpClient of the lab here")
