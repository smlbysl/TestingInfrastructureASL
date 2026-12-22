# Proje yapısı, sihirbaz, header

## Klasör yapısı

Sabit yapı zorunlu değil (`[tool.asl]` yerleri söyler), ama yeni proje böyle kurulur:

```
<component>/
  pyproject.toml          [tool.asl] + [tool.pytest.ini_options] (pythonpath = ["."]; lib pip ile kurulmaz)
  asl-ui.bat, asl-ui.sh, .vscode/tasks.json
  lib/project/            settings.py (ENDIAN), types.py, channels.py, header.py, conditions.py, rules.py, fixtures.py
  lib/icd/                messages.py (mesaj sınıfları), instances.py (testlerin kullandığı nesneler)
  lib/helpers/            projenin yardımcıları
  stations/sim.toml       her kanal sim UTS'de
  test_cases/             conftest.py (yalnızca pytest_plugins), test_*.py
  logs/                   koşu klasörleri (repoya girmez)
```

| Dosya | İçine ne yazılır |
|---|---|
| `lib/project/settings.py` | `ENDIAN = "little"` |
| `lib/project/types.py` | `Length16`, `Counter8`, `CRC16` ve kendi alan tiplerin ([01_mesajlar.md](01_mesajlar.md#alan-tipleri)) |
| `lib/project/channels.py` | `class Channels(ChannelSet)` |
| `lib/project/header.py` | `ProjectBase` + aileler (header düzenleyici yazar) |
| `lib/project/conditions.py` | `@precondition_def`, `@event_def` |
| `lib/project/rules.py` | `project_rules()` |
| `lib/project/fixtures.py` | `bench`, `each_class`, `each_test` |
| `lib/project/nodes.py`, `dut.py` | Node ve DUT sınıfları (gerekirse; istasyondan `"lib.project.nodes:DeviceNode"`) |
| `lib/icd/messages.py` | `class status(Family1): _fields_ = [...]` |
| `lib/icd/instances.py` | `STATUS = status(DEV, TEST, 0x50)` |

Alt klasördeki conftest `pytest_plugins` kullanamaz; orada `from lib.project.fixtures import *`.

## Sihirbaz

Arayüzde Dosya → Yeni proje (ad, kanallar, header şablonu, örnek mesaj ve test, isteğe bağlı `git init`). Komutla:

```bash
asl-ui new ../radar --name radar --channel CTRL=rs422.p0:rs422:0 --channel DIAG=ethernet.p1:ethernet:1
cd ../radar && python -m pytest          # örnek test sim'de geçer
```

Kanal biçimi `ATTR=ad:protokol:interface` (protokol: rs422, ethernet, mil1553). Dolu klasör reddedilir.
`--no-example` örnek mesaj ve testi yazmaz, `--git` `git init` yapar. `ATTR=` verilmezse addan üretilir.

`--variant A --variant B` (sihirbazın son adımında "A, B"): `instances.py`, `messages.py` ve `sim.toml` yerine şunlar gelir
([15_variant.md](15_variant.md)); `[tool.asl] variants`, `Bench(variants=VARIANTS)` ve `signals` fixture'ı da yazılır.

| Dosya | İçine ne yazılır |
|---|---|
| `lib/project/variants.py` | `VARIANTS`: bütün farklar |
| `lib/icd/signals.py` | Ortak adlar: `Status(RxGroup)`, `DeviceSignals(Signals)` |
| `lib/icd/variant_a/` | `messages.py` (sınıflar), `__init__.py` (`SignalsA.build()`) |
| `stations/sim_a.toml` | Variant başına bir istasyon, `variant = "A"` |

- **Aç**: `[tool.asl]` varsa açar; yoksa **Bağla** kanal / header / mesaj modülü / istasyon / log yerini seçtirir ve
  yalnızca `[tool.asl]` yazar.
- **Farklı kaydet**: boş klasöre kopya; `logs/`, `stations/local.toml`, `.venv`, `.git`, önbellek ve yedekler
  kopyalanmaz. "Yalnızca iskelet" testleri almaz.

Python'dan (`asl_testing.ui.scaffold`): `render(name, channels, header=None, example=True, variants=None) -> {yol: metin}`,
`create(folder, name, channels, ...)`, `save_as(src, dst, skeleton=False, name="")`, `inspect(folder)`,
`candidates(folder)`, `link(folder, settings)`, `default_channels()`; hata `ScaffoldError`.

## Header düzenleyici

Arayüzde Bench → Header. Tek kaynak `[tool.asl] projects`'in ilk sınıfının dosyası (`lib/project/header.py`).

Düzenlenen: alanlar (ad, tip, dizi boyu, kurucuda mı, sıra), `endian=`, `_channel`, `_direction`, `_timing`,
aileler (`_signature` alanları ya da `None`, kendi `_channel`; yeni / silme). Sihirbazın yazdığı biçimdeki
`__init__` yeniden yazılır; elle yazılmış kurucuya, yorumlara ve kendi metotlarına dokunulmaz.

"Farkı ve etkiyi göster" (`header_edit.plan`): mesaj başına eski → yeni boy; kurucu değişince değerleri sırayla
veren çağrılar (dosya:satır, düzeltilmez); silinen / adı değişen alanın kullanıldığı yerler; yüklenemeyen mesaj
modülleri; aynı kanalda aynı signature'lı aileler. Yüklenmeyen header ve mesajı olan aileyi silmek kaydı engeller.
Kayıt sha ile, yedek `<logs>/.source-backup/`.

Python'dan (`asl_testing.ui.header_edit`): `template(channel_expr)`, `header_file(project)`, `parse(text, base)`,
`read(project)`, `edit_text(text, spec)`, `scan_uses(root, classes, names)`, `probe(project, source)`,
`impact(...)`, `plan(project, spec)`, `apply(project, spec, sha, backup_dir)`; hata `HeaderError`.
`header_probe.run(project, source)` boyları ayrı süreçte hesaplar.

**Yerel AI için:** header'ı elle değiştirdiysen `lib/icd/instances.py`'deki kurucu çağrılarını ve adla kullanılan
alanları kendin düzelt, sonra `python -m pytest` koş. Header boyu değiştiyse eski koşuların traffic.csv'si yanlış çözülür.
