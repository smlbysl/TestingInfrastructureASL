---
name: asl-test-dev
description: asl_testing altyapısıyla yeni test yazar (pytest ya da unittest; @spec, step, check, kurallar, DUT, düğüm, Signals); testleri sim istasyonunda koşup raporu kontrol eder.
---

# asl_testing ile test geliştirme

Bu skill altyapıyı **kullanır**, değiştirmez. `asl_testing/` altında bir eksik görürsen testi uydurma
yollarla tamamlama: eksikliği rapora yaz (altyapı işi `asl-infra-dev` skill'inin).
Mevcut eski testleri altyapıya taşımak için `asl-test-migration` skill'i var; bu skill yeni test yazar.

Altyapı sürümü (asl-infra-dev günceller): `v2.2-adapter-bench-dev` @ `7c5cfd3`.

## 0. Önce oku

| Ne | Nerede |
|---|---|
| Konu dosyaları | `docs/local-ai/kullanim/` (yalnızca işe gerekenler; liste `docs/local-ai/README.md`) |
| Hangi konu hangi dosyada | mesaj / bekleme / Fault `01`; kanal, istasyon, filtre `02`; Bench, fixture, BenchTestCase `06`; DUT, düğüm `07`; kurallar `08`; Signals `09`; @spec, step, check, verify, strict, rapor `10`; güç, operatör `12`; variant `13`; test / suite / koşu kapsamı `14`; ayarlar ve `asl` komutu `15`; arayüz `16` |
| Eksikler | `docs/local-ai/eksikler/acik_noktalar.md` (desteklenmeyen bir şeye test yazma) |
| Projenin tanımları | `dev/` (ya da `projects/<proje>/`): `messages.py`, `channels.py`, `dut.py`, `nodes.py`, `signals/` |
| İstasyonlar ve ayarlar | `stations/*.toml`, `pyproject.toml [tool.asl]` (station, benches, station_check, station_apply, strict, requirements, hardware, `[tool.asl.report]`; `kullanim/15`). Komut satırı seçeneği yalnızca `--station` (unittest `ASL_STATION`), `--phase`, `-k`; `--bench`, `--asl-*`, `--no-asl-*`, `--no-station-check` ve `ASL_BENCH` vb. kaldırıldı |
| Kütüphanede olmayan adaptör | Projede bir `Adapter` / `LinkAdapter` sınıfı, istasyonda `via = "modül:Sınıf"`; altyapıya dokunma (`kullanim/02` "Yeni adaptör ekleme") |
| Örnek testler | `examples/usage/`, `examples/bench_project/tests/`, `examples/signals_project/tests/`, `examples/httpcom_project/tests/` (RS-422 + Ethernet, gerçek HttpCom; başlangıç projesi) |
| HttpCom | Servis ve gerçek adaptör kütüphanede (`asl_testing/adapter/httpcom/`, gömülü servis `service/`); istasyonda `[httpcom]` yolu yazılmaz, yalnızca ezilir (`{asl}/...`, proje köküne göre göreli) |

Kullanıcıdan gelenler: gereksinimler (id + metin), test edilecek davranış, hangi istasyon / variant.
Belirsizse (gereksinim id'si, beklenen süre, alan anlamı) tahmin etme, sor.

## 1. Karar ver

| Soru | Seçim |
|---|---|
| pytest mi unittest mi | Kullanıcı söylemediyse pytest. unittest ise `BenchTestCase` ya da projenin ondan türeyen tabanı (`kullanim/06`) |
| Mesaj mı Signals mı | Proje `[tool.asl] signals` tanımlıysa (variant'lı proje) ortak gereksinimler `signals` ile, her variant'ın sim istasyonunda koş (`--station=sim_a`, `sim_b`); variant'a özgü olan `@variant("A")`, olmayan alan `NotInVariant` (`kullanim/13`) |
| Güç / operatör | `bench.power.on/off/cycle`, PSU'da `set` / `measure`; operatöre `bench.manual.step` / `verify` (`kullanim/12`). Kaynak modeli testte değil istasyonda: `[power] type = "cpx400dp" \| "genesys" \| "n5700" \| "scpi" \| "modül:Sınıf"` |
| DUT durumu | Fazı seç: `powerup` (DUT kapalı başlar), `operational`, `malfunction` (sonda güç çevrimi) |
| Kapsam | Varsayılan test başına; grup / koşu boyu kurulum `for_suite` / `for_run` / `@precondition(scope=)`; `powerup` fazında DUT yalnızca grubun ilk testinden önce kapanır, sınıfın testleri aynı açılışı inceler (`kullanim/14`) |
| Normal mi sağlamlık mı | `kinds=[Kind.NORMAL]` / `[Kind.ROBUSTNESS]`; DUT'a bozuk paket: `msg.inject(Fault...)`; DUT'tan bozuk paket beklenen testte `@allow("integrity")` ya da `rules.expect_violation` |

## 2. Yaz

Dosya `tests/test_<konu>.py`; test adı `test_tcNNN_<amaç>` (kimlik `KONU-TCNNN` buradan türer, `id` yazma).

```python
import time

import pytest

from asl_testing import (BenchTestCase, Fault, Kind, Level, Technique, THIS_CASE, check, measure, require, spec,
                         step, verify)
from dev.messages import ctrl_command, ctrl_status


@spec(description="This test case verifies that; the DUT reports mode 2 within 1 s after the mode command.",
      requirements=["SRS-101", "SRS-102"], level=Level.HSI, technique=Technique.EP,
      preconditions=["DUT is OPERATIONAL"])
@pytest.mark.phase("operational")
def test_tc001_mode_command(comm, dut):
    status, cmd = ctrl_status(), ctrl_command(command=2)
    with step("Mod komutu", requirements=["SRS-101"]):
        require(what="DUT State", expected="OPERATIONAL", actual=dut.state.name)    # olmazsa ERROR
        t0 = time.time()                                    # Record.host_time time.time() saatinde
        comm.send(cmd)
        verify(what="Mode", msg=status, field="mode", expected=2, within=1.0, since=cmd, fatal=True)
    with step("Süre", requirements=["SRS-102"]):
        answer = status.rx_history.last()                   # verify'ın bulduğu paket ya da sonrası
        measure(what="Answer Time", value=answer.host_time - t0, high=1.0, unit="s")


@spec(description="This test case verifies that; the DUT ignores a command whose checksum is wrong.",
      requirements=["SRS-103"], kinds=[Kind.ROBUSTNESS], level=Level.HSI, technique=Technique.EP,
      preconditions=["DUT is OPERATIONAL"])
@pytest.mark.phase("operational")
def test_tc002_bad_checksum(comm):
    status, cmd = ctrl_status(), ctrl_command(command=1)    # 1 = IBIT: geçerli olsa mod 3 olurdu
    with step("Bozuk komut", requirements=["SRS-103"]):
        mode = verify(what="Mode Before", msg=status, field="mode", expected=2, within=1.0, since=THIS_CASE).mode
        cmd.inject(Fault.bad_checksum())                    # yalnızca bir sonraki gönderim bozuk
        comm.send(cmd)
        time.sleep(0.5)                                     # "bu süre boyunca değişmesin"
        check(what="Mode After", expected=mode, actual=status.snapshot().mode)
        comm.send(cmd)                                      # hatasız gönderim: komut işlenir
        verify(what="Mode Valid Cmd", msg=status, field="mode", expected=3, within=1.0, since=cmd)


class ModeTests(BenchTestCase):
    phase = "operational"

    @spec(description="This test case verifies that; the DUT reports mode 2 after the mode command (unittest).",
          requirements=["SRS-101"], level=Level.HSI, technique=Technique.EP, preconditions=["DUT is OPERATIONAL"])
    def test_tc003_mode_command(self):
        status, cmd = ctrl_status(), ctrl_command(command=2)
        with step("Mod komutu", requirements=["SRS-101"]):
            self.send(cmd)
            verify(what="Mode", msg=status, field="mode", expected=2, within=1.0, since=cmd)
```

Kurallar:
- Testin yaptığı her şey test sonunda geri alınır. Grup (sınıf / modül) ya da koşu boyu kalacak kurulum
  `with bench.for_suite():` / `for_run()` içinde ya da `@precondition(fn, scope="suite")` ile; gücü açmak için
  `@precondition(power_on)` (asla kapatmaz), DUT durumu için `dut_state(State.X)`. Güç ve DUT durumu geri alınmaz.
  Alınan veri koşu boyu kalır: bu testinkiler `rx_history.this_case()` (`kullanim/14`).
- Her test `@spec` alır: description `"This test case verifies that;"` ya da `"Bu test durumu;"` ile başlar
  (8+ kelime), requirements, level, technique, preconditions dolu (strict modda zorunlu).
- Testi standarttaki test adımları gibi sıralı `with step("başlık", requirements=[...]):` bloklarına böl; her
  gönderim + bekleme + doğrulama kendi adımında. Her `step` gereksinimini söyler ve en az bir doğrulama içerir;
  gereksinimler `@spec`'inkilerin alt kümesi; iç içe adım yok. Sonuç `result.json` `steps` / `report.html`
  (`kullanim/10` "step").
- Doğrulama rapora giren sarmallarla (`kullanim/10`): `verify(what, msg, field, expected, within, since)` gelen
  pakette değer bekler (since: gönderilen mesaj, `THIS_CASE`, zaman ya da işaret); `check` / `expect` o anki
  değer; `measure(what, value, low, high, unit)` ölçüm + sınır; `require` ön koşul (olmazsa ERROR, FAIL değil).
  Devamı anlamsızsa `fatal=True`. Tip karıştırma (int / bool / Enum).
- Bekleme `verify` / `wait_for` / `wait_new` / `wait_sent` / `signals.<g>.wait` ile; `time.sleep` yalnızca
  "süre boyunca olmasın" durumlarında ve kısa.
- `wait_for` kullanıyorsan göndermeden önce `mark()` al, `after=mark` ver (`verify(since=cmd)` bunu kendi yapar).
  Çok alanı birlikte okumak için `snapshot()`. Süre ölçümünde `time.time()` (`Record.host_time` o saatte).
- unittest: `BenchTestCase` alt sınıfı, `phase = "operational"` sınıf alanı; `self.comm`, `self.dut`,
  `self.send`, `self.expect_value`, `self.send_and_expect` ... (`kullanim/06`). `@spec`, `step`, `verify` aynı.
- Ön koşul: `dut.ensure(State.OPERATIONAL)`, faz işareti ya da `@precondition(fn)`; ön koşul olmazsa ERROR
  olur, FAIL değil.
- `@spec` alanları: description, requirements, level (`Level.HSI` ...), technique, kinds, preconditions,
  isteğe bağlı title, postconditions, priority, suite, version, `history=[Change(...)]`, author, notes;
  `id` yazma (`kullanim/10`).
- Arka plan koşulları (sayaç, periyot, aralık, tek alan) kural olarak: hazır kurallar `rules.add(Counter(...),
  Periodic(...), Range(...))`, modül / sınıf / test için `@use_rules(...)`, bilerek ihlal `@allow(ad)` ya da
  `rules.expect_violation(ad)`, geçici `rules.suspended(ad)`, koşullu `when(...).then(...)`; projeye özgü
  koşul `@rule` fonksiyonu, durumlu olan `MessageRule` alt sınıfı (`kullanim/08`).
- Düğüm davranışı testte değişir (`bench.node("sensor").scenario = "no_answer"`), sonraki test için geri
  almaya gerek yok.
- Testin başlattığı periyodikler, aboneler, güç değerleri, HttpCom config ve filtresi test sonunda geri alınır.
  Geri alınamayan bir şey testi ERROR yapar (`not taken back: ...`): test hatası değil, istasyon / altyapı
  sorunudur, raporla. Kendi kuralın istisna atarsa test ERROR (`rule crashed`).
  `inject` edilmiş hata `times` kadar gönderimde kalır; `times=None` verdiysen `msg.inject(None)` ile kaldır.
- Ad kuralı: servis "HttpCom"; projeye özgü cihaz / firma adı yazma, projenin `dev/` adlarını kullan.

Desenler için kısa yollar: istek-cevap, periyodik, sessizlik (`NotReceived`, `expect_not_sent`), bozuk paket
(DUT'a: `msg.inject(Fault.bad_checksum())`, traffic.csv'de `TX-FAULT`; DUT'tan: `adapter.inject` + `@allow("integrity")`), açılış süresi (`phase("powerup")` + `dut.wait_state`), geçmiş
sorgusu (`rx_history.between`, `signals.status.history.changes`): örnekleri `kullanim/01`, `07`, `08`, `09`.

## 3. Koş ve kontrol et

0. Python 3.10 ve üstü; test kodunda da 3.11+ özelliği kullanma (`typing.Self`, `StrEnum`, `ExceptionGroup`,
   f-string içinde ters bölü yok).
1. Donanımsız: `pytest tests/test_<konu>.py` (`[tool.asl] station = "sim"`); unittest için
   `asl unittest discover -s tests -t .`. Gerekirse `[tool.asl] strict = true`.
2. Geçmeyen testte sebep: test mi, simüle DUT mu, altyapı mı. Altyapıysa düzeltme, rapora yaz.
3. `results/<koşum>/` altında kontrol et: test klasörü `KONU-TC001_<HHMMSS>/` var, `result.json`'da
   adımlar ve check'ler, `trace_matrix.csv`'de gereksinimler beklenen durumda (`COVERED` / `NORMAL_ONLY` ...).
   Göz ile bakmak için `report.html` (koşum klasöründe).
4. Gerçek istasyon kullanıcıdadır: komutu ver (`asl station status <ist>`, `asl station apply <ist>`,
   `pytest --station=<ist>`), koşma. Arayüzden koşmak isterse `asl ui --open`.

## 4. Teslim

Kullanıcıya: yazılan dosyalar, test → gereksinim tablosu, sim sonucu (geçen / kalan), kapsanmayan
gereksinimler, altyapıda bulunan eksikler (varsa). Repoya commit / push kullanıcı isterse.
