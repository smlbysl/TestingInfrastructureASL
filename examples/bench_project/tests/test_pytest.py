"""pytest örnekleri: her hattın TX / RX mesajı, DUT, iki düğüm, güç ve operatör. Test istasyonu bilmez.

    pytest                                  sim
    pytest --station=full                   laboratuvar (stations/full.toml)
    pytest --station=hand-sim                 toml'suz bench
    pytest --phase=powerup                  yalnızca açılış testleri

Fixture'lar: bench (koşu boyu açık), comm (her test temiz başlar), dut (fazın başlangıç durumunda).
"""

import pytest

from asl_testing.bench.dut import State
from dev.channels import DevChannels
from dev.messages import bus_poll, clock_ack, ctrl_command, ctrl_status, data_report, data_request


# ---------------------------------------------------------------- her hat: bir TX, bir RX

@pytest.mark.phase("operational")
def test_ctrl_command_and_status(comm, dut):
    """CTRL (rs422.p1): TX ctrl_command, RX ctrl_status."""
    status = ctrl_status()
    assert comm.wait_new(status, timeout=1.0) >= 1                  # RX: DUT'un durumu (heartbeat)
    assert status.mode == 2
    cmd = ctrl_command(command=1)                                   # TX: IBIT iste
    comm.send(cmd)
    assert comm.wait_sent(cmd, timeout=1.0) == 1


@pytest.mark.phase("operational")
def test_bus_poll_and_reply(comm, bench, dut):
    """BUS (rs485.p2): RX bus_poll (DUT sorar), TX bus_reply (sensör düğümü cevaplar)."""
    poll = bus_poll()
    reply = bench.node("sensor").reply                              # TX'i düğümün mesajı
    reply.has_sent()
    assert comm.wait_new(poll, timeout=2.0) >= 1                    # RX
    assert comm.wait_sent(reply, timeout=1.0) >= 1                  # TX: düğüm cevapladı


@pytest.mark.phase("operational")
def test_data_request_and_report(comm, dut):
    """DATA (ethernet.p1): TX data_request, RX data_report."""
    report = data_report()
    mark = report.rx_history.mark()
    comm.send(data_request(item=7))
    rec = comm.wait_for(report, lambda r: r.item == 7, timeout=1.0, after=mark)
    assert rec is not None and rec.snapshot().value == 7000


@pytest.mark.phase("operational")
def test_clock_tick_and_ack(comm, bench, dut):
    """MON (ethernet.p2): TX clock_tick (saat düğümü periyodik basar), RX clock_ack (DUT onaylar)."""
    ack = clock_ack()
    assert comm.wait_new(ack, timeout=1.0) >= 1
    assert bench.node("clock").acks > 0


# ---------------------------------------------------------------- DUT

@pytest.mark.phase("powerup")
def test_boot_to_operational(dut):
    """Açılış: güç ver, çalışır duruma gelme süresi."""
    dut.power_on()
    took = dut.wait_state(State.OPERATIONAL, timeout=2.0)
    assert took < 2.0


@pytest.mark.phase("operational")
def test_ibit(dut):
    result = dut.run_ibit(timeout=2.0)
    assert result.passed


# ---------------------------------------------------------------- düğümler

@pytest.mark.phase("operational")
def test_sensor_node_answers_with_readings(comm, bench, dut):
    sensor = bench.node("sensor")
    sensor.readings = {0: 11, 1: 22, 2: 33}                         # yalnızca bu test için
    sensor.reply.has_sent()
    assert comm.wait_sent(sensor.reply, timeout=2.0) >= 1
    assert sensor.reply.value in (11, 22, 33)                       # mesaj nesnesi son gönderileni tutar


@pytest.mark.phase("operational")
def test_sensor_node_scenario_no_answer(comm, bench, dut):
    bench.node("sensor").scenario = "no_answer"                    # test bitince "normal"e döner
    sensor = bench.node("sensor")
    sensor.reply.has_sent()
    assert comm.wait_new(bus_poll(), timeout=2.0) >= 1
    assert comm.wait_sent(sensor.reply, timeout=0.3) == 0


def test_clock_node_runs_between_tests(comm, bench):
    """Saat düğümü koşu boyunca basar: bu test hiçbir şey başlatmadan clock_tick gönderilir."""
    tick = bench.node("clock").tick
    tick.has_sent()
    assert comm.wait_sent(tick, timeout=1.0) >= 1


# ---------------------------------------------------------------- güç ve operatör

def test_power_on_off(bench):
    bench.power.on()
    assert bench.power.is_on
    bench.power.off()
    assert bench.power.is_on is False


def test_power_values_when_there_is_a_supply(comm, bench):
    """Güç kaynağı olan istasyonda (httpcom_psu, link_psu, full): değer değiştir, ölç; test bitince geri."""
    if not hasattr(bench.power, "set"):
        pytest.skip("bu istasyonda güç kaynağı yok")
    bench.power.set(voltage=24.0)
    bench.power.on()
    assert bench.power.psu.settings(bench.power.outputs[0]).voltage == 24.0


def test_operator_step(bench):
    bench.manual.step("DUT'un ön panel LED'ine bakın")              # sim: hemen Tamam; lab: popup
    assert bench.manual.verify("LED yeşil mi?")
