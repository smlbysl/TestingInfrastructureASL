"""pytest örneği: test istasyonu bilmez. Aynı dosya her istasyonda koşar:

    pytest                          sim ([tool.asl] station)
    pytest --station=lab1           HttpCom
    pytest --station=lab2           USB Moxa + UDP
    pytest --bench=classic-lab2     klasik Bench (adaptörler sınıfta)
"""

from asl_testing import Direction
from dev.channels import DevChannels
from dev.project import DEVICE, HOST, command, diag_report, status


def test_command_goes_out(comm):
    cmd = command(HOST, DEVICE)                          # kanalı CONTROL (mesaj tanımında)
    cmd.command = 3
    comm.send(cmd)                                       # CONTROL'ü hangi adaptör taşıyorsa ondan gider
    assert comm.wait_sent(cmd, timeout=1.0) == 1


def test_status_arrives(comm, device):
    answer = status()                                    # RX: cihazdan beklenen
    answer.has_new()
    sent = status(direction=Direction.TX)
    sent.mode = 2
    device(sent)                                         # simülasyon: cihaz gönderdi
    assert comm.wait_new(answer, timeout=1.0) == 1
    assert answer.mode == 2


def test_report_on_ethernet(comm, device):
    report = diag_report()                               # kanalı DIAG = "ethernet.p1"
    sent = diag_report(direction=Direction.TX)
    sent.code = 0x55
    device(sent)
    assert comm.wait_for(report, lambda r: r.code == 0x55, timeout=1.0)


def test_which_adapter_carries_a_channel(bench):
    if bench.station is not None:                        # istasyon dosyasıyla: satırın via'sı
        assert bench.station.via_of(DevChannels.CONTROL) in ("sim", "httpcom", "serial")
        assert bench.station.line(DevChannels.DIAG)["via"] in ("sim", "httpcom", "udp")
    assert bench.adapter is not None                     # tek adaptör ya da AdapterSet (birden fazla via)


def test_power(bench):
    bench.power.on()                                     # [psu] varsa PSU, yoksa operatör (sim: hemen Evet)
    assert bench.power.is_on
