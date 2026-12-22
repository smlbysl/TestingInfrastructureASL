"""Doküman kapsam kontrolü (dal v2.3-adapter-impl): asl_testing'in genel adları docs/local-ai/ md'lerinde geçiyor mu?

    python docs/local-ai/araclar/kapsam_kontrolu.py              (repo kökünden)
    python kapsam_kontrolu.py <repo kökü> <md klasörü>

Çıktı: (1) __all__'da olup md'lerde hiç geçmeyen adlar, (2) MODULES'taki modüllerde md'de geçmeyen metot /
fonksiyonlar. INTERNAL: altyapının kendi çağırdığı ve md'de bilerek ayrıca anlatılmayan adlar. Yeni bir modül
eklendiyse MODULES'a ekle. İkisi de "yok" olmalı; değilse md'yi tamamla (INTERNAL'a yalnızca gerçekten iç olanı koy).
"""

import glob
import importlib
import inspect
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
docs = Path(sys.argv[2]) if len(sys.argv) > 2 else root / "docs" / "local-ai"
sys.path.insert(0, str(root))
import asl_testing  # noqa: E402

text = "".join(Path(f).read_text(encoding="utf-8") for f in glob.glob(str(docs / "**" / "*.md"), recursive=True))


def has(name: str) -> bool:
    return re.search(r"\b" + re.escape(name) + r"\b", text) is not None


INTERNAL = {"from_buffer_copy", "deliver", "fail", "see", "to_host", "polled", "encode", "sent_time", "items",
            "simulate", "connect", "disconnect", "faulty"}
MODULES = ["comm", "bench.bench", "bench.station", "bench.node", "bench.dut", "bench.power", "bench.manual",
           "bench.signals", "bench.variants", "bench.group", "testing.variant",
           "testing.rules", "testing.conditions", "testing.verify", "testing.log", "testing.spec",
           "testing.unittest_case", "message.base", "message.history", "message.fields", "message.timing", "message.fault",
           "channel.channel", "channel.framing", "adapter.base", "adapter.set", "adapter.replay",
           "adapter.uts.adapter", "adapter.uts.fake", "adapter.link.base", "ui.inbench", "ui.scaffold",
           "ui.header_edit"]

missing = [n for n in asl_testing.__all__ if not has(n)]
print("1) __all__ içinde md'de geçmeyen:", ", ".join(missing) or "yok")
print("2) modüllerde md'de geçmeyen metot / fonksiyon (iç kancalar hariç):")
count = 0
for short in MODULES:
    name = "asl_testing." + short
    mod = importlib.import_module(name)
    for n, obj in vars(mod).items():
        if n.startswith("_") or getattr(obj, "__module__", None) != name:
            continue
        if inspect.isclass(obj):
            if not has(n):
                count += 1
                print(f"   {name}.{n} (sınıf)")
            ms = [k for k, v in vars(obj).items() if not k.startswith("_") and k not in INTERNAL
                  and (inspect.isfunction(v) or isinstance(v, (property, classmethod, staticmethod)))
                  and not has(k)]
            if ms:
                count += 1
                print(f"   {name}.{n}: {', '.join(ms)}")
        elif inspect.isfunction(obj) and n not in INTERNAL and not has(n):
            count += 1
            print(f"   {name}.{n}()")
if not count:
    print("   yok")
sys.exit(1 if missing or count else 0)
