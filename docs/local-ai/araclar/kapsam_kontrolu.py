"""Doküman kapsam kontrolü: asl_testing'in genel adları docs/local-ai/ md'lerinde geçiyor mu?

    python docs/local-ai/araclar/kapsam_kontrolu.py              (repo kökünden)
    python kapsam_kontrolu.py <repo kökü> <md klasörü>

Çıktı: (1) __all__'da olup md'lerde hiç geçmeyen adlar, (2) test yazarın kullandığı modüllerde md'de geçmeyen
metot / fonksiyonlar. Bench'in kendi çağırdığı kancalar (begin, attach, enter_phase ...) bilerek yazılmaz;
listede kalmaları normaldir. Yeni genel API eklendiyse (1) boş olmalı.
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


INTERNAL = {"begin", "end", "attach", "enter_phase", "leave_phase", "on_action", "on_violation", "step_open",
            "take_failures", "summary", "variants_of", "skip_variant", "predicate", "opened", "spec_of",
            "report_id", "strict_validators", "parse_revision", "requirement_revision", "revisions",
            "project_channels", "msg_name", "run_station", "next_seq", "used_up", "apply_fault",
            "reads", "manual_for", "subscriptions", "push", "keep_begin", "keep_since", "undo_kept",
            "begin_case"}
MODULES = ["comm", "bench", "run", "preconditions", "scope", "services.comm_logger", "services.monitor.service", "dut", "node", "rules", "checks", "marks", "signals.view", "testcase", "power",
           "manual", "trace", "spec", "message.base", "message.history", "message.fault", "adapter.base"]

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
            ms = [k for k, v in vars(obj).items() if not k.startswith("_") and k not in INTERNAL
                  and (callable(v) or isinstance(v, property)) and not has(k)]
            if ms:
                count += 1
                print(f"   {name}.{n}: {', '.join(ms)}")
        elif inspect.isfunction(obj) and n not in INTERNAL and not has(n):
            count += 1
            print(f"   {name}.{n}()")
if not count:
    print("   yok")
sys.exit(1 if missing else 0)
