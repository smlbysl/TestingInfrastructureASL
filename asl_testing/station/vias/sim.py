"""via = "sim": simulated HttpCom (FakeHttpComAdapter), for runs without hardware.

    "rs422.p1" = { via = "sim" }                  # interface = N when the port name has no digits
"""

__author__ = "İsmail Baysal"

from asl_testing.adapter.base import Adapter
from asl_testing.station.via import via
from asl_testing.station.vias.httpcom import httpcom_number, httpcom_protocol


@via("sim", keys=("interface",),
     place=lambda ch, line: ("sim", httpcom_protocol(ch), httpcom_number(ch, line)))
def build(lines: dict, station, bench) -> Adapter:
    from asl_testing.adapter.httpcom.fake import FakeHttpComAdapter
    return FakeHttpComAdapter(channels=list(lines),
                              interfaces={ch: httpcom_number(ch, line) for ch, line in lines.items()})
