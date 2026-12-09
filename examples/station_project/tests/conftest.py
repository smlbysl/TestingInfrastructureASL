"""Fixture'lar asl_testing eklentisinden (bench, comm, adapter, rules, dut); burada yalnızca simülasyon cihazı."""

import pytest


@pytest.fixture
def device(adapter):
    """Cihaz gibi paket gönderir: yalnızca simülasyonda (via sim). Gerçek istasyonda test atlanır."""
    if not hasattr(adapter, "inject"):
        pytest.skip("cihaz simülasyonu yok: bu test --station=sim içindir")

    def send(msg):
        adapter.inject(msg.channel, msg.pack())
    return send
