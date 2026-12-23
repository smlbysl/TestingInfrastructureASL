---
name: asl-test-dev
description: asl_testing (dal v2.3-adapter-impl) ile yeni test yazar (pytest ya da unittest; @spec, verify, kurallar, ön koşul / olay, node, DUT, güç); testleri sim istasyonunda koşup koşu dosyalarını kontrol eder.
---

# asl_testing ile test geliştirme

Bu skill altyapıyı **kullanır**, değiştirmez. `asl_testing/` altında bir eksik görürsen uydurma yolla tamamlama:
rapora yaz (altyapı işi `asl-infra-dev`'in). Eski testleri taşımak `asl-test-migration`'ın işidir.

Altyapı sürümü (asl-infra-dev günceller): `v2.3-adapter-impl` 57db202 (Faz 13, rapor / DOORS, `verify_wait`; `LengthSplitter`).

## 0. Önce oku

| Ne | Nerede |
|---|---|
| Konu dosyaları | `docs/local-ai/kullanim/` (liste `docs/local-ai/README.md`) |
| Hangi konu nerede | mesaj, alanlar, history, Comm `01`; kanal, istasyon, filtre `02`; Bench ve kapsamlar `03`; fixtures, BenchTestCase `04`; verify, log `05`; kurallar `06`; ön koşul / olay `07`; node, DUT `08`; güç `09`; @spec `10`; replay `11`; arayüz `12`; proje yapısı `13`; olaylar `14`; variant `15`; adımlar, rapor, DOORS `16` |
| Eksikler | `docs/local-ai/eksikler/acik_noktalar.md` (desteklenmeyen şeye test yazma) |
| Projenin tanımları | `lib/project/` (channels, header, conditions, rules, fixtures, nodes, dut), `lib/icd/` (messages, instances) |
| İstasyonlar | `stations/*.toml`; varsayılan `[tool.asl] station`, koşuda `ASL_STATION` |
| Örnek testler | `test_cases/test_example.py` (sihirbaz), altyapı reposunda `projects/example_project/tests/` |

Kullanıcıdan gelenler: gereksinimler (id + metin), test edilecek davranış, istasyon. Belirsizse (gereksinim id'si,
süre, alan anlamı) tahmin etme, sor.

## 1. Karar ver

| Soru | Seçim |
|---|---|
| pytest mi unittest mi | Söylenmediyse pytest. unittest ise projenin `BenchTestCase` tabanı (`station`, `channels`, `projects`, `rules`, `log_dir`) |
| Cihaz durumu | Her test aynı durumdan başlasın: `@precondition("operational")` (projede `@precondition_def`). Bir kez olan olay (açılış, IBIT) ve onu inceleyen testler: `@event_def` + sınıfta `@after_event`, testler `bench.event_record(...)` okur |
| Arka plan koşulu | Kural: `@rules(...)` (test / sınıf), test içinde `bench.rules.add(...)`; her testinki `lib/project/rules.py` `project_rules()` |
| Variant | Bir özelliğe bağlı test: `@variant(has="status.serial")`, adıyla `@variant("A")` (sınıf ya da test); gelen veriyi ortak adla oku: `signals.status.mode`, `.wait(mode=4, after=mark)`, `.history.first(mode=1)`; komutu `signals.command.send(mode_req=4)` ile gönder; kural `Range("status", "mode", 0, 7)`, node / DUT `@on("status.mode")`; mesajlar `bench.signals`'tan, aynısından yeni nesne yaratma; variant'a göre değişen sınır / süre `bench.values.<ad>`, testte variant'a göre `if` yazma |
| Güç | `bench.power.on/off/cycle`, PSU varsa `set` / `measure`; modeli testte değil istasyonda (`[power] type`) |
| Normal mi sağlamlık mı | `@spec(type="normal" / "robustness")`; DUT'a bozuk paket göndermek: `cmd.inject(Fault.bad_checksum())`, sonra `send` (yalnızca uzunluk yanlış olsun: `Fault.bad_length(+2) + Fault.good_checksum()`; liste `01`); ardından doğru paketle DUT'un çalıştığını da doğrula; DUT'tan bozuk paket beklenen testte `bench.rules.expect_violation("crc", count=1)` ya da `allow("integrity")` |
| Sim'de cihaz | İstasyonda `[nodes]` varsa node cevaplar; yoksa testte `device_sends(bench, msg)` (FakeUtsAdapter `inject`) |

## 2. Yaz

Dosya `test_cases/test_<konu>.py`. Aşağıdaki örnek sihirbazın yaptığı projede (`asl-ui new`) sim'de geçer:

```python
"""Status of the device (sim: the status is played into the simulated UTS)."""

import time

import pytest

from asl_testing import BenchTestCase, Direction, NotReceived, Range, rules, spec
from asl_testing.testing.verify import soft_verify_between, verify_equal, verify_true
from lib.icd.instances import STATUS, STATUS_ARGS
from lib.icd.messages import example_status


def device_sends(bench, msg) -> None:
    """Simulation only: msg arrives as if the device had sent it."""
    ch = msg.channel
    bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(msg.pack()))


@spec(id="TC-STATUS-01", requirements=["SRS-101"], description="The status value is reported", type="normal",
      priority="high")
@rules(Range(STATUS, "value", 0, 100))
def test_status_value(bench):
    STATUS.has_new()
    device_sends(bench, example_status(*STATUS_ARGS, direction=Direction.TX, value=7))
    verify_equal(bench.comm.wait_new(STATUS, timeout=1.0), 1, "Status count")
    verify_equal(STATUS.value, 7, "Status value")
    soft_verify_between(STATUS.value, 0, 10, "Status range")


@spec(id="TC-STATUS-02", requirements=["SRS-102"], description="No status without power", type="robustness")
@rules(NotReceived(STATUS))
def test_no_status(bench):
    time.sleep(0.2)                                     # "bu süre boyunca gelmesin"
    verify_true(not STATUS.rx_history.since(bench.test_mark), "No status in this test")


class TestStatusUnittest(BenchTestCase):
    """The same with unittest (the station, channels and projects from one base class of the project)."""
    from lib.project.fixtures import STATION as station, PROJECTS as projects, LOG_DIR as log_dir
    from lib.project.channels import Channels as channels
    from lib.project.rules import project_rules as rules

    def test_status_value(self):
        STATUS.has_new()
        device_sends(self.bench, example_status(*STATUS_ARGS, direction=Direction.TX, value=9))
        verify_equal(self.bench.comm.wait_new(STATUS, timeout=1.0), 1, "Status count")
```

Kurallar:
- Her test `bench` fixture'ını alır; `each_class` / `each_test` (autouse) kapsamları kendisi açar. Testin
  başlattığı periyodikler, aboneler, kurallar, filtreler, güç değerleri, node öznitelikleri sonunda geri alınır.
  Güç aç / kapa ve DUT durumu geri alınmaz; mesaj geçmişi koşu boyunca kalır: bu testin paketleri
  `msg.rx_history.since(bench.test_mark)`.
- Her test `@spec(id=..., requirements=[...], description=..., type=..., priority=...)` alır; değerleri sabit yaz
  (arayüz yalnızca sabitleri düzenler). `id` DOORS'taki anahtardır: verildikten sonra değiştirme.
- Doğrulama `verify_*` (hata → test durur) ya da `soft_verify_*` (devam, sonda FAILED); her birinin `name`'i
  raporda görünen addır. Çıplak `assert` yerine `verify_*`.
- Adımlar (`with step("...")` / `soft_step`) altyapıda yok: projenin conftest'inde varsa onu kullan; yoksa adım yazma,
  testi küçük tut. Adım metni ve içindeki doğrulamalar raporda ve DOORS'ta test adımı olur: metni ne yapıldığını
  anlatsın, doğrulama yardımcı fonksiyonda değil testin gövdesinde dursun (`16`).
- Gereksinimin süreli istediği cevap ("1 s içinde mode 4") doğrulamadır: `mark = bench.mark()`, komutu gönder,
  `verify_wait(status, mode=4, timeout=1.0, after=mark, name="...")`.
- Hazırlık beklemesi doğrulama değildir: `bench.comm.wait_new` / `wait_for(after=mark)` / `wait_sent` / `bench.dut.wait_state` ile; önce
  `msg.has_new()` ile sayacı sıfırla ya da `mark = msg.rx_history.mark()` al. `time.sleep` yalnızca "bu süre
  boyunca olmasın" için ve kısa.
- Alanlar `.val`'siz: `status.messageCounter == 4`, `cmd.messageCounter = 7`. Birden fazla alanı birlikte okumak
  için `snapshot()`.
- DUT: `bench.dut.ensure()` (olmazsa ERROR), `bench.dut.request("IBIT", timeout=...)`, negatif test
  `reached=False`. Node davranışı `bench.node("device").scenario = "..."`; geri almaya gerek yok.
- Kural ihlali testi durdurmaz; seviyesi sonucu belirler (fail → FAILED, error → ERROR, warn → yalnızca satır).
- Mesaj nesnesini `lib/icd/instances.py`'den al (pytest ve unittest); testte aynı mesajdan yeni RX nesnesi yaratma,
  paketler ona gider.
- Arayüzle uyum: projenin `bench` fixture'ı `current_bench()`'e bakıyor olmalı (sihirbaz öyle yazar); bozma.
- Python 3.10 uyumlu yaz; projeye özgü cihaz / firma adı yazma.

## 3. Koş ve kontrol et

1. Kökten: `python -m pytest test_cases/test_<konu>.py` (sim istasyonu). Başka istasyon:
   `ASL_STATION=stations/<ad>.toml python -m pytest ...`. unittest: `python -m unittest discover -s test_cases`.
2. Kalan testte sebep: test mi, sim node mu, altyapı mı. Altyapıysa düzeltme, rapora yaz. Yeniden koşarken
   yalnızca kalan testleri koş.
3. Koşu klasörü `logs/<tarih_saat>_<istasyon>/`: `traffic.csv`'de `TEST_END <test> PASSED`, `spec.csv`'de id ve
   gereksinimler, `errors.log` boş mu, kalan testte `results.jsonl` (adım, beklenen, gerçekleşen).
   Okunur rapor ve DOORS dosyaları: `asl-report`; koşmadan prosedür: `asl-report --procedure`.
4. Gerçek istasyon kullanıcıdadır: komutu ver, koşma. Arayüzden izlemek / koşmak isterse `asl-ui --open`
   (ya da `asl-ui.bat`).

## 4. Teslim

Kullanıcıya: yazılan dosyalar, test → gereksinim tablosu, sim sonucu (geçen / kalan), kapsanmayan gereksinimler,
altyapıda bulunan eksikler. Commit / push kullanıcı isterse.
