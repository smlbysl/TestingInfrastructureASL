---
name: asl-infra-dev
description: asl_testing altyapısını (dal v2.3-adapter-impl) analiz eder, tasarım notu yazıp onaydan sonra geliştirir; her değişiklikten sonra docs/local-ai md'lerini, kapsam kontrolünü ve asl-test-dev skill'ini günceller.
---

# asl_testing altyapısını analiz etme ve geliştirme

Altyapı: `asl_testing/` (repo `smlbysl/testinginfrastructureasl`, dal `v2.3-adapter-impl`).
Bu skill altyapının kendisini değiştirir. Altyapıyla test yazmak `asl-test-dev`'in işidir; bu skill her
değişiklikten sonra onu güncel tutar (adım 5). Eski testleri taşımak `asl-test-migration`'ın işidir.

## 0. Önce oku (her oturumda)

| Ne | Nerede | Neden |
|---|---|---|
| Konu dosyaları | `docs/local-ai/README.md` → `kullanim/01..16`, `eksikler/acik_noktalar.md` | Güncel kullanım, bilinen eksikler |
| Faz geçmişi | `docs/FAZLAR.md` | Her faz: ne geldi, hangi commit, ne bilerek dışarıda |
| Kullanım ve arayüz | `docs/USAGE.md`, `docs/UI.md`, `docs/TEST_API.md` | Kullanıcı kılavuzları |
| Bilinen hatalar | `docs/KNOWN_ISSUES.md` | K / B numaraları |
| Kod | ilgili modül + `tests/test_<modül>.py` | Tahmin etme: imzayı koddan oku |
| Örnek | `projects/example_project/` (+ `tests/`), `stations/sim.toml`, `lab1.toml` | Değişikliğin dokunacağı kullanım |

Kod ile doküman çelişirse kod doğrudur; farkı düzelt.

## Katmanlar

| Katman | Dosyalar | Not |
|---|---|---|
| Mesaj | `message/` (base, fields, signature, history, timing, endian, fault) | ctypes; alanlar `.val`'siz |
| Kanal | `channel/` (channel, framing) | Kanal yalnızca ad; neyin taşıdığı istasyonda |
| Runtime, olaylar | `runtime/`, `events/` | TX thread'leri, EventBus |
| Comm | `comm.py` | **Değişmez** (kullanıcı ilkesi) |
| Adaptör | `adapter/` (base: okuma tabanı; set: AdapterSet; uts/: UtsAdapter, Fake, Real, protocols, service/; link/: Serial, Udp; replay) | Yeni adaptör = `send` + `receive`; istasyonda `[via] class = "modül:Sınıf"` |
| Bench | `bench/` (bench, station, power, manual, node, dut, signals, group, variants), `psu/` | Kapsam: run / suite / test; güç aç-kapa ve DUT durumu geri alınmaz, history silinmez |
| Test katmanı | `testing/` (verify, log, rules, conditions, spec, variant, unittest_case, pytest_plugin) | step / soft_step YOK (projenin conftest'i) |
| Rapor | `report/` (record, procedure, match, html, doors, docx; komut `asl-report`) | Sonuç `results.jsonl`'den, adım metni test dosyasından; `kullanim/16` |
| Servisler | `services/` (comm_logger, errors, monitor) | Koşu dosyaları |
| Arayüz | `ui/` (sunucu, scaffold, header_edit, inbench, ...), `ui/web/` (React), `ui/static/` | `docs/UI.md`, `kullanim/12`, `13`; variant seçimi `ui/variantinfo.py` |

## 1. Analiz

1. Taban çizgisi: `python -m pytest -q` (2026-12-23 @ 601086f: 462 test; önce
   `pip install -e .[test,ui,report]`). Sayıyı not et. `test_manual.py::test_examples_run` zamana bağlıdır,
   yüklü makinede seyrek olarak kalır: tek başına yeniden koş, yine kalıyorsa gerçek hatadır.
2. İstenen konunun kodunu, testlerini, FAZLAR bölümünü oku; çağıranları bul (`grep -rn`).
3. Raporla: bugün ne var (imza + dosya:satır), ne eksik, riskler (thread, donanımda doğrulanmamış). UTS /
   donanım davranışını bilmiyorsan uydurma, soru listesi çıkar.

## 2. Tasarım (kod yazmadan önce)

Küçük düzeltme dışında önce kısa bir tasarım notu (kullanıcıya mesaj ya da `docs/TASARIM_<konu>.md`): ihtiyaç,
önerilen yapı (kısa kod örneği), değişecek / değişmeyecek dosyalar, açık sorular. Seçenek varsa birini öner.
**Kullanıcı "başla" demeden kodlama.**

Kullanıcının ilkeleri:
- Sade ve anlaşılır; tek yol. Karmaşıklık = anlaşılabilirlik, işlev azaltmak değil.
- **Geriye uyumluluk katmanı, eski yol alias'ı ekleme** (kullanıcı istemedi).
- Comm değişmez. pytest ve unittest aynı yetenekte.
- Kurallar ve verify testin gövdesinde istisna atmaz (rapor ve step mantığı etkilenmez); sonuç test sonunda.
- Yeni adaptör / güç modeli başka dosyaya dokunmadan eklenebilmeli (istasyonda `"modül:Sınıf"`).
- Projeye özgü ad yok (DEV, MODE_A, SRS-101).

## 3. Uygula

1. Kod + test birlikte (`tests/test_<modül>.py`); donanım yerine Fake / emülatör / yerel soket.
2. Kalan testleri yeniden koşarken yalnızca onları koş (`-k`); sonunda bir kez tüm suite.
3. Dışa açılan ad `asl_testing/__init__.py` `__all__`'a.
4. Testi değiştirerek / atlayarak yeşile çekme.
5. Arka plan thread'leri hata yüzünden ölmesin: olay (`LinkError`) ya da kural ihlali olarak görünür yap.
6. **Python 3.10** uyumlu: `tomllib` yedeksiz, `ExceptionGroup`, `typing.Self`, `StrEnum`, f-string içinde ters bölü yok.
7. Arayüz ön yüzü değiştiyse `cd ui/web && npm run build` (çıktı `asl_testing/ui/static`).

## 3a. Local AI işleri

`eksikler/acik_noktalar.md` bölüm L (L1 gerçek UTS adaptörü, L2 INI, L3 UTS dosyaları, L4 assertion sink'i, L5
spec biçimi, L6 yeni protokol, L7 PSU, L8 operatör penceresi, L9 raporda adımlar, L10 gerçek hatta hata enjeksiyonu). Her iş üç adım:

1. **Bul:** bilgiyi gerçek kaynaktan çıkar (wrapper kaynağı, INI, servis cevabı); kaynağıyla not et; bulamadığını sor.
2. **Kodla:** maddede adı geçen yere (`adapter/uts/real.py` TODO'ları, `service/`, projede Sink). Fake tarafı da aynı davranışa getir.
3. **Doğrula:** maddedeki kabul testi (`tests/test_real_uts_adapter.py`, `docs/local-ai/uts_adapter.md`). Sonra tüm suite.

Yeni UTS protokolü (CAN, CameraLink ...): UTS'deki tanımı tara → `adapter/uts/protocols.py`'ye `Protocol` alt
sınıfı (+ config anahtarları) → `UtsAdapter` eşlemesi → `FakeUtsAdapter` → `tests/test_<protokol>.py`
(gönder, al, inject) → satırda `protocol = "<ad>"`. Biten maddeyi eksikler dosyasından sil.

## 4. Dokümanları güncelle

| Değişiklik | Güncellenecek |
|---|---|
| Her faz / özellik | `docs/FAZLAR.md`: yeni `## Faz N` (commit'ler, ne geldi, bilerek dışarıda) |
| Kullanım değişti | `docs/local-ai/kullanim/<konu>.md` (imza → tek satır amaç → kısa örnek; tekrar yok), `docs/USAGE.md` |
| Genel API eklendi / değişti | `python docs/local-ai/araclar/kapsam_kontrolu.py` **iki bölümü de "yok"** çıkana kadar md'ye ekle; yeni modülü betiğin `MODULES`'ına ekle; yalnızca gerçekten iç olanı `INTERNAL`'a |
| Arayüz değişti | `docs/UI.md` + `kullanim/12_arayuz.md` / `13_proje_yapisi.md` + `tools/manual/arayuz.md` (görünüm değiştiyse `tools/manual/img/`) |
| Test yazarının gördüğü API değişti | `docs/TEST_API.md` + `tools/manual/kod.md` |
| `tools/manual/*` değişti | `python tools/manual/build.py` (HTML kılavuzlar `docs/kilavuz/`), sonra `python -m pytest tests/test_manual.py` |
| Katman, thread ya da akış değişti | `docs/DESIGN.md` + `tools/build_architecture.py` → `python tools/build_architecture.py` (`docs/architecture.html`) |
| Rapor / DOORS çıktısı değişti | `kullanim/16_rapor_doors.md` |
| Proje dosyaları klasörü varsa (`/mnt/project-files/`) | Aynaları yenile: `local-ai-v23/` + `.zip` (docs/local-ai, skill'ler), `guide/v23/` (kılavuzlar) |
| Sihirbaz şablonu (`ui/scaffold.py`) değişti | `kullanim/13` klasör tablosu, `kullanim/04` fixtures örneği |
| Eksik kapandı / yeni eksik | `docs/local-ai/eksikler/acik_noktalar.md` |
| Bilinen hata | `docs/KNOWN_ISSUES.md` |

Doküman örneklerini gerçekten koş: örnek projede geçici `tests/test_zz_doc.py` (ya da `asl-ui new /tmp/x` ile
yeni proje) → `python -m pytest`; sonra geçici dosyayı ve `logs/runs`'ı sil. Dil Türkçe, sade.

## 5. asl-test-dev skill'ini güncelle

Test yazarın gördüğü bir şey değiştiyse `.claude/skills/asl-test-dev/SKILL.md`:

1. Yeni API test yazarken kullanılacak mı? → "Yaz" kurallarına satır / desen.
2. İmza / ad değişti mi? → örnek kodu düzelt; örnek gerçekten koşmalı.
3. Kaldırılan / yasaklanan → çıkar, "yapma" olarak ekle.
4. "Altyapı sürümü" satırını yeni commit'e çek.

Eski testleri taşıma biçimi de değiştiyse (`Channel`, `BenchTestCase`, `verify_*`, proje düzeni)
`asl-test-migration/SKILL.md`'deki eşleme tablosunu ve şablonları düzelt, şablonları sihirbaz projesinde koş.

Repo dosyasını düzenle, aynı commit'e koy. Claude.ai'da kayıtlı skill ise `propose_skills` ile öner.

## 6. Commit ve rapor

- Dal `v2.3-adapter-impl`. Başka thread'ler de push eder: **force push yok**; push öncesi
  `git fetch origin v2.3-adapter-impl && git merge --no-edit FETCH_HEAD`, testleri yeniden koş, sonra push.
- `v2.1-*`, `v2.2-adapter`, `v2.2-adapter-bench-dev`'e dokunma; kullanıcı söylemeden merge yok.
- Commit mesajı İngilizce, kısa. Etiket push'u bu ortamdan olmaz; komutu FAZLAR.md'ye yaz.
- Rapor (Türkçe, kısa): ne değişti (dosya), test sayısı önce / sonra, güncellenen dokümanlar ve skill, kapsam
  kontrolü sonucu, donanımda doğrulanacaklar, açık sorular.
