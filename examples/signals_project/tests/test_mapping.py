"""Eşleme denetimi: donanım yok, bench açılmaz. Modelin her alanı her variant'ta bir mesajdan geliyor mu,
her mesaj alanı modele gidiyor mu? Eksik / fazla / iki kez eşlenen alan varsa hepsini tek hatada söyler."""

from asl_testing import check_signals
from dev.signals import DevSignals


def test_every_variant_maps_the_whole_model():
    assert check_signals(DevSignals) == {"A": ["command", "status"], "B": ["command", "status"]}


def test_variant_a_is_one_copy():
    """A'da gövde = model: durum tek 236 baytlık kopya."""
    part, = DevSignals.plans("A")["status"].parts
    assert part.copies == [(9, 0, 236)] and part.values == []


def test_variant_b_parts():
    plan = DevSignals.plans("B")["status"]
    assert [p.cls.__name__ for p in plan.parts] == [f"status_b{i}" for i in range(1, 7)]
    assert plan.parts_of("nav.speed") == [0] and plan.parts_of("voltages") == [1, 2]
    assert plan.parts_of("serial") == []                    # B'de yok (absent)
