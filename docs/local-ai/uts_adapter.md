# Gerçek UTS adaptörünü yazmak (dal `v2.3-adapter-impl`, yerel AI için)

Amaç: gerçek UTS servisiyle konuşan `RealUtsAdapter`'ı yazmak, istasyon dosyasına bağlamak ve hazır kabul
testlerini geçirmek. Ayrıntılı kurallar (cevap biçimleri, thread, filtre gövdesi, ölçümler) `real_uts/README.md`'de;
bu not o işin bu daldaki yerini ve sırasını verir. Tahmin etme: bilmediğin her şey bölüm 6'daki iş listesine girer.

## 1. Bu dalda yapı (kısaca)

| Parça | Ne | Dosya |
|---|---|---|
| Kanal | Yalnızca ad: `Channel("rs422.p0")`. Neyin taşıdığını bilmez | `asl_testing/channel/channel.py` |
| Satır (`lines`) | Adaptör kanal başına bir satırla kurulur: `{kanal: {ayarlar}}` | `asl_testing/adapter/base.py` |
| `Adapter` tabanı | Okuma thread'i (`Read-<kanal>`), `manual`, `poll_interval`, `flush`, `connect`/`disconnect`, `host_clock` | `asl_testing/adapter/base.py` |
| `UtsAdapter` | UTS'ye özgü: protokol tanımları, `send`/`receive`, config, filtre. Soyut: `post`, `get` | `asl_testing/adapter/uts/adapter.py` |
| `FakeUtsAdapter` | Aynı sözleşmenin bellekteki örneği (cevap biçimleri için bak) | `asl_testing/adapter/uts/fake.py` |
| `AdapterSet` | Birden fazla adaptör, Comm'a tek adaptör gibi | `asl_testing/adapter/set.py` |
| `Station`, `Bench` | `stations/<ad>.toml` → adaptörler → Comm | `asl_testing/bench/station.py`, `asl_testing/bench/bench.py` |

UTS satırı: `protocol` (`"rs422"`, `"ethernet"`, `"mil1553"`), `interface` (UTS interface numarası), isteğe bağlı
`config` (adaptör açılırken `set_config` ile yazılır). Başka anahtar `ValueError` verir.

## 2. Doldurulacak: `asl_testing/adapter/uts/real.py` (iskelet hazır)

UTS'ye özgü her şey bu adaptörde: wrapper'ı kendisi kurar, UTS cevap vermiyorsa exe'yi başlatır, INI'yi satırlardan
yazar, config'leri uygular. Wrapper dışarıdan verilmez. Sıra, karşılaştırma, loglar ve hatalar hazır ve sahte bir
istemciyle test ediliyor (`tests/test_real_uts_adapter.py`). Senin işin `TODO` işaretli metotlar:

| Metot | Ne yapar |
|---|---|
| `make_wrapper()` | ApiWrapper'ı (script object) `asl_testing/adapter/uts/service/` içinden import edip kurar; `self.client` = istasyondaki `[httpcom.client]` |
| `is_ready()` | UTS cevap veriyor mu (ucuz bir istek); bağlantı hatasında `False` |
| `ini_text(current)` | `self.lines`'tan UTS'nin istediği INI metni (mevcut metinde satırların ayarlamadığı yerler korunur). Yazılana kadar INI adımı atlanır |
| `post`, `get` | `self.wrapper` ile istek; `return self.answer(status, answer)`; zaman aşımı / bağlantı hatası → `AdapterError(...) from error` |
| `read_config`, `write_config` | Interface config'i oku / yaz (açılışta yalnızca farklı anahtarlar yazılır) |
| `read_filter`, `write_filter` | Filtre (kind, groups) |

**Dosyalar:** `asl_testing/adapter/uts/service/` klasörüne UTS exe'si, INI'si ve script object konur (package data,
`pip install` getirir). Gerçek dosya adlarını `service/__init__.py` içindeki `EXE_NAME` ve `INI_NAME`'e yaz.

**Yazma, override etme:** `connect` / `disconnect` (sıra hazır), `send`, `receive`, `open`, `close`, `flush`,
okuma thread'leri, `get_config` / `set_config` / `*_filter`.

Açılış sırası (`bench.open()`): wrapper → UTS cevap vermiyorsa exe başlat (`start_timeout`) → INI farklıysa yaz ve
UTS'yi yeniden başlat (UTS dışarıdan başlatılmışsa yazmaz, hata verir) → config'te farklı anahtarları yaz (kanal
başına log satırı) → flush → okuma.

## 3. İstasyona bağlama

`httpcom` hazır via: doğrudan `RealUtsAdapter`. `[httpcom]` yalnızca ayar tutar, `class` satırı yok.

```toml
[interfaces]
"rs422.p0"    = { via = "httpcom", protocol = "rs422", interface = 0 }
"ethernet.p1" = { via = "httpcom", protocol = "ethernet", interface = 1, config = { bufferSize = 2000 } }

[httpcom]
poll_interval = 0.005
# exe = "D:/UTS/HttpCom.exe"     # yalnızca paketteki yerine başkası gerekirse; göreli yol istasyon klasörüne göre
# ini = "D:/UTS/HttpCom.ini"
# start = false                  # UTS'yi başlatma, cevap vermiyorsa hata
# stop_at_close = true           # adaptörün başlattığı UTS bench kapanınca dursun
# [httpcom.client]               # make_wrapper()'ın okuyacağı serbest ayarlar (adres ...)
```

## 4. Kabul testleri

1. `real_uts/settings.py`'yi doldur: `LINES` (her kanalın `protocol` / `interface`'i), `LOOPBACKS`, `CONFIG`,
   `UNREACHABLE_CLIENT` (cevap vermeyen adres için `client` ayarları; `None` ise test atlanır), yük limitleri.
   Testleri (`test_real_uts.py`, `conftest.py`) değiştirme.
2. `python -m pytest -q -s real_uts`: hepsi geçmeli. Geçmeyeni sebebiyle incele, yalnızca onu yeniden koş (`-k`).
3. `python -m pytest -q`: mevcut testler de geçmeli.
4. İstasyonla bir kez dene: `stations/lab1.toml` ile `Bench` aç (UTS kapalıyken: adaptör başlatmalı), bir mesaj
   gönder, bir mesaj al.

## 5. Teslim

- `asl_testing/adapter/uts/real.py`, `service/` dosyaları (senin yerel reponda), doldurulmuş `real_uts/settings.py`,
  güncel `stations/lab1.toml`.
- Son `real_uts` çıktısı ve kısa rapor: wrapper metotları → adaptör metotları tablosu, biçim farkları ve nerede
  çevrildikleri, thread-safety notu, ölçümler (`real_uts/README.md` bölüm 7).

## 6. Kullanıcı bilgisi gereken işler (önce bunları çöz)

| İş | Neden gerekli | Nereye yazılır |
|---|---|---|
| `ApiWrapper` modülünün yeri ve public metotları | `post` / `get` / config / filtre buna bağlanır | `real.py`, rapor |
| UTS adresinin nereden okunacağı | Adres koda yazılmaz | `make_wrapper()`, `[httpcom.client]` |
| UTS exe / INI dosya adları, INI biçimi, INI değişince yeniden başlatma gerekiyor mu | Açılışta INI ve servis | `service/__init__.py`, `ini_text` |
| Yerel UTS'deki interface numaraları ve türleri (INI) | Satırlardaki `interface` | `LINES`, `stations/lab1.toml` |
| Hangi interface'ler arasında loopback var | Loopback testleri | `LOOPBACKS` |
| Config anahtar adları ve güvenle yazılabilecek bir ayar | `config = {...}` ve config testi | `CONFIG`, istasyon |
| Filtre gövdesinin gerçek biçimi | `read_filter` / `write_filter` dönüşümü | `real.py` |
| Zaman birimi (mikrosaniye mi) | `time_unit` | gerekirse `[httpcom] time_unit = ...` |
| Wrapper thread-safe mi | Okuma thread'leri aynı anda `get` çağırır | `real.py`, rapor |
| Python sürümü (3.10 ise `pip install tomli`) | İstasyon dosyası okuma | kurulum notu |

Cevabı bulamadığın bir iş varsa işi durdurma: raporda "kullanıcıya soruldu" diye işaretle, geri kalanla devam et.

## 7. Altyapının geri kalanı ve projeye bağlama

Adaptör bittikten sonra projede yapılacaklar. Kullanımın kendisi burada tekrarlanmaz; konu dosyası yanında yazar.

| Konu | Kullanım | Local AI'ın işi |
|---|---|---|
| Fixture'lar, `BenchTestCase` | [04](kullanim/04_pytest_unittest.md) | `bench` fixture'ı istasyonu `ASL_STATION`'dan okusun, önce `current_bench()`'e baksın |
| Kapsamlar, ne geri alınır | [03](kullanim/03_bench_kapsamlar.md) | Yok. Mesaj geçmişi test başında silinmez: `rx_history.since(bench.test_mark)` |
| Kurallar | [06](kullanim/06_kurallar.md) | Gerçek adaptörde bağlantı hatası `LinkError` olmalı (`LinkOk` onu ERROR yapar). İçerik kuralları (sayaç alanı, aralıklar) ICD'den, projenin `rules.py`'sine |
| Node, DUT | [08](kullanim/08_node_dut.md) | Gerçek DUT sınıfı: heartbeat, durum değerleri, `go_<DURUM>` komutları, gerekiyorsa `restart()` ve `transitions`. Gerçek masanın istasyonunda cihaz node'u yazılmaz |
| Ön koşul, olay | [07](kullanim/07_onkosul_olay.md) | Projenin ön koşulları ve olayları (powerup, ibit ...): tetik ve `until` ICD'den, `conditions.py`'ye |
| Elle güç penceresi | [09](kullanim/09_guc.md) | Şirketin penceresini `manual.use(...)` ile bağlamak (soru metni alır, True / False döner) |
| Variant | [15](kullanim/15_variant.md) | Cihazın variant'ları varsa `variants.py` tablosu ve `lib/icd/variant_*` |
| Koşu dosyaları, rapor, DOORS | [03](kullanim/03_bench_kapsamlar.md#koşu-dosyaları), [16](kullanim/16_rapor_doors.md) | `log_dir` verildiğini kontrol et |
| Hata enjeksiyonu | [01](kullanim/01_mesajlar.md#hata-enjeksiyonu-msginject) | Bozuk paketin hatta olduğu gibi gittiğini doğrula (eksikler L10) |

## 7c. Doğrulama ve log: mevcut assertion yapısına bağlama

Altyapıda `asl_testing/testing/verify.py` (verify_* / soft_verify_*) ve `asl_testing/testing/log.py` (sink'ler) var; kullanıcının
`assert_expansion` modülünü ve conftest'ini altyapı tanımaz. Bağlama projenin conftest'inde yapılır, sırayla dene:

1. Hiçbir şey bağlamadan koş (`pytest --report-html --keep-json`). `verify_*` satırları (`CHECK ... -> PASSED`)
   raporda step'lerin altında görünüyorsa iş bitti.
2. Görünüyor ama biçim farklıysa conftest'e: `log.use(ExpansionSink(logger))` (`logger` = conftest'in logger'ı).
3. Hâlâ biçim tutmuyorsa: `assert_expansion.py` ve conftest'i oku; EXPECTED / ACTUAL / RESULT satırlarının tam
   metnini, logger adını ve seviyesini bul. Projede (`asl_testing` içinde DEĞİL) bir `Sink` alt sınıfı yaz:
   `write_check(check)` (check.name, op, expected, actual, passed, result) bu satırları birebir aynı yazsın,
   `write_note(level, text)` düz satır. conftest'te `log.use(BizimSink(logger))`. Modülün kendisine dokunma,
   repoya kopyalama.
4. Kontrol: bir testte `verify_equal(1, 2, "deneme")` ve `assert actual(1) == 2, "deneme"` yan yana; raporda iki
   kayıt aynı görünmeli. Soft hata (`soft_verify_equal`) test sonunda FAILED olmalı (pytest.ini'de
   `-p asl_testing.testing.pytest_plugin` var mı bak).

Rapor: şirketin `step` / `soft_step`'i ve pytest-reporter-html aynen kalır; `verify` kayıtları açık adımın altına
düşer. Adım kutusu yalnızca içinden istisna çıkınca FAILED olur (soft hata kırmızı satır, test FAILED).

## 7h. Test kimliği (`@spec`)

- `@spec(id=..., requirements=[...], description=..., type=..., priority=...)` test başında log'a satır yazar
  (varsayılan `SPEC id: ...`), koşu klasörüne `spec.csv`. Kullanım: [10](kullanim/10_spec.md).
- Local AI için iş: projedeki conftest'in `@pytest.mark.requirement` / `description` marker'larını log'a yazdığı
  satır biçimini bul; `@spec` satırlarını aynı biçimde yazdırmak için conftest'te
  `from asl_testing.testing import spec as spec_mod; spec_mod.use_format(lambda s: [...])` yaz (Spec alanları:
  id, requirements (tuple), description, type, priority, extra). `asl_testing` içinde değişiklik gerekmez.

## 8. Güç kaynağı: gerçek cihazda ilk deneme

Kullanım ve `[power]` ayarları [09_guc.md](kullanim/09_guc.md)'de. Modeller `asl_testing/psu/`: `cpx400dp`, `genesys`,
`n5700`, `scpi`, `sim`; bağlantı `tcp` (varsayılan), `serial`, `visa`. Hepsi yalnızca emülatörle test edildi.

- İlk iş: `bench.power.psu.identify()`, bir çıkışa düşük gerilim yazıp `settings()` ile geri okumak, `on` / `off`,
  `measure()`. Farkları (komut, cevap biçimi, satır sonu) rapora yaz; sürücüyü düzelt, `tests/test_psu*.py` geçmeye
  devam etsin.
- Kullanıcıdan gereken: cihaz modeli, IP ya da COM portu, hangi çıkışın DUT'a bağlı olduğu, güvenli gerilim / akım.
