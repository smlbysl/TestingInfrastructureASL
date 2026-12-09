"""Signals tanımı: ortak model + iki variant. [tool.asl] signals = "dev.signals:DevSignals"

    bench.signals.status     giriş (DUT -> bench): wait, history, value
    bench.signals.command    çıkış (bench -> DUT): set, send, start, stop

Variant'ı istasyon dosyası seçer (variant = "A" / "B").
"""

from asl_testing import Interface
from dev.signals.model import Command, Status
from dev.signals.variant_a import VARIANT_A
from dev.signals.variant_b import VARIANT_B

DevSignals = Interface(
    inputs={"status": Status},
    outputs={"command": Command},
    variants=[VARIANT_A, VARIANT_B],
)
