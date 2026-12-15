---
name: asl-infra-dev
description: asl_testing test altyapısını derinlemesine analiz eder, eksik ve hataları bulur, tasarım notu yazıp onaydan sonra geliştirir; her değişiklikten sonra dokümanları ve asl-test-dev skill'ini günceller.
---

# asl_testing altyapısını analiz etme ve geliştirme

Altyapı: `asl_testing/` (repo `smlbysl/testinginfrastructureasl`, dal `v2.2-adapter-bench-dev`).
Bu skill altyapının kendisini değiştirir. Altyapıyla test yazmak `asl-test-dev` skill'inin işidir; bu skill
her değişiklikten sonra onu güncel tutar (adım 5).

## 0. Önce oku (her oturumda)

| Ne | Nerede | Neden |
|---|---|---|
| Konu dosyaları | `docs/local-ai/README.md` → `kullanim/`, `eksikler/acik_noktalar.md` | Güncel kullanım ve bilinen eksikler |
| Kararlar | `docs/DESIGN.md` (Tasarım 1–14; her bölümün "Uygulandı" / "Karar bekleyenler" notu) | Neden böyle; neyin bilerek yapılmadığı |
| Bilinen hatalar | `docs/KNOWN_ISSUES.md` | K / B numaraları |
| Kod | ilgili modül + `tests/test_<modül>.py` | Tahmin etme: imzayı koddan oku |
| Geçiş notları | `docs/MIGRATION.md` | Davranış değişikliklerinin listesi; davranış değiştiren her işte güncelle |
| Örnekler | `examples/usage/`, `examples/{bench,station,signals}_project/` | Değişikliğin dokunacağı kullanım |

Kod ile doküman çelişirse kod doğrudur; dokümandaki farkı not et ve düzelt.

## Katmanlar (nereye dokunduğunu bil)

Paket kökünde yalnızca giriş noktaları var: `__init__.py`, `comm.py`, `cli.py`, `pytest_plugin.py`, `_compat.py`.
Yeni modülü köke koyma; ait olduğu klasöre koy (yoksa adı içeriğini anlatan yeni bir klasör aç). Eski kök yolları
(`asl_testing.dut`, `asl_testing.rules` ...) `_compat.py` ile çalışır; yeni kod ve dokümanlarda yeni yolları kullan.

| Katman | Dosyalar | Not |
|---|---|---|
| Mesaj | `message/` (base, fields, signature, history, state, endian, registry, fault) | ctypes; `fault.py` hata enjeksiyonu (`msg.inject`) |
| Kanal / framing | `channel/` | Kanal yalnızca mantıksal ad; "protocol" kelimesi kanalda yok |
| Runtime | `runtime/` (rx, tx, dispatcher, transport, clock, timer) | Kanal başına TX thread'i; okuma adaptörde |
| Olaylar | `events/` | EventBus, olay tipleri |
| Comm | `comm.py` | **Değişmez** (kullanıcı ilkesi); yeni iş yanına katman olarak gelir |
| Adaptör | `adapter/` (base: `Adapter` 4 metot + `Polled`; httpcom/; link/: `LinkAdapter` yeni fiziksel hat tabanı; set.py, filters.py) | HttpCom: Fake / Real, config_check, test sonunda config/filtre geri alma; seri, UDP; AdapterSet. **Gömülü HttpCom servisi** `adapter/httpcom/service/` (+ `defaults.toml`); INI biçimi `httpcom/ini.py`, istemci `httpcom/client.py` local AI yazar |
| İstasyon | `station/` (file, via = kayıt tablosu, vias/ = adaptör türleri dosya başına, httpcom, tool) | toml, `asl station`; yeni adaptör türü = `vias/` altına tek dosya + `@via`, ya da istasyonda `via = "modül:Sınıf"` |
| Bench | `bench/`: `bench.py`, `run.py` (paylaşılan bench), `scope.py` (for_suite / for_run), `power.py`, `manual.py`, `node.py`, `dut.py`; `psu/` | Test istasyonu ve parçaları; kapsam: test / suite (test grubu) / run, güç ve DUT durumu geri alınmaz, history koşu boyu |
| Test yazma | `testing/`: `testcase.py` (BenchTestCase), `checks.py`, `marks.py`, `preconditions.py`, `rules.py`, `spec.py`, `strict.py`, `trace.py`; kökte `pytest_plugin.py` | pytest ve unittest aynı davranır |
| Rapor | `report/`: `run_report.py` (report.json, test klasörleri), `html.py` + `template.html`, `live.py`, `bench_info.py`, `unittest_runner.py` (`asl unittest`) | |
| Ayarlar / komut | `station/settings.py` (`[tool.asl]` + istasyon dosyası; `station_apply` açılışta otomatik kurulum; kaldırılanlar tablosu), `cli.py` (`asl` komutu) | Komut satırında yalnızca `--station`; yeni ayar = `station/settings.py` DEFAULTS'a anahtar (seçenek / ortam değişkeni EKLEME) |
| Arayüz | `ui/` (sunucu), `ui/web/` (React), `ui/static/` (derlenmiş) | `asl ui`; `docs/UI.md`, `kullanim/16` |
| Signals | `signals/` | Variant'tan bağımsız model |
| Servisler | `services/` (comm_logger, monitor) | |

## 1. Analiz

1. Taban çizgisi: `python -m pytest -q` (2026-12-13 ayar sadeleştirmesinden sonra 471 geçer; `pyserial` yoksa
   seri testleri atlanır). Sayıyı not et.
2. İstenen konunun kodunu, testlerini ve DESIGN bölümünü oku; çağıranları bul (`grep -rn`).
3. Raporla: bugün ne var (imza + dosya:satır), ne eksik, hangi kararlar etkileniyor, riskler (thread, geriye
   uyumluluk, donanımda doğrulanmamış kısım). Varsayım yapma; HttpCom / donanım davranışını bilmiyorsan
   kullanıcıya soru listesi çıkar.

## 2. Tasarım (kod yazmadan önce)

Küçük hata düzeltmesi dışında önce `docs/DESIGN.md`'ye yeni bir `## Tasarım N: <konu>` bölümü yaz:
ihtiyaç, önerilen yapı (kısa kod örneğiyle), değişecek dosyalar, değişmeyecekler, açık sorular.
Seçenek varsa bir tanesini öner. **Kullanıcı onaylamadan kodlama.**

Kullanıcının ilkeleri (tasarımda uygula):
- Olabildiğince sade; aşırı koruma ve gereksiz katman yok. Eski yapı takip edilebilir kalsın.
- Comm değişmez; eski testler Bench'siz eski haliyle koşabilmeli; eski adlar mümkünse çalışmaya devam eder.
- Modüler: her donanım / model tek dosya, kayıt tablosuyla (`@via`, `@psu_type` gibi). **Yeni adaptör, güç modeli
  ya da servis altyapının başka hiçbir dosyası değiştirilmeden eklenebilmeli**: kütüphane içinde tek dosya + kayıt
  dekoratörü, ya da kütüphane dışından istasyon dosyasında `"modül:Sınıf"`. Sabit ad listesi / if-elif zinciri yazma.
  Güç kaynağı modeli `asl_testing/psu/<ad>.py` dosya adıyla kendiliğinden bulunur; SCPI kaynak `ScpiPsu`'dan
  türer (`kullanim/12`).
- Ad kuralı: servis **HttpCom**; kod, doküman ve örneklerde projeye özgü ad yok (DEV, MODE_A, SRS-101).
- pytest ve unittest aynı yetenekte olmalı.
- Komut satırı seçeneği ya da ortam değişkeni ekleme: ayar `[tool.asl]` / istasyon dosyasına (`station/settings.py`),
  komut `asl <alt komut>` olarak (`cli.py` COMMANDS). Göreli yollar proje köküne göre, `{asl}` = paket.

## 3. Uygula

1. Kod + test birlikte. Yeni davranışın testi `tests/test_<modül>.py`'ye; donanım gerekiyorsa sahte
   (FakeHttpComAdapter, emülatör, yerel soket) ile.
2. Geçmeyen testleri yeniden koşarken yalnızca onları koş (`-k`); sonunda bir kez tüm suite.
3. Dışa açılan ad `asl_testing/__init__.py` `__all__`'a eklenir.
4. Testi değiştirerek / atlayarak yeşile çekme.
   Yeni adaptör sınıfı `super().__init__()` çağırır (filtre, akış tamponu tabanda kurulur).
5. Arka plan thread'leri (TX, okuma, kural, bekçi) bir hata yüzünden ölmemeli: hatayı olay (`LinkError`,
   kural ihlali) ya da ERROR olarak görünür yap, sessiz PASS bırakma. `pytest examples/usage` ayrı koşulur.
6. Kod **Python 3.10** ile çalışmalı (kullanıcı makinesi 3.10): 3.11+ özelliği kullanma (`tomllib` yedeksiz,
   `ExceptionGroup`, `typing.Self`, `StrEnum`, `datetime.UTC`, hashable `slice`, f-string içinde ters bölü /
   aynı tırnak). Ayrıntı ve kontrol komutu: `docs/local-ai/README.md` "Python sürümü".

## 3a. Local AI işleri (HttpCom, istasyon, donanım)

`eksikler/acik_noktalar.md` bölüm L'deki işler (L0 servisi göm, L1 HttpClient … L11 donanım) burada,
kullanıcının makinesinde yapılır. Sıra: L0 → L5 → L4 → L1/L2 → L3 → L11, sonra `examples/httpcom_project`
lab1 uçtan uca. Servis, INI biçimi ve istemci **kütüphanenin içine** yazılır (kullanıcı kararı:
`asl_testing/adapter/httpcom/service/`, `ini.py`, `client.py`; varsayılanlar `service/defaults.toml`), test
projesine değil. Her işin üç parçası var; sırayla uygula:

1. **Bul:** maddede yazan bilgiyi gerçek kaynaktan çıkar (HttpClient / wrapper kaynağı, servis klasörü, INI,
   servis cevabı). Bulduğunu kaynağıyla (dosya:satır ya da istek/cevap) not et; bulamadığını uydurma,
   kullanıcıya sor.
2. **Kodla:** maddede adı geçen dosyaya (ör. `adapter/httpcom/real.py`, `station/vias/<tür>.py`, `httpcom` config
   sınıfları); yer tutucu anahtarı gerçeğiyle değiştir, sahte (Fake) tarafı da aynı davranışa getir.
3. **Doğrula:** maddedeki kabul testi. HttpCom için `real_httpcom/` kabul testleri (`pytest real_httpcom`)
   gerçek servise karşı; bu testleri yeşile çekmek için değiştirme, kod yanlışsa kodu düzelt, test yanlışsa
   gerekçesini rapora yaz ve kullanıcıya sor. Sonra tüm suite (sahte ile) yine geçmeli.

Biten maddeyi eksikler dosyasından sil ve ilgili `kullanim/` dosyasını güncelle (adım 4). Donanım yoksa
(L11) kodlama yapma; kullanıcıya çalıştıracağı komutu ve beklenen çıktıyı ver.

## 3b. Yeni HttpCom protokolü ekleme (CAN, CameraLink ...)

Rehber `kullanim/11_yeni_protokol_ekleme.md`. Sıra:

1. HttpCom'u tara: protokol adı (`set_protocol_type` yolu), interface numaralandırması, gönderme / alma
   gövdesi, config ve filtre anahtarları. Rehberdeki tarama tablosunu doldur.
2. `Link` enum'a ad, protokol config sınıfı (alan adı = HttpCom anahtarı, `to_body` / `from_body`),
   `LINK_PROTOCOLS` ve `HttpComAdapter` `protocols` eşlemesi, `station/vias/httpcom.py` `config_type`.
3. Gerekirse kanal sınıfı (ör. byte sırası) ve proje mesaj tabanı deseni.
4. Fake HttpCom'a ekle; `tests/test_<protokol>.py` (gönder, al, inject, config yaz/oku).
5. Gerçek servisle `real_httpcom/` altına kabul testi; rehberdeki doküman listesini güncelle.

## 4. Dokümanları güncelle

| Değişiklik | Güncellenecek |
|---|---|
| Her uygulanan tasarım | `docs/DESIGN.md` bölümüne "Uygulandı (commit)" notu |
| Kullanım değişti | `docs/local-ai/kullanim/<konu>.md` (imza → tek satır amaç → kısa örnek; tekrar yok) |
| Genel API eklendi / değişti | `python docs/local-ai/araclar/kapsam_kontrolu.py` boş çıkana kadar ilgili md'ye ekle (yeni iç kanca ise betikteki `INTERNAL`'a) |
| Eksik kapandı / yeni eksik | `docs/local-ai/eksikler/acik_noktalar.md` (maddeyi sil ya da ekle) |
| Örnek etkilendi | `examples/` ilgili proje ve README'si (Türkçe) |
| Bilinen hata | `docs/KNOWN_ISSUES.md` |
| Davranış değişti (eski kullanım farklı sonuç verir) | `docs/MIGRATION.md` "Davranış değişiklikleri" |
| Kılavuz / tasarım belgesi | `/mnt/project-files/guide/` ve `design/` kaynakları (varsa; kullanıcıya sor) |

Doküman dili Türkçe, sade; standart tarzı (kural numarası, durum etiketi, faz bölümleri) yok.

## 5. asl-test-dev skill'ini güncelle

Altyapıda test yazarın gördüğü bir şey değiştiyse `asl-test-dev` güncellenir. Kontrol listesi:

1. Yeni API test yazarken kullanılacak mı? → `asl-test-dev` "Yaz" kurallarına bir satır ya da desen ekle.
2. İmza / ad değişti mi? → skill'deki örnek kodu ve kuralı düzelt; örnek kod gerçekten koşmalı
   (örnek projede bir test dosyasına koyup `pytest` ile dene).
3. Bir şey kaldırıldı ya da yasaklandı mı? → skill'den çıkar, "yapma" olarak ekle.
4. Eksik kapandı mı? → skill'deki "eksikler A5" gibi atıfları kaldır.
5. Skill'deki "Altyapı sürümü" satırını yeni commit'e çek.

Skill'in yeri: repoda `.claude/skills/asl-test-dev/SKILL.md` (ve proje dosyalarında
`local-ai/skills/asl-test-dev/SKILL.md`). Repo dosyasını düzenle ve aynı commit'e koy. Claude.ai'da kayıtlı
skill ise değişikliği `propose_skills` ile öner (dosyayı düzenlemek kayıtlı skill'i değiştirmez).

## 6. Commit ve rapor

- Dal `v2.2-adapter-bench-dev`; `v2.1-*` ve `v2.2-adapter`'a dokunma; kullanıcı söylemeden merge yok.
- GUI / arayüz işi için push yok (yalnızca tartışma); diğer işler bench-dev'e push edilebilir, kullanıcı
  aksini söylemediyse.
- Commit mesajı İngilizce, kısa: ne değişti ve neden.
- Rapor (Türkçe, kısa): ne değişti (dosya), test sayısı önce / sonra, güncellenen dokümanlar ve skill,
  donanımda doğrulanması gerekenler, açık sorular.
