"""Lab bench 1: the example project on HttpCom, from the station file stations/lab1.toml.

The station file says everything about the interfaces (via httpcom, INI settings, HttpCom configs) and the
service ([httpcom] url, ini, start, stop). This module gives only what the file cannot: the HttpClient of the
lab (make_client) and, if needed, more of the bench (power ...).

    asl-station apply lab1          start HttpCom, write its INI, post the configs
    pytest --station=lab1           (unittest: ASL_STATION=lab1)
"""

__author__ = "İsmail Baysal"

from asl_testing import Bench


def make_client(settings: dict):
    """The HttpClient of the lab ([httpcom] client = "benches.lab1:make_client"); settings: [httpcom] of the file."""
    raise NotImplementedError("benches/lab1.py make_client: create the HttpClient of the lab here "
                              f"(url {settings.get('url')})")


class Lab1Bench(Bench):
    name = "lab1"
    station = "lab1"                    # default station file (pytest --station / ASL_STATION choose another)
