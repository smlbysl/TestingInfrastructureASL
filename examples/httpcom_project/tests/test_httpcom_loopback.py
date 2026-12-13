"""Gerçek HttpCom yolu, donanımsız: RealHttpComAdapter -> dev.httpcom.RestClient -> HTTP -> küçük sunucu
(httpcom_standin.py). lab1'deki yolun aynısı; yalnızca INI ve config yok (bilinmeyen kısımlar).

    pytest tests/test_httpcom_loopback.py -v
"""

import pytest

from asl_testing import RealHttpComAdapter
from asl_testing.bench import Bench
from asl_testing.station import Station, ready
from dev.messages import DEVICE, HOST, data_report, data_request, mode_command, mode_status
from httpcom_standin import StandInHttpCom


@pytest.fixture(scope="module")
def loopback():
    station = Station.load("loopback")
    with StandInHttpCom(18765) as server:
        assert ready(station) == []                              # servis cevap veriyor, INI yok
        with Bench.for_station(station) as bench:
            yield bench, server


def test_adapter_is_the_real_one(loopback):
    bench, _ = loopback
    assert isinstance(bench.adapter, RealHttpComAdapter)        # sim değil: gerçek adaptör, HTTP istemcisiyle


def test_rs422_command_and_status(loopback):
    bench, server = loopback
    status = mode_status()
    mark = status.rx_history.mark()
    bench.comm.send(mode_command(HOST, DEVICE, mode=2))
    rec = bench.comm.wait_for(status, lambda s: s.mode == 2, timeout=2.0, after=mark)
    assert rec is not None
    assert server.posts[-1][:2] == ("serials", 1)                # RS-422 -> HttpCom "serials", arayüz 1


def test_ethernet_request_and_report(loopback):
    bench, server = loopback
    report = data_report()
    mark = report.rx_history.mark()
    bench.comm.send(data_request(HOST, DEVICE, item=9))
    rec = bench.comm.wait_for(report, lambda r: r.item == 9, timeout=2.0, after=mark)
    assert rec is not None and rec.snapshot().value == 9000
    assert server.posts[-1][:2] == ("ethernet", 1)
