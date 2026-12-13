"""pytest örnekleri. Testler istasyonu bilmez: aynı dosya sim'de ve gerçek HttpCom'da (lab1) koşar.

    pytest                              sim (donanım yok)
    pytest --station=lab1               gerçek HttpCom (önce: asl-station apply lab1)
    pytest -k SRS-201                   yalnızca o gereksinimin testleri

Kimlik: dosya adı + test_tcNNN -> DEV_PYTEST-TC001 (rapor: results/<koşum>/report.html).
"""

from asl_testing import THIS_CASE, Level, Logic, Technique, check, expect, measure, spec, step, verify
from dev.channels import DevChannels
from dev.messages import DEVICE, HOST, data_report, data_request, mode_command, mode_status


@spec(description="This test case verifies that; the DEV answers a mode command on RS-422 with its new mode "
                  "in the mode status message.",
      requirements=["SRS-201", "SRS-202"], level=Level.HSI, technique=Technique.EP,
      preconditions=["DEV is powered", "RS-422 line is connected"])
def test_tc001_mode_command(comm):
    status = mode_status()                                       # RX: cihazdan beklenen
    with step("Test moduna geç", requirements=["SRS-201"]):
        cmd = mode_command(HOST, DEVICE, mode=1)                 # alanlar kurucuda da verilebilir
        comm.send(cmd)                                           # CONTROL = "rs422.p1": istasyonun adaptörü
        verify(what="Mode", msg=status, field="mode", expected=1, within=1.0, since=cmd)
    with step("Çalışma moduna geç", requirements=["SRS-201", "SRS-202"]):
        cmd = mode_command(HOST, DEVICE, mode=2)
        comm.send(cmd)
        verify(what="Mode", msg=status, field="mode", expected=2, within=1.0, since=cmd)
        verify(what="Error", msg=status, field="error", expected=0, within=1.0, since=cmd)


@spec(description="This test case verifies that; the DEV reports the value of a requested data item on "
                  "Ethernet within 1 s.",
      requirements=["SRS-210"], level=Level.HSI, technique=Technique.EP,
      preconditions=["DEV is powered", "Ethernet line is connected"])
def test_tc002_data_on_ethernet(comm):
    report = data_report()
    with step("Veri iste", requirements=["SRS-210"]):
        mark = report.rx_history.mark()
        request = data_request(HOST, DEVICE, item=7)
        comm.send(request)                                       # DATA = "ethernet.p1"
        rec = comm.wait_for(report, lambda r: r.item == 7, timeout=1.0, after=mark)
        check(what="Report Arrived", expected=True, actual=rec is not None, fatal=True)
        check(what="Report Value", expected=7000, actual=rec.snapshot().value)
        expect(what="Report Value", expected=(6990, 7010), actual=rec.snapshot().value, logic=Logic.IS_BETWEEN)


@spec(description="This test case verifies that; the DEV serves the RS-422 and Ethernet lines at the same time "
                  "without losing an answer.",
      requirements=["SRS-202", "SRS-210"], level=Level.HSI, technique=Technique.SCENARIO,
      preconditions=["DEV is powered"])
def test_tc003_both_lines(comm):
    status, report = mode_status(), data_report()
    with step("İki hatta birlikte", requirements=["SRS-202", "SRS-210"]):
        cmd = mode_command(HOST, DEVICE, mode=2)
        comm.send(cmd)
        for item in (1, 2, 3):
            comm.send(data_request(HOST, DEVICE, item=item))
        verify(what="Mode", msg=status, field="mode", expected=2, within=1.0, since=cmd)
        verify(what="Last Report", msg=report, field="item", expected=3, within=1.0, since=THIS_CASE)
        measure(what="Status Age", value=status.rx_age or 0.0, high=1.0, unit="s")


def test_station_lines(bench):
    """İstasyon dosyası: kanalı hangi adaptör taşıyor (sim'de "sim", lab1'de "httpcom")."""
    assert bench.station.via_of(DevChannels.CONTROL) in ("sim", "httpcom")
    assert bench.station.via_of(DevChannels.DATA) in ("sim", "httpcom")
