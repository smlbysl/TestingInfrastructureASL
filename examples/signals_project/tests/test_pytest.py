"""pytest: aynı testler iki variant'ta da koşar. Testler mesajı değil modeli görür (bench.signals).

    pytest                          sim_a (variant A, RS422)
    pytest --station=sim_b          sim_b (variant B, MIL-1553, 6 + 4 mesaj)
    pytest --station=lab_b          gerçek istasyon, variant B

@variant("A") / @variant("B"): yalnızca o variant'ta koşar, diğerinde SKIP.
"""

import time

import pytest

from asl_testing import NotInVariant, variant
from asl_testing.bench.dut import State
from dev.signals.variant_b import status_b1


@pytest.fixture
def operational(dut):
    """Ön koşul: DUT çalışıyor (gerekirse güç verir)."""
    dut.ensure(State.OPERATIONAL)
    return dut


# ---------------------------------------------------------------- ortak gereksinimler (iki variant)

def test_status_reaches_operational(signals, operational):
    """Durum çalışıyor (mode 2) ve bütün alanlar aynı anda tutarlı."""
    rec = signals.status.wait(mode=2, since="test", timeout=2.0)   # geçmişte geldiyse hemen döner
    assert rec, "mode 2 gelmedi"
    s = rec.value                                                   # o anki tam model
    assert s.pbit == 1
    assert s.nav.quality == 2 and s.nav.satellites >= 4
    assert max(s.temps) < 850                                       # 85.0 °C
    assert all(4500 <= v <= 5500 for v in s.voltages)
    assert s.sw_version == b"1.4.2"


def test_boot_sequence_in_history(signals, dut):
    """Açılışta mode 0 -> 1 -> 2: geçmişte mode ilk ne zaman 1 oldu, 2'ye ne zaman geçti."""
    dut.power_cycle(off_time=0.1)
    assert signals.status.wait(mode=2, timeout=2.0)
    first1 = signals.status.history.first(mode=1)                  # test başından beri ilk mode == 1
    first2 = signals.status.history.first(mode=2)
    assert first1 and first2 and first1.timestamp < first2.timestamp
    modes = [new for _, _, new in signals.status.history.changes("mode")]
    assert modes[-3:] == [0, 1, 2] or modes[-2:] == [1, 2]


def test_wait_with_a_condition(signals, operational):
    """Alanlar üzerinde koşul: lambda ya da alan başına fonksiyon."""
    assert signals.status.wait(lambda s: s.nav.speed > 10 and s.uptime > 0, timeout=1.0)
    assert signals.status.wait(temps=lambda t: max(t) < 850, timeout=1.0)


def test_command_with_many_fields(signals, operational):
    """Bir set() birden fazla alanı (iç içe olanlar dahil) değiştirir; B'de 4 mesaja yayılır."""
    assert signals.command.set(mode_req=4, nav_ref={"lat": 391234567}, limits=[100] * 16)
    rec = signals.status.wait(submode=4, timeout=1.0)
    assert rec and rec.value.nav.lat == 391234567


def test_every_record_of_the_test(signals, operational):
    """Testteki bütün kayıtlarda bir koşul: where / values."""
    time.sleep(0.3)
    assert len(signals.status.history.where(mode=2)) >= 3
    assert all(t > 0 for t in signals.status.history.values("uptime"))


def test_ibit(operational):
    """DUT IBIT'i signals.command ile ister (dev/dut.py), sonucu modelden okur."""
    assert operational.run_ibit(timeout=2.0).passed


def test_periodic_command(comm, signals, operational):
    """Komut periyodik gider; test bitince durur (bench.end_test)."""
    signals.command.set(send=False, mode_req=1)
    signals.command.start(period=0.05)
    first = signals.command.messages[0]
    first.has_sent()
    assert comm.wait_sent(first, timeout=1.0) >= 1


def test_record_tells_where_fields_came_from(signals, operational):
    rec = signals.status.wait(mode=2, timeout=1.0)
    assert rec.complete
    assert rec.source("mode") in ("status_a", "status_b1")
    assert rec.age("temps") is not None and rec.age("temps") < 0.05


# ---------------------------------------------------------------- yalnızca bir variant

@variant("A")
def test_serial_number(signals, operational):
    """Seri numarası yalnızca A'nın arayüzünde var."""
    assert signals.status.value.serial == b"SN-000123"


@variant("B")
def test_serial_not_in_b(signals, operational):
    with pytest.raises(NotInVariant):
        signals.status.value.serial


@variant("B")
def test_parts_of_one_cycle(signals, operational):
    """B: 6 parça aynı çevrim sayacıyla birleşir; ham mesaj da kullanılabilir."""
    rec = signals.status.wait(mode=2, timeout=1.0)
    assert rec.complete
    assert rec.source("voltages") == ("status_b2", "status_b3")    # iki parçadan
    raw = signals.status.message(status_b1)                        # bench'in nesnesi
    assert raw.rt == 5 and raw.subaddress == 1


@variant("B")
def test_missing_part_makes_an_incomplete_record(signals, sim, operational):
    """Bir parça eksik gelirse o çevrimin kaydı complete=False (log'a uyarı düşer)."""
    sim.drop = "status_b3"                                          # her ikinci çevrimde gönderilmez
    mark = signals.status.mark()
    time.sleep(0.4)
    records = signals.status.history.since(mark)
    assert any(not r.complete for r in records) and any(r.complete for r in records)


@variant("B")
def test_parts_in_any_order(signals, sim, operational):
    """Parçalar karışık sırayla gelse de aynı sayaçlılar bir kayıt olur."""
    sim.shuffle = True
    mark = signals.status.mark()
    time.sleep(0.4)
    records = signals.status.history.since(mark)[2:]               # başlangıçta yarım kalmış çevrim hariç
    assert records and all(r.complete for r in records)


def test_partial_view(signals, operational):
    """partial: parçalar geldikçe güncellenen model (B'de çevrimin ortasında karışık olabilir)."""
    assert signals.status.partial.mode == 2
