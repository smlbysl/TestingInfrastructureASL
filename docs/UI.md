# asl-ui: yapılandırma ve izleme arayüzü

`asl-ui`, bir asl_testing projesini tarayıcıdan izlemek ve koşturmak için küçük bir sunucudur. İlk sürümün
kapsamı **yapılandırma + izleme**: istasyonları görmek ve kontrol etmek, testleri listelemek, koşu başlatıp
durdurmak, adımları, doğrulamaları, kuralları ve trafiği canlı izlemek, geçmiş raporları açmak.
Arayüz Türkçe ve İngilizce (menü çubuğunun sağındaki TR | EN). Bu sürüm v2.3 altyapısına göredir.

## Çalıştırma

Önce projenin sanal ortamına (venv) altyapıyı kur: `pip install -e <asl_testing reposu>`.
Sonra proje kökünde bir kez:

```bash
asl-ui init        # ya da: python -m asl_testing.ui init
```

Bu üç dosya yazar (var olan dosyanın üstüne yazmaz):

| Dosya | Ne işe yarar |
|---|---|
| `asl-ui.bat` | Windows'ta **çift tıkla**. Projedeki `.venv` / `venv` / `env` (ya da bir üst klasördekini) bulur, arayüzü başlatır, tarayıcıyı açar. Pencereyi kapatınca arayüz durur. |
| `asl-ui.sh` | Linux / macOS / sunucu için aynısı. |
| `.vscode/tasks.json` | VS Code görevi **"ASL: Arayüzü aç / Open interface"**. VS Code'da seçili Python yorumlayıcısını (venv) kullanır. |

**VS Code'da:** `Ctrl+Shift+P` → *Tasks: Run Task* → *ASL: Arayüzü aç*. Sayfa tarayıcıda açılır. VS Code
içinde görmek istersen `Ctrl+Shift+P` → *Simple Browser: Show* → terminalde yazan adres
(`http://127.0.0.1:8765/`). Testleri yine VS Code'un Test panelinden koşabilirsin; arayüz o koşuyu da canlı
gösterir. `tasks.json` yorum satırı içeriyorsa dokunulmaz, görev metni ekrana yazılır, elle eklersin.

**Proje başına tek arayüz:** Arayüz zaten açıksa ikinci başlatma yeni sunucu açmaz, var olan sayfayı açar
(`--new` ile yine de yenisi açılır). 8765 doluysa sıradaki boş port seçilir.

Elle başlatmak için:

```bash
asl-ui --root yol/proje --open
python -m asl_testing.ui --root yol/proje   # aynısı
```

| Seçenek | Anlamı |
|---|---|
| `--root` | Proje kökü. Verilmezse bulunduğun klasörden yukarı doğru `pyproject.toml` / `pytest.ini` aranır. |
| `--results` | Koşu klasörlerinin yeri. Verilmezse `[tool.asl] logs`, o da yoksa `logs/runs`. |
| `--host`, `--port` | Dinlenecek adres. Varsayılan yalnızca bu bilgisayar (127.0.0.1), port 8765'ten itibaren ilk boş port. |
| `--token` | Erişim anahtarı. Sayfa `http://adres:port/?token=...` ile açılır. |
| `--open` | Tarayıcıyı açar. |
| `--new` | Bu projenin arayüzü açık olsa da yenisini başlatır. |

Arayüzsüz kullanım değişmez: `pytest` ve VS Code Test paneli eskisi gibi çalışır, arayüz açık olmak zorunda değil.

## Arayüz projeyi nasıl bulur

Sabit klasör yapısı yok. `pyproject.toml` içinde yalnızca arayüzün okuduğu bir `[tool.asl]` bölümü yeter
(testler bu bölüm olmadan da koşar):

```toml
[tool.asl]
channels = "projects.example_project.channels:MyChannels"      # kanal sınıfı (istasyon kontrolü için)
projects = ["projects.example_project.header:ProjectBase"]     # mesaj sınıfları tabanı
rules = "projects.example_project.rules:project_rules"         # her testin ortak kuralları (isteğe bağlı)
stations = "stations"                                          # istasyon dosyaları klasörü
logs = "logs/runs"                                             # koşu klasörleri
station = "sim"                                                # varsayılan istasyon
# messages = ["lib.icd.messages", "lib.icd.instances"]        # mesaj modülleri (yeni projede yazılır)
# variants = "lib.project.variants:VARIANTS"                  # cihazın variant'ları varsa
```

`report = true` ve `[tool.asl.doors]` arayüzün değil raporun ayarıdır (`docs/local-ai/kullanim/16_rapor_doors.md`).

Arayüzden başlatılan koşu, istasyonu ve log klasörünü ortam değişkeniyle verir. Projenin `conftest.py`'si
bunları okumalı (yoksa kendi varsayılanını kullanır):

```python
STATION = Path(os.environ.get("ASL_STATION") or ROOT / "stations" / "sim.toml")
LOG_DIR = Path(os.environ.get("ASL_LOG_DIR") or ROOT / "logs" / "runs")
bench = Bench(STATION, MyChannels, PROJECTS, rules=project_rules(), log_dir=LOG_DIR)
```

**Ortak kurallar tek listede.** Her testte geçerli kuralları bir fonksiyonda toplayın (örnek:
`projects/example_project/rules.py`, yeni projede `lib/project/rules.py`) ve üç yer de aynı fonksiyonu kullansın:
conftest `Bench(rules=project_rules())`, `BenchTestCase` sınıfında `rules = project_rules`, arayüz `[tool.asl] rules`.
Fonksiyon her Bench için yeni kural nesneleri döndürür. Arayüz Bench'i kendisi açtığında listeyi buradan alır;
`[tool.asl] rules` yoksa conftest'in kuralları arayüzün Bench'inde denetlenmez. Tek teste / sınıfa özel kurallar
yine `@rules(...)` ile.

## Koşu ve izleme

- Testler `pytest --collect-only` ile ayrı süreçte toplanır. Her testin `@spec` alanları (sınıftan gelen ve
  kendi yazdığı ayrı), `@precondition`, `@after_event`, `@rules` ve marker'ları da toplanır.
- Koşu `python -m pytest ...` alt sürecidir. Aynı anda tek koşu olur.
- İzleme koşu klasöründeki dosyalardan yapılır: `traffic.csv` (RX/TX satırları ve RUN/SUITE/TEST_BEGIN,
  TEST_END, EVENT sınır satırları), `errors.log`, `spec.csv`, `results.jsonl` (adımlar ve doğrulamalar). VS Code'dan ya da komut satırından başlatılan
  koşu da aynı dosyalardan canlı görünür; o sürerken arayüz yalnızca izler.
- Arayüzde kod düzenlenmez; kaynak salt okunur gösterilir, dosya:satır VS Code'da açılır.

## İstasyon dosyasını arayüzden düzenleme

Bench sekmesi → **İstasyon dosyası**. `stations/<ad>.toml` v2.3 biçiminde düzenlenir:

- **Arayüzler (`[interfaces]`):** projenin her kanalı bir satır: `via`, `protocol`, via'nın satır ayarları
  (örneğin `interface`, `ip`, `port`) ve `config`. Satırı olmayan kanal ve kanalı olmayan satır işaretlenir.
- **Adaptörler (via bölümleri):** her via için `class = "modül:Sınıf"` ve adaptör ayarları (örneğin httpcom
  için exe, ini). Boş alan adaptörün varsayılanını kullanır.
- **Güç kaynağı (`[power]`):** tip (cpx400dp, genesys, n5700, scpi, sim ya da "modül:Sınıf"), bağlantı ve
  `[power.output.N]` çıkış değerleri.
- **Node'lar (`[nodes]`)** ve **DUT (`[dut] class`)**.
- **Yeni / Kopyala** yeni istasyon açar, **Varsayılan yap** `[tool.asl] station`'ı yazar.
- **Yeni adaptör** (Adaptörler kartı): header modülünün yanına `adapters/<ad>.py` iskeleti yazar
  (`asl_testing/ui/adapter_new.py`; "Kanal başına port" = `LinkAdapter`: `open_port` / `read_port` / `write_port`,
  "Serbest" = `Adapter`: `send` / `receive`), istasyona `[<ad>] class = "modül:Sınıf"` koyar ve seçilen kanalların
  via'sını `<ad>` yapar. Kod dosyada doldurulur, istasyon her zamanki kontrolle kaydedilir.
- `[<via>] class` verilmiş bir adaptörün satır ayarları (`line_keys`, `required`), bölüm ayarları (`__init__`'in
  anahtar kelimeleri) ve isteğe bağlı `config_keys` (`{protocol ya da "*": [anahtarlar]}`) sınıftan okunur
  (`POST /api/via/describe`, ayrı süreç); `config_keys` satırın `config = {...}` alanlarını önerir.
- Satırlarda sağ tık: via değiştir, ayarları satırı olmayan kanala kopyala, TOML satırını kopyala, sil.

## Mesajlar

Bench sekmesi → **Mesajlar** (Bench kapalıyken de): projenin mesaj sınıfları (modül, aile, boy, alanlar ve
ofsetleri; header'dan gelenler soluk) ve modüllerin üst seviyesinde kurulan mesaj nesneleri (kanal, yön,
signature). Kaynak `asl_testing/ui/messages_probe.py` (ayrı süreç, `GET /api/messages`): header modülünün
paketi ve `[tool.asl] messages` modülleri import edilir.

Mesaj sınıfı ya da nesnesi olan ama bu ayarların ulaşmadığı modüller (ör. `lib/icd/` header `lib/project/`
içindeyken) `missing` olarak döner (ast ile bulunur; header modülünü ya da bulunan mesaj modüllerini import
edenler). Panel uyarır, **pyproject.toml'a ekle** `[tool.asl] messages` satırını yazar (`POST /api/messages/add`,
eski dosya `pyproject.toml.bak`). Proje açılınca da bir kez bildirilir.

## Sağ tık menüleri

| Yer | Menü |
|---|---|
| Test ağacı, test | Bu testi koş, Dosyayı koş, Testi / Suite'i düzenle, Kodu göster, VS Code'da aç, ad / pytest kimliği / gereksinim kopyala |
| Test ağacı, dosya | Dosyayı koş, VS Code'da aç, yolu kopyala, hepsini kapat |
| Trace, paket | Çöz, bu mesajı / kanalı / yönü süz, süzgeçleri temizle, Mesajlar panelinde göster, Etkileşimli Bench'te gönderim satırı ekle, baytları / satırı kopyala |
| Trace, adım / doğrulama | Metni kopyala, bu testin satırlarını süz, adımları / logları gizle |
| Mesajlar, sınıf / nesne / alan | Ayrıntı, VS Code'da aç, Trace'te süz, Bench'te gönderim satırı, ad / import satırı kopyala |
| İstasyon dosyası, satır | via değiştir, ayarları kopyala, TOML satırı, sil |

Menü klavyeyle de kullanılır (↑ ↓ Enter, Esc).

Kaydetmeden önce koşunun yaptığı kontrolün aynısı ayrı süreçte çalışır: istasyon yüklenir, adaptörler,
güç, node ve DUT sınıfları kurulur. Sorun varsa dosya yazılmaz ("Yine de kaydet" ile yazılabilir). Yazma
`tomlkit` ile olur, yorumlar ve sıra korunur (`pip install tomlkit` ya da `asl-testing[ui]`). Eski hali
`stations/.backup/` içine kopyalanır. Koşu sürerken kaydetme kilitlidir. `apply` yoktur: adaptörler istasyonu
bench açılırken kurar.

## Sunucuda kullanım

Varsayılan yalnızca yerel dinler. Başka makineden erişim için `--host 0.0.0.0 --token <gizli>` kullan.
POST istekleri `X-ASL: 1` başlığı ister. `vscode://` bağlantıları yalnızca arayüz ile proje aynı
bilgisayardaysa çalışır.

## Geliştirme

Ön yüz `ui/web` (React + Vite + Tailwind). Derlenmiş hali `asl_testing/ui/static` içinde pakete girer.

```bash
cd ui/web
npm install
npm run dev     # 5173, /api isteklerini 127.0.0.1:8765'e yönlendirir (asl-ui ayrıca açık olmalı)
npm run build   # asl_testing/ui/static'e yazar
```

Yeni metin eklerken Türkçe metni `t("...")` içine yaz, İngilizcesini `src/i18n_en.ts`'e ekle.

## Trace, Measurement ve Rapor

- **Trace & Messages:** koşunun RX/TX satırları (`msg.inject` ile bozulan paket `TX-FAULT`; hatanın adı yalnızca
  `traffic.csv`'nin `note` sütununda); her satır düştüğü testi taşır. Satıra tıklayınca alanları
  projenin mesaj sınıflarıyla ayrı süreçte çözülür (`asl_testing/ui/decode.py`). Sağ panel trafikten mesaj
  listesi (ad · kanal · yön, sayaç, son değer).
- **Measurement:** "Sinyal ekle" ile koşunun traffic.csv'sindeki bir mesaj akışı ve alanı seçilir; seriler
  `services/monitor` Recorder ile çözülür (`asl_testing/ui/measure.py`), koşu sürerken 2 s'de bir yenilenir.
- **Rapor:** koşu seçilir; test başına sonuç, süre, RX/TX sayısı, spec.csv alanları, gereksinim izlenebilirlik
  matrisi (CSV'ye aktarılır), errors.log ve dosya bağlantıları.
- **Adımlar ve doğrulamalar:** koşunun `results.jsonl` dosyası (`asl_testing/report/record.py`, test bitince bir
  satır; `GET /api/runs/<run>/results`). Tests & Steps'te seçili testin adımları (`step` / `soft_step`, numara,
  süre, hata), adım başına doğrulamalar, kural ihlalleri ve log satırları; adıma girmeyenler "Adım dışı".
  Trace'te aynı kayıtlar paketlerle aynı zaman çizgisinde (Adımlar / Log düğmeleri). Test sürerken değil, test
  bitince görünür.
- **Rules:** kurallar koddan okunur, arayüzde yazılmaz. Tablo: varsayılan kurallar (her Bench), ortak kurallar
  (`[tool.asl] rules`, ayrı süreçte `asl_testing/ui/ruleinfo.py`, `GET /api/rules`) ve testlerin `@rules`'ı
  (toplamadaki `rule_info`). İhlaller paneli son koşunun `errors.log` dosyasındaki `RULE` satırlarıdır (kural,
  neden, seviye, zaman, o an koşan test). "Kural kodu oluştur" yalnızca yapıştırılacak kodu panoya kopyalar.
- **Koşu → Test türü:** `@spec` `type`'a göre test ağacını ve "Tümünü koş"u süzer.
- **Variant:** aşağıdaki bölüm. Strict (`--asl-strict`) v2.3'te yok, canlı projede gösterilmez.

## Variant seçimi

Üst şeritteki `variant=` listesi ve Koşu menüsü. Adlar `[tool.asl] variants` tablosundan gelir; tablo yoksa pasiftir
(`variant=—`). Seçim istasyon dosyasının `variant` satırına yazılır, VS Code'dan koşu da onu kullanır; koşu ya da Bench
açıkken değiştirilemez.

- O variant'ta atlanacak testler ağaçta soluktur; Rules sekmesi variant'ın kendi kurallarını da gösterir, o variant'ta
  denetlenmeyen kural soluktur.
- İstasyon kontrolü variant'ın mesajlarını kurar ve eksik `[interfaces]` satırını bildirir (seçim yine yazılır).
- Raporda koşunun variant'ı istasyonun yanında yazar (`RUN_BEGIN` satırından).

Yapısı ve kodda kullanımı: `docs/local-ai/kullanim/15_variant.md`.

## Etkileşimli Bench

Bench sekmesi → **Etkileşimli** (ya da sağ üstteki Open Bench). Seçili istasyonla bir Bench ayrı süreçte açılır
(`asl_testing/ui/bench_worker.py`), koşu gibi kendi klasörüne yazar; Trace ve Measurement onu canlı gösterir.

- Güç: ON / OFF / cycle (DUT varsa `dut.restart()`). İstasyonda `[power]` yoksa elle adım sorusu sayfada
  Evet / Hayır olarak çıkar.
- DUT: durum ve `go_<DURUM>` yazılmış her istek için `dut.request(...)`.
- Node'lar: özellikleri (ör. `scenario`) değiştirme, node'u durdurma / başlatma.
- Mesaj gönderme: kayıtlı TX mesajları ve "Yeni gönderim satırı" (mesaj sınıfı + kurucu değerleri + periyot).
  Alan değerleri yazılır, tek gönderim ya da periyodik başlat / durdur. Aynı liste Trace'in sağ panelinde de var.

Tek sahip kuralı: Bench açıkken istasyon ve test dosyaları yazılamaz; ayrı bir pytest koşusu sürerken Bench
açılamaz.

### Bench açıkken test koşusu

Bench açıkken Run, testleri yeni bir Bench açmadan **açık Bench'in içinde** koşar
(`asl_testing/ui/inbench.py`: Bench sürecinde `pytest.main`). Bağlantı kopmaz, node'lar ve periyodikler çalışmaya
devam eder; trafik Bench'in koşu klasörüne yazılır, sayfa ilerlemeyi aynı Trace'te gösterir.

- Her test yine `bench.test()` içinde koşar: testin başlattıkları sonunda geri alınır, sizin arayüzden
  başlattıklarınız kalır (bir test sizin periyodiğinizi durdurursa durmuş kalır).
- Test ve conftest dosyaları her koşuda yeniden okunur; mesaj, kanal, node gibi proje modülleri okunmaz: onları
  değiştirdiyseniz Bench'i kapatıp açın.
- Koşu sürerken Bench'i değiştiren komutlar (gönder, başlat, güç ...) reddedilir; Stop çalışan test bitince
  durdurur, Bench açık kalır. Bench kapatılırsa önce koşu durur.
- Ortak kurallar `[tool.asl] rules`'tan gelir (conftest'in `Bench(rules=...)` listesiyle aynı fonksiyon, yukarıya
  bakın); `@rules(...)`, DUT ve varsayılan kurallar her zamanki gibi.

Projenin `bench` fixture'ı açık Bench'i almalı (örnek proje ve yeni proje şablonu bunu yapar; VS Code'dan koşu
değişmez, `current_bench()` orada `None`):

```python
from asl_testing.ui.inbench import current_bench

@pytest.fixture(scope="session")
def bench():
    shared = current_bench()            # asl-ui: koşu arayüzde açık Bench'in içinde
    if shared is not None:
        yield shared                    # arayüzün: burada kapatılmaz
        return
    with Bench(STATION, Channels, PROJECTS, log_dir=LOG_DIR) as b:
        yield b
```

`BenchTestCase` (unittest) bunu kendisi yapar; aynı Bench'te pytest fixture'ları suite / testi başlatmışsa
`BenchTestCase` ikinci kez başlatmaz.

## Test ve suite özelliklerini düzenleme

Tests & Steps → sağ panel → **Testi düzenle** / **Suite'i düzenle**. `@spec` alanları (yeni alan da eklenir),
`@precondition` ve (suite için) `@after_event` projede tanımlı olanlardan seçilir, `@rules` ifadeleri eklenir /
çıkarılır. Yalnızca bu dekoratör satırları değişir (`asl_testing/ui/decorators.py`, ast ile; kod çalıştırılmaz),
eksik import (`from asl_testing import ...`) eklenir. Önce fark gösterilir; "Dosyaya yaz" dosya okunduğundan beri
değişmediyse yazar, eski dosya `<logs>/.source-backup/` içine kopyalanır. Kodla yazılmış (sabit olmayan) değerler
düzenlenmez; precondition / event / kural tanımları ve test gövdesi kodda kalır.

## Proje sihirbazı: Yeni proje, Aç, Farklı kaydet

Dosya menüsü (yalnızca sunucu varken):

- **Yeni proje…**: boş ya da olmayan bir klasör, ad, kanallar (ad, koddaki adı, sim için protokol ve arayüz no),
  header (hazır şablon değiştirilebilir ya da sıfırdan), örnek mesaj ve test (varsayılan açık), isteğe bağlı
  `git init`. Dosyalar yazılır, testler toplanır, arayüz yeni projeye geçer. `.venv` kurulmaz. Arayüzsüz yol:
  `asl-ui new <klasör> [--name AD] [--channel CTRL=rs422.p0:rs422:0 ...] [--variant A --variant B] [--no-example] [--git]`.
  Variant verilirse `lib/project/variants.py`, `lib/icd/signals.py`, `lib/icd/variant_<ad>/` ve variant başına bir istasyon yazılır.
- **Aç…**: son projeler (`~/.asl-ui/recent.json`) ya da klasör gezgini. `[tool.asl]` varsa proje doğrudan açılır.
  Yoksa **Bağla**: kanal sınıfı, header sınıfı, mesaj modülleri, istasyon ve koşu klasörü (ast ile bulunan adaylar
  önerilir) seçilir; yalnızca `[tool.asl]` bölümü yazılır (pyproject yoksa oluşturulur), klasör yapısı değişmez.
- **Farklı kaydet…**: projenin kopyası boş bir klasöre; `logs/`, `stations/local.toml`, `.venv`, önbellekler,
  yedekler ve `.git` kopyalanmaz. "Yalnızca iskelet" testleri almaz, `test_cases/conftest.py` kalır.

Koşu ya da Bench sürerken başka projeye geçilmez. Yeni projenin yapısı:

```
<component>/
  pyproject.toml          [tool.asl] + [tool.pytest.ini_options] (pythonpath = ["."]: lib pip ile kurulmaz)
  asl-ui.bat, asl-ui.sh, .vscode/tasks.json
  lib/project/            settings.py, types.py, channels.py, header.py, conditions.py, rules.py, fixtures.py
  lib/icd/                messages.py (sınıflar), instances.py (nesneler)
  lib/helpers/
  stations/sim.toml
  test_cases/             conftest.py (yalnızca pytest_plugins = ["lib.project.fixtures"]), test_*.py
  logs/
```

`pytest_plugins` yalnızca `test_cases/conftest.py`'de çalışır; daha alt bir klasörün conftest'inde pytest reddeder
(orada `from lib.project.fixtures import *`).

## Header düzenleyici

Bench → **Header**. Tek kaynak `[tool.asl] projects`'in ilk sınıfının dosyası (yeni projede
`lib/project/header.py`). Düzenlenenler: alanlar (ad, tip, dizi boyu, kurucuda mı, sıra), `endian=`, varsayılan
kanal / yön / zamanlama, aileler (signature alanları ya da "signature yok", kendi kanalı; yeni aile, silme).
Arayüzün yazdığı biçimdeki `__init__` alan listesine göre yeniden yazılır; elle yazılmış kurucuya dokunulmaz.
Dosyanın geri kalanı ve yorumlar kalır (`asl_testing/ui/header_edit.py`, ast ile).
Ofset sütunu ve toplam boy dosyadaki sınıftan okunur (ctypes, `header_probe`); tablo değişince ya da sınıf
yüklenemezse boş kalır, yeni boyu etki listesi verir.

"Farkı ve etkiyi göster" kaydetmeden önce şunları listeler (boylar ayrı süreçte, eski ve yeni header ile
hesaplanır: `asl_testing/ui/header_probe.py`):

- mesaj başına eski → yeni boy, header boyu değişince eski koşuların yanlış çözüleceği uyarısı;
- kurucu değişince değerleri sırayla veren çağrılar (`comut(SRC, DEST, 0x51)`), dosya:satır; arayüz düzeltmez;
- silinen ya da adı değişen alanın adla kullanıldığı yerler;
- yeni header ile yüklenemeyen mesaj modülleri;
- aynı kanalda aynı signature'lı aileler.

Kaydı engelleyenler: yeni header'ın yüklenmemesi, mesajları olan bir ailenin silinmesi. Kaydetme sha ile yapılır,
eski dosya `<logs>/.source-backup/` içine kopyalanır; koşu ya da Bench sürerken kilitli.

## Ekleme, kurallar ve servis (23 Aralık)

- **Ekle menüsü** (Bench araç çubuğu ve İstasyon dosyası → Ekle ▾): Adaptör, DUT, Güç kaynağı, Node. DUT için
  projedeki `Dut` alt sınıfı seçilir ya da `POST /api/dut/new` yeni iskelet yazar (`adapter_new.create_dut`).
  Adaylar `GET /api/parts` (`scaffold.candidates`: duts, nodes). İstasyonda DUT ya da `[power]` yoksa Bench
  görünümünde kesik çizgili "+ ekle" kartı çıkar, başlıktaki DEV alanı gizlenir.
- **Yeni Bench sihirbazı** (İstasyon dosyası → Yeni): kanallar ve via, adaptör, güç, DUT, node seçilir; yeni
  `stations/<ad>.toml` yazılır (`BenchParts.tsx`).
- **Trace alanları:** "Alanlar" düğmesi açıkken her paketin alanları listede yazar (sınıfın kendi alanları önce,
  header alanları soluk). Sınıf bulunamazsa sarı uyarı hangi sınıfların eksik olduğunu söyler ve Bench →
  Mesajlar'a götürür (`decode.py` `missing_class`).
- **Send:** Trace'teki `send()` açık Bench'ten o mesajın son paketini gönderir (`send_raw`). Adaptör gönderimi
  reddederse hata nedeni görünür.
- **Testin kuralları** (Tests & Steps, `TestRules.tsx`): testte geçerli kurallar (varsayılan, ortak, variant,
  `@rules`) ve son koşudaki ihlalleri, hangi adımda olduğuyla.
- **Kural ekle** (Rules → Kural ekle..., `rules_edit.py`, `POST /api/rules/add`): Range, InList, Counter,
  Periodic, NotReceived, ReceivedWithin; hedef ortak (`[tool.asl] rules` fonksiyonunun `return [...]` listesi),
  suite ya da test (`@rules`). Önce fark gösterilir, eski dosya `<logs>/.source-backup` altına yedeklenir.
- **HttpCom servisi** (Bench → Services, `uts_service.py`): istasyondaki HttpCom via'ları için başlatma
  otomatik / elle seçimi (`[<via>] start = true|false`), Başlat / Durdur ve durum (`GET /api/uts`,
  `POST /api/uts/start|stop`). Elle modda adaptör servisi başlatmaz, yalnızca bağlanır; Bench açılmadan önce
  servisi Başlat ile ya da kendiniz açın. Durdur yalnızca arayüzün başlattığı süreci kapatır. Durum
  `<logs>/.uts-service.json` içinde tutulur. `is_ready` henüz yazılmadıysa durum "bilinmiyor" görünür.

## Düğmelerin çalışması (23 Aralık akşam)

Kullanıcı isteği: düzen aynı kalsın, ekrandaki düğmeler gerçekten çalışsın.

- **Açık Bench'te Bench sekmesi** gerçek durumu gösterir (`status()` → `channels`, `services`): kanal Kes / Bağlan
  (`link`: adaptörü kapatır / `adapter.open(comm.rx.sink)` ile yeniden açar, periyodikleri durdurur / sürdürür,
  `LinkOk` + `RxTimeoutWarning` `rules.suspended` ile susar, `ADAPTER_DOWN` / `ADAPTER_UP` sınır satırı), PSU ON /
  OFF (`power`), node aç / kapat ve senaryo (`node_set scenario`), servis aç / kapat (`service`: CommLogger /
  ErrorLog aboneliği, MonitorService spec.csv yazıcısı; `SERVICE_OFF` / `SERVICE_ON`).
- DUT ve güç kaynağı istasyonda yoksa Bench'te görünmez ("+ ekle" kartları kalktı). Sağ panelde "İstasyon
  dosyasında düzenle"; panelin ayar alanları canlıda yerel kopyayı değiştirmez, not gösterir.
- **Menüler:** Bench (aç / kapat, denetle, güç, cycle, `DUT → <durum>`), Araçlar (kural ekle, mesaj gönder,
  mesaj sınıfları, header, rapor oluştur, testleri topla), Yardım (`GET /api/docs/<ad>` → docs/kilavuz/*.html).
  Karşılığı olmayan demo maddeleri canlıda yok (Durum / Uygula, IBIT, reset, manual-step denemesi).
- **Tests & Steps:** renkli kod (`lib/pycode.tsx`), yalnızca seçili testin satırları (dekoratörler dahil) ya da
  tüm dosya; Run ve Run all ayrı düğmeler.
- **Trace:** sağ panelde Ayrıntı / Gönder sekmeleri. Etkileşimli gönderimde son sonucun satırı (✓ / ✗).
- **Üst şerit:** kapalıyken yalnızca istasyon; açılır ve sabitlenir (`localStorage asl-strip-pinned`).
- **Report:** `POST /api/runs/<koşu>/make_report` (`asl-report <koşu klasörü>`), koşu listesinde `has_report`,
  `has_results`; `report.html` ve `test_report.docx` koşu dosyası olarak açılır.
- **İstasyon dosyası:** bölüm kartları açılır kapanır, başlıkta sağ tık ekleme menüsü.

## Sahte düğme kalmadı (23 Aralık gece)

- **Sağ panel ayarları istasyon dosyasına yazar:** `components/LiveStationFields.tsx`, dosyadaki bir tabloyu
  (`['interfaces', kanal]`, `[via]`, `['power']`, `['power','output','1']`, `['dut']`, `['nodes']`) anahtar / değer olarak
  düzenler; Kaydet → `POST stations/<ad>/save` (kontrol, yedek; Bench açıkken ve koşu sürerken 409 kilidi). Değer
  türü dosyadaki eski değerden (sayı / bool / liste), yeni anahtarda metinden.
- **Rules askıya al / allow:** worker `rule_state {key, suspended?, allowed?}` (`rules.suspended(key)` bağlamı açık
  tutulur, `rules.allow` / yeni `RuleEngine.disallow`); `status()` → `rule_state`; sınır satırları `RULE_SUSPENDED`,
  `RULE_RESUMED`, `RULE_ALLOWED`, `RULE_DISALLOWED`. Bench kapanınca kalkar; Bench içindeki koşular bu durumla başlar.
- **İçe aktar → istasyon dosyası:** `POST /api/stations/import {name, text, force}` (`station_edit.import_text`):
  TOML okunur, kontrol edilir, `stations/<ad>.toml` yazılır; var olan dosyanın üstüne yazmaz.
- İstasyonda olmayan DUT, güç, node, variant canlıda kartlarda, CANoe şemasında (`SimulationSetup live`) ve sağ
  panelde görünmez; güç yoksa Operatör kartı. DUT kartı açık Bench'teki durumu ve sınıfı gösterir; sağ panelde
  `go_<DURUM>` istekleri. Canlıda gösterilmeyen demo alanları: etiket / açıklama, splitter, filtre, Reset, heartbeat /
  boot alanları, bozuk paket, rapor ve trafik içe aktarma, local.toml menüsü.

## Adaptör filtresi ve şablonlar (23 Aralık gece)

- Kanal sağ paneli → Adaptör filtresi: worker `filter {channel, op: get|set|clear, kind, groups}` →
  `bench.adapters.set_filter / clear_filter` (`FILTER_SET/CLEAR` işaretleri; test kapsamı geri alır).
- `POST /api/node/new {class, scenario}` → `adapter_new.create_node` (header yanına boş Node şablonu); Ekle → Node.
- `POST /api/variants/new {name, kind: own|base, base, dry_run}` → `ui/variant_new.py` (VARIANTS'a satır, kendi
  paketi, gerekirse `variants.py` + `[tool.asl] variants`; yedek `<logs>/.source-backup`).
- Hata enjeksiyonu kullanıcı kararıyla arayüzde YOK (testte `msg.inject(...)`).

## Mesaj ekleme / düzenleme (23 Aralık gece, kullanıcı "bu sınırla ekle")

`ui/message_edit.py` (ast, import yok): `POST /api/messages/class` (alanlar, düzenlenebilir mi), `POST /api/messages/edit`
{op: add|edit, ..., dry_run, sha, object_sha}. Düz `_fields_` sınıfları yeniden yazılır, diğerleri salt okunur; etki:
kaldırılan alanı kullanan satırlar (.ad, "ad", ad=); yedek `<logs>/.source-backup`. Arayüz `MessageEditor.tsx`.

## Plan durumu

U1-U8 yapıldı: taşıma, istasyon düzenleyici, koşu ve özellik paneli, Trace, Measurement, etkileşimli Bench, rapor,
dekoratör düzenleme. Sonra: proje sihirbazı (Yeni proje / Aç / Farklı kaydet), header düzenleyici, Bench açıkken
test koşusu, gerçek kurallar ve ihlaller, variant seçimi, test adımları ve doğrulamalar.

Arayüzde olmayanlar: hata enjekte etme, kod düzenleme.
