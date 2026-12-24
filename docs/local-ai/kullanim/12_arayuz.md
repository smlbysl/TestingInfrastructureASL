# Arayüz (asl-ui)

Kullanıcı kılavuzu `docs/UI.md`. Burada yerel AI'ın bilmesi gerekenler: başlatma, projeyi nasıl bulduğu, testlerin
arayüzle uyumlu olması için ne gerektiği, kodun nerede olduğu.

## Başlatma

| Komut | Ne yapar |
|---|---|
| `asl-ui init` | Proje köküne `asl-ui.bat`, `asl-ui.sh`, `.vscode/tasks.json` yazar (varsa dokunmaz) |
| `asl-ui --root <proje> --open` | Sunucuyu başlatır (127.0.0.1:8765, doluysa sıradaki port), tarayıcıyı açar |
| `asl-ui new <klasör> [--name N] [--channel ATTR=ad:protokol:no ...] [--variant AD ...] [--no-example] [--git]` | Yeni proje ([13_proje_yapisi.md](13_proje_yapisi.md)) |
| `python -m asl_testing.ui ...` | Aynısı |

Seçenekler: `--root`, `--results` (koşu klasörleri), `--host`, `--port`, `--token` (erişim anahtarı), `--open`,
`--new` (açık olsa da yenisi). Başka makineden: `--host 0.0.0.0 --token <gizli>`; POST'lar `X-ASL: 1` ister.
Kurulum: `pip install -e .[ui]` (tomlkit ile).

VS Code: *Tasks: Run Task* → *ASL: Arayüzü aç*; sayfa *Simple Browser: Show* ile VS Code içinde de açılır. Testler
VS Code Test panelinden koşulursa arayüz koşu klasöründen izler.

## `[tool.asl]`

```toml
[tool.asl]
channels = "lib.project.channels:Channels"
projects = ["lib.project.header:ProjectBase"]       # ilki header düzenleyicinin dosyası
messages = ["lib.icd.messages", "lib.icd.instances"]
rules = "lib.project.rules:project_rules"          # arayüzün açtığı Bench'in ortak kuralları
stations = "stations"
variants = "lib.project.variants:VARIANTS"        # cihazın variant'ları varsa
logs = "logs"
station = "sim"                                    # varsayılan istasyon
```

Bu anahtarları yalnızca arayüz okur. `report = true` ve `[tool.asl.doors]` ise rapor içindir ([16](16_rapor_doors.md)).

Arayüzün başlattığı koşu `ASL_STATION` ve `ASL_LOG_DIR` verir; fixtures.py / conftest bunları okumalı.

## Testler arayüzle uyumlu olsun diye

1. `bench` fixture'ı önce `current_bench()`'e bakar ([04_pytest_unittest.md](04_pytest_unittest.md)).
2. İstasyon ve log klasörü `ASL_STATION` / `ASL_LOG_DIR`'den.
3. Ortak kurallar `project_rules()` fonksiyonunda ve `[tool.asl] rules`'ta.
4. Bench `log_dir` ile açılır (arayüz traffic.csv / errors.log / spec.csv / results.jsonl'i izler).
5. Dekoratörler sabit değerli yazılır (`@spec(id="TC-1", ...)`): arayüz yalnızca sabitleri düzenler.

## Özellikler (sekmeler)

| Yer | Ne yapar |
|---|---|
| Bench → İstasyon dosyası | `stations/*.toml` düzenleme (`[interfaces]`, via bölümleri, `[power]`, `[nodes]`, `[dut]`); kaydetmeden önce ayrı süreçte kurulum denetimi; yedek `stations/.backup/` |
| Bench → Etkileşimli | Seçili istasyonla Bench'i ayrı süreçte açar: güç, DUT `request`, node özellikleri, mesaj gönderme / periyodik |
| Bench → Header | Header düzenleyici ([13_proje_yapisi.md](13_proje_yapisi.md#header-düzenleyici)) |
| Tests & Steps | Test ağacı (`pytest --collect-only`), Run / Stop, testi / suite'i düzenle (`@spec`, `@precondition`, `@after_event`, `@rules`) |
| Rules | Kurallar: varsayılan (Bench), ortak (`[tool.asl] rules`, `GET /api/rules`), testlerin `@rules`'ı; son koşunun ihlalleri (`errors.log` RULE satırları). Kural kodda yazılır; "Kural kodu oluştur" yalnızca panoya kod kopyalar |
| Trace & Messages | traffic.csv satırları, tıklayınca alanlar çözülür; enjekte edilen paket `TX-FAULT` (hatanın adı görünmez, `note` sütununa bak) |
| Measurement | Seçilen alanın zaman serisi |
| Report | Koşu sonuçları, spec.csv, gereksinim matrisi, errors.log |
| Dosya | Yeni proje, Aç (Bağla), Farklı kaydet |
| Tests & Steps → Adımlar ve Kontroller | Seçili testin `results.jsonl` kaydı (`GET /api/runs/<koşu>/results`): adımlar, doğrulamalar, kural ihlalleri, log; adım dışı olanlar "Adım dışı" |
| Trace → Adımlar / Log | Aynı kayıtlar paketlerle aynı zaman çizgisinde (test bitince gelir) |
| Bench → Mesajlar | Mesaj sınıfları (alan, ofset, boy, aile) ve modüllerin kurduğu nesneler (`GET /api/messages`, `messages_probe.py`); `[tool.asl] messages`'ın ulaşmadığı modüller uyarılır, `POST /api/messages/add` ekler |
| İstasyon dosyası → Yeni adaptör | `adapters/<ad>.py` iskeleti (`adapter_new.py`, `POST /api/adapter/new`; `link` = LinkAdapter, `raw` = Adapter) + `[<ad>] class`; kendi adaptörün ayarları sınıftan (`POST /api/via/describe`; isteğe bağlı `config_keys`) |
| Ekle menüsü / Yeni Bench | Adaptör, DUT (`POST /api/dut/new`, `adapter_new.create_dut`), güç, node; adaylar `GET /api/parts`; yeni istasyon sihirbazı `BenchParts.tsx` |
| Trace → Alanlar | Alanlar listede (`decode.py`, toplu); eksik sınıf `missing_class` uyarısı; `send()` = `send_raw` (bench_worker) |
| Tests & Steps → Kurallar | Testte geçerli kurallar ve ihlaller adım adım (`TestRules.tsx`) |
| Rules → Kural ekle | `rules_edit.py`, `POST /api/rules/add` (hedef common / suite / test; fark + yedek) |
| Bench → Services | HttpCom servisi otomatik / elle (`[<via>] start`), Başlat / Durdur, durum (`uts_service.py`, `GET /api/uts`, `POST /api/uts/start|stop`) |
| Sağ tık | Test ağacı, Trace satırları, Mesajlar, istasyon satırları (`ContextMenu.tsx`) |
| Koşu → Test türü | `@spec` `type`'a göre ağacı ve "Tümünü koş"u süzer |

## Variant alanı

Üst şeritteki `variant=` listesi ve Koşu menüsü. Adlar `[tool.asl] variants` tablosundan; tablo yoksa pasif (`—`).

- Seçim istasyon dosyasının `variant` satırına yazılır (`POST /api/stations/<ad>/variant`, `station_edit.set_variant`);
  koşu ya da Bench açıkken 409. Kontrol sorun bulsa da yazar, sorunu bildirir.
- `GET /api/variants` (`asl_testing.ui.variantinfo`, ayrı süreç): variant başına kanallar ve hata. Mesajlar
  `Signals.make()` ile kurulur, Bench açılmaz (`made_signals`).
- Testte `runs_on` (`Project.variants`): `@variant`'ın uyduğu adlar; seçili variant yoksa listede, test ağaçta soluk.
- İstasyon kontrolü: variant'ın mesajları kurulabiliyor mu, kanallarının (`Signals.channels()`) `[interfaces]` satırı var mı.
- Koşunun variant'ı `RUN_BEGIN` satırındadır: `sim_b (variant B)` (`runs.split_station`); raporda görünür.
- Rules sekmesi: ortak kuralların yanında seçili variant'ın `rules=`'u (`GET /api/rules` → `variants`). Kuralın sinyali
  (`signal`) o variant'ın `absent` listesindeyse satır soluk, denetlenmez. Atlanan testlerin `@rules`'ı listelenmez.

Strict (`--asl-strict`) v2.3'te yok, canlı projede gösterilmez. Header'ın ofset ve toplam boyu dosyadaki sınıftan (`header_probe`, ctypes) okunur;
tablo değişince ya da sınıf yüklenemezse boş kalır.

Tek sahip kuralı: aynı anda tek koşu; Bench açıkken istasyon ve test dosyaları yazılamaz; ayrı pytest koşusu
sürerken Bench açılmaz. Kod arayüzde düzenlenmez (dekoratör satırları ve header dışında); dosya:satır VS Code'da açılır.

## Bench açıkken koşu

Etkileşimli Bench açıkken Run testleri o Bench'in içinde koşar (`asl_testing.ui.inbench.run`: Bench sürecinde
`pytest.main`). Bağlantı, node'lar ve arayüzden başlatılan periyodikler sürer; her test yine `bench.test()` içinde.
Test ve conftest dosyaları her koşuda yeniden okunur, `lib` modülleri okunmaz (değiştiyse Bench'i kapat-aç).

`current_bench()` → koşu arayüzün Bench'i içindeyse o Bench, değilse `None`.
`forget_test_modules(root)`, `stop()`, `run(bench, root, args, out)` → arayüzün kullandıkları.

## Kod haritası (`asl_testing/ui/`)

| Dosya | Görev |
|---|---|
| `server.py`, `__main__.py` | HTTP sunucusu, komut satırı |
| `launcher.py` | `asl-ui init` dosyaları |
| `instance.py` | Proje başına tek arayüz (not dosyası, boş port) |
| `project.py` | Kök bulma, `[tool.asl]` okuma (`Project`, `tool_settings`) |
| `collect.py` | Toplama eklentisi (`@spec`, koşul, kural, marker) |
| `runner.py`, `runs.py` | Koşu alt süreci, koşu klasörlerini okuma |
| `station_edit.py`, `validate.py` | İstasyon düzenleme ve denetim |
| `bench_worker.py`, `bench_session.py` | Etkileşimli Bench süreci |
| `inbench.py` | Açık Bench içinde koşu |
| `decode.py`, `measure.py` | Trace çözme, Measurement serileri |
| `decorators.py` | Dekoratör düzenleme (ast, fark, sha, yedek `<logs>/.source-backup/`) |
| `scaffold.py` | Proje sihirbazı; `add_messages()` (`[tool.asl] messages`'a ekler), `object_modules()` (mesaj nesnesi kuran modüller, ast) |
| `header_edit.py`, `header_probe.py` | Header düzenleyici ve etki analizi; `layout()` dosyadaki sınıfın gerçek boyu ve ofsetleri |
| `messages_probe.py` | Mesaj sınıfları ve nesneleri (Mesajlar paneli) |
| `adapter_new.py` | Yeni adaptör iskeleti, adaptör sınıfının satır / bölüm / config ayarları |
| `variant_new.py` | Yeni variant şablonu: VARIANTS satırı, `variant_<ad>/` paketi ya da `base=` (`POST /api/variants/new`) |
| `message_edit.py` | Mesaj sınıfı ekleme / düz `_fields_` düzenleme (`POST /api/messages/class`, `/api/messages/edit`) |
| `variantinfo.py` | Variant adları, kanalları, `has_signal` (`GET /api/variants`) |
| `rules_edit.py` | Kural ekleme (ifade üretme, import, ortak listeye ya da `@rules`'a yazma) |
| `uts_service.py` | HttpCom (RealUtsAdapter) servisini başlatma / durdurma / durum |
| `lib/pycode.tsx` (ui/web) | Tests & Steps kod görünümü: renklendirme, `testRange()` yalnızca seçili test |
| `ruleinfo.py` | Kuralların okunur özeti (Rules sekmesi, `GET /api/rules`, toplamadaki `rule_info`) |
| `static/` | Derlenmiş ön yüz (kaynak `ui/web`, React + Vite) |

## Açık Bench komutları (bench_worker)

`link {channel, connect}` (adaptörü kes / bağla, periyodikler durur / sürer, LinkOk ve RX timeout susar,
`ADAPTER_DOWN/UP`), `service {name, on}` (CommLogger / ErrorLog / MonitorService, `SERVICE_OFF/ON`), `power`,
`power_cycle`, `dut_request`, `node_set`, `node_close`, `node_open`. `status` artık `channels` ve `services`
döndürür. Rapor: `POST /api/runs/<koşu>/make_report`; kılavuzlar: `GET /api/docs/arayuz_kilavuzu|kod_kilavuzu`.
`rule_state {key, suspended?, allowed?}` kuralı açık Bench'te askıya alır / izin verir (`RuleEngine.disallow` izni
geri alır); `status()` → `rule_state`. Sağ paneldeki ayarlar `LiveStationFields` ile `stations/<ad>/save`'e gider
(Bench açıkken kilitli). İçe aktar: `POST /api/stations/import {name, text, force}`.
`filter {channel, op: get|set|clear, kind, groups}` kanalın adaptör filtresini açık Bench'te okur / yazar
(`bench.adapters`, test kapsamı geri alır). Şablonlar: `POST /api/node/new` (boş Node), `POST /api/dut/new` (boş Dut),
`POST /api/variants/new` (`ui/variant_new.py`: VARIANTS satırı + `variant_<ad>/` paketi ya da `base=`). Hata
enjeksiyonu arayüzde yok (kullanıcı kararı).
Mesajlar: `POST /api/messages/class` / `messages/edit` (`ui/message_edit.py`): yeni sınıf (+ isteğe bağlı nesne),
düz `_fields_` sınıflarının alanları; kendi kodu olan sınıf salt okunur. Fark + kullanım listesi + yedek + sha.
