# asl-ui arayüz kılavuzu
> Proje, istasyon, test koşusu ve etkileşimli Bench'in tarayıcıdan kullanımı

@@ baslangic | Başlangıç | Arayüzü kurup açın, ekranı tanıyın, ilk koşunuzu yapın.

## Kurulum ve açma

Arayüz, projenizin yanında çalışan küçük bir sunucudur. Sayfa tarayıcıda açılır. Testleri VS Code'dan ya da terminalden koşmaya devam edebilirsiniz; arayüzün açık olması zorunlu değildir.

1. Projenin sanal ortamına altyapıyı arayüz desteğiyle kurun.
2. Proje kökünde bir kez `asl-ui init` çalıştırın. Başlatma dosyaları yazılır, var olan dosyaların üstüne yazılmaz.
3. `asl-ui.bat` dosyasına çift tıklayın ya da `asl-ui --open` yazın.

```bash
pip install -e "yol/testinginfrastructureasl[ui]"
cd yol/projem
asl-ui init
asl-ui --open
```

| Dosya | Ne yapar |
|---|---|
| `asl-ui.bat` | Windows'ta çift tıklanır. Projedeki ya da bir üst klasördeki `.venv`, `venv` veya `env` ortamını bulur ve arayüzü açar. Pencere kapanınca arayüz durur. |
| `asl-ui.sh` | Linux ve macOS için aynısı. |
| `.vscode/tasks.json` | VS Code görevi. `Ctrl+Shift+P`, Tasks: Run Task, "ASL: Arayüzü aç". |

::: ornek Arayüzü VS Code'un içinde görmek
1. `Ctrl+Shift+P` ile Tasks: Run Task, "ASL: Arayüzü aç" görevini çalıştırın.
2. Terminalde yazan adresi kopyalayın, örneğin `http://127.0.0.1:8765/`.
3. `Ctrl+Shift+P` ile Simple Browser: Show komutunu açıp adresi yapıştırın.
:::

## Başlatma seçenekleri

:: asl-ui --root yol/proje :: Proje kökünü verir. Yazılmazsa bulunduğunuz klasörden yukarı doğru `pyproject.toml` ya da `pytest.ini` aranır.
:: asl-ui --open :: Tarayıcıyı da açar.
:: asl-ui --port 9000 :: Portu seçer. Yazılmazsa 8765'ten başlayarak ilk boş port kullanılır.
:: asl-ui --results yol/kosular :: Koşu klasörlerinin yerini verir. Yazılmazsa `[tool.asl] logs`, o da yoksa `logs/runs`.
:: asl-ui --new :: Bu projenin arayüzü zaten açık olsa da yenisini başlatır. Yazılmazsa açık olan sayfa gösterilir.
:: asl-ui --host 0.0.0.0 --token GIZLI :: Başka bilgisayardan erişim açar. Sayfa `http://adres:port/?token=GIZLI` ile açılır.

::: ornek Test bilgisayarındaki arayüzü masanızdan izlemek
Test bilgisayarında:

```bash
asl-ui --root D:/projeler/fan_kontrol --host 0.0.0.0 --port 8765 --token lab-anahtari
```

Kendi bilgisayarınızda tarayıcıya `http://<test-bilgisayarı>:8765/?token=lab-anahtari` yazın. "VS Code'da aç" bağlantıları yalnızca proje sizin bilgisayarınızdaysa çalışır.
:::

## Ekranı tanıma

![Ana ekran: üstte menüler, altında sekmeler, onun altında durum şeridi](home.webp)

| Yer | Ne gösterir |
|---|---|
| En üst satır | Menüler, seçili istasyon dosyası, `Canlı · <proje>` etiketi ve TR / EN dil seçimi. |
| Sekmeler | Bench, Tests & Steps, Rules, Trace & Messages, Measurement, Report. |
| Open Bench | Seçili istasyonla etkileşimli Bench'i açar. Açıkken Close Bench olur. |
| Durum şeridi | İstasyon, cihazın durumu (DEV), güç (PSU) ve donanımı kimin kullandığı. Koşu sürerken ilerleme de burada görünür. |
| Sağ panel | Seçili sekmenin ayrıntıları. Ok ile daralır, iğne ile sabitlenir. |

"Donanım" alanı üç değer alır: boş, koşu ya da etkileşimli Bench. Donanımı aynı anda yalnızca biri kullanır.

## İlk koşu

1. Dosya menüsünde İstasyon başlığından istasyonu seçin. Cihaz yoksa `sim` seçin.
2. Tests & Steps sekmesine geçin.
3. Ağaçtan bir test seçip Çalıştır'a basın. Hepsi için Koşu, Tümünü koş.
4. Sonuç ağaçtaki simgede, akış alttaki "Canlı Test Çıktısı" alanında görünür.
5. Paketlere Trace & Messages, özete Report sekmesinden bakın.

::: ornek Beş dakikada boş klasörden geçen teste
1. Dosya, Yeni proje. Klasör adını yazın ve "Bu adla" düğmesine basın.
2. İleri ile kanalları ve header'ı olduğu gibi geçin. Örnek test seçili kalsın.
3. Oluştur ve aç. Arayüz yeni projeye geçer ve bir test listeler.
4. Koşu, Tümünü koş. `test_status_arrives` simülasyonda PASSED olur.
:::

@@ proje | Proje | Yeni proje oluşturun, var olanı bağlayın, kopyalayın ve header'ı düzenleyin.

## Yeni proje

Dosya, Yeni proje dört adımlık bir sihirbaz açar.

1. **Klasör:** boş ya da henüz olmayan bir klasör seçin.
2. **Ad ve kanallar:** her kanalın adı, koddaki adı, simülasyondaki protokolü ve arayüz numarası.
3. **Header:** hazır alanları değiştirin ya da silip kendiniz kurun. Aileler, gelen paketin hangi alanlardan tanınacağını söyler.
4. **Seçenekler:** cihazın variant'ları (varsa, ör. `A, B`), örnek mesaj ve test, isteğe bağlı `git init`.

![Yeni proje, 2. adım: ad ve kanallar](wiz2.webp)

![Yeni proje, 3. adım: header alanları ve aileler](wiz3.webp)

Oluşturulan klasör:

```text
fan_kontrol/
  pyproject.toml        arayüz ve pytest ayarları
  asl-ui.bat  asl-ui.sh  .vscode/tasks.json
  lib/project/          settings, types, channels, header, conditions, rules, fixtures
  lib/icd/              messages.py (sınıflar), instances.py (nesneler)
  lib/helpers/          projenin yardımcıları
  stations/sim.toml     simülasyon istasyonu
  test_cases/           conftest.py, test_example.py
  logs/                 koşular
```

`lib` pip ile kurulmaz; pytest onu proje kökünden bulur. Sihirbaz `.venv` kurmaz.

::: ornek Aynı projeyi komut satırından oluşturmak
```bash
asl-ui new D:/projeler/fan_kontrol --name fan_kontrol --channel CONTROL=rs422.p0:rs422:0 --channel DIAG=ethernet.p1:ethernet:1
```

`--channel` değeri `KodAdı=kanal.adı:protokol:arayüz` biçimindedir. `--no-example` örnek mesaj ve testi yazmaz, `--git` depoyu da başlatır.
:::

::: ornek Variant'ları olan bir cihaz için proje
Son adımda variant adlarını yazın ya da komutta her biri için `--variant` verin:

```bash
asl-ui new D:/projeler/fan_kontrol --variant A --variant B
```

`lib/project/variants.py` (farkların tablosu), `lib/icd/signals.py` (ortak adlar), `lib/icd/variant_a` ve `variant_b` (mesajlar), `stations/sim_a.toml` ve `sim_b.toml` oluşur. Örnek test iki istasyonda da geçer.
:::

## Var olan projeyi açma ve bağlama

Dosya, Aç son projeleri ve bir klasör gezginini gösterir. Klasörün `pyproject.toml` dosyasında `[tool.asl]` varsa proje hemen açılır.

Yoksa **Bağla** adımı gelir. Kanal sınıfı, header sınıfı, mesaj modülleri, istasyon ve koşu klasörü için bulunan adaylar önerilir. "Bağla ve aç" yalnızca `[tool.asl]` bölümünü yazar; klasörleriniz değişmez.

```toml
[tool.asl]
channels = "lib.project.channels:Channels"       # kanal sınıfı
projects = ["lib.project.header:ProjectBase"]    # header sınıfı
messages = ["lib.icd.messages", "lib.icd.instances"]
rules    = "lib.project.rules:project_rules"     # her testin ortak kuralları
stations = "stations"
logs     = "logs"
station  = "sim"                                 # varsayılan istasyon
```

::: dikkat
Arayüz istasyonu ve koşu klasörünü `ASL_STATION` ve `ASL_LOG_DIR` ortam değişkenleriyle verir. Projenin `bench` fixture'ı bunları okumuyorsa koşu, arayüzde seçtiğiniz istasyonla değil koddaki istasyonla başlar.
:::

::: ornek Eski bir projenin fixture'ını arayüze hazırlamak
```python
import os
from pathlib import Path

import pytest

from asl_testing import Bench
from asl_testing.ui.inbench import current_bench
from lib.project.channels import Channels
from lib.project.header import ProjectBase
from lib.project.rules import project_rules

ROOT = Path(__file__).resolve().parents[2]
STATION = Path(os.environ.get("ASL_STATION") or ROOT / "stations" / "sim.toml")
LOG_DIR = Path(os.environ.get("ASL_LOG_DIR") or ROOT / "logs")

@pytest.fixture(scope="session")
def bench():
    shared = current_bench()          # arayüzde Bench açıksa koşu onun içinde yapılır
    if shared is not None:
        yield shared
        return
    with Bench(STATION, Channels, [ProjectBase], rules=project_rules(), log_dir=LOG_DIR) as b:
        yield b
```
:::

## Farklı kaydet

Dosya, Farklı kaydet projeyi boş bir klasöre kopyalar. Koşular, `stations/local.toml`, sanal ortam, önbellekler, yedekler ve `.git` kopyalanmaz.

![Farklı kaydet penceresi](saveas.webp)

::: ornek Yeni bir cihaz için iskelet çıkarmak
"Yalnızca iskelet" kutusunu işaretleyin. Kütüphane, istasyonlar ve `conftest.py` gelir, testler gelmez. Sonra Bench, Header'dan yeni cihazın header'ını düzenleyin.
:::

## Header düzenleyici

Bench sekmesinde **Header**, projenin header dosyasını düzenler. Değişiklik doğrudan Python dosyasına yazılır; ayrı bir tanım dosyası yoktur.

- Alan adı, tipi, dizi boyu, sırası ve kurucuda istenip istenmediği.
- Bayt sırası, varsayılan kanal, yön ve zamanlama.
- Aileler: signature alanları ya da "Signature yok (kanalla)", ailenin kendi kanalı.

![Header alanları ve aileler](header.webp)

Kaydetmeden önce **Farkı ve etkiyi göster** düğmesine basın. Dosya farkını, her mesajın eski ve yeni boyunu, düzeltmeniz gereken çağrıları ve çakışan aileleri listeler.

![Header değişikliğinin etkisi: mesaj boyları ve dosya farkı](header_impact.webp)

::: dikkat
Header boyu değişince eski koşuların `traffic.csv` kayıtları yeni header'la yanlış çözülür. Eski koşulara bakmanız gerekiyorsa projenin eski halini Farklı kaydet ile saklayın.
:::

::: ornek Header'a bir baytlık durum alanı eklemek
1. Bench, Header, Alan ekle. Ad `status`, tip `c_uint8`.
2. "Kurucuda" kutusunu boş bırakın; `mesaj(SRC, DEST, ID)` çağrıları değişmeden kalır.
3. Farkı ve etkiyi göster. Örnek projede header 16 bayttan 17 bayta, `comut` mesajı 26 bayttan 27 bayta çıkar.
4. Kaydet. Eski dosya koşu klasörünün altındaki `.source-backup` klasörüne kopyalanır.
:::

::: not
Ofset ve "Toplam … bayt" dosyadaki sınıftan (ctypes) okunur. Tabloyu değiştirince boş kalır; yeni boyu "Farkı ve etkiyi göster" verir. Sınıf yüklenemiyorsa (ya da yeni proje sihirbazında) bu değerler boştur.
:::

@@ istasyon | İstasyon | Hangi kanalın hangi hattan geçtiğini, gücü, node'ları ve DUT'u seçin.

## İstasyon seçme

İstasyon, bir masanın ayar dosyasıdır: `stations/<ad>.toml`. Aynı testler başka istasyonla başka donanımda koşar.

Dosya menüsündeki İstasyon başlığından seçin. Koşu ya da Bench açıkken değiştirilemez. Seçiminiz sonraki koşulara `ASL_STATION` olarak gider.

## Variant seçme

Cihazın variant'ları varsa üst şeritte `variant=` yanında bir liste çıkar. Adlar projenin variant tablosundan gelir (`pyproject.toml`, `[tool.asl] variants`). Aynı seçim Koşu menüsünde de vardır.

Seçim, istasyon dosyasındaki `variant` satırına yazılır; VS Code'dan koşulan testler de onu kullanır. Koşu ya da Bench açıkken değiştirilemez.

![Variant B seçili: bu variant'ta atlanacak test soluk](variant.webp)

- Seçilen variant'ta atlanacak testler ağaçta soluk görünür.
- Variant'ın kullandığı bir kanalın istasyonda satırı yoksa seçim yine yazılır ve eksik kanal bildirilir. Satırı İstasyon dosyası görünümünde ekleyin ya da o variant'ın istasyonunu seçin.
- Koşunun hangi variant'la yapıldığı raporda istasyonun yanında yazar.

Listede ad yoksa projede variant tanımlı değildir ve `variant=—` görünür.

## Bench görünümleri

| Görünüm | Ne için |
|---|---|
| Modüler | Bench'in parçaları kart olarak: Comm, DUT, güç, servisler. |
| Şema (CANoe) | Hatlar, node'lar ve test modülünün hatlara bağlantısı. |
| Hatlar | Kanalların listesi. |
| Servisler | Koşu dosyalarını yazan servisler. |
| İstasyon dosyası | Toml dosyasını düzenleme. |
| Header | [Header düzenleyici](#proje/header-duzenleyici). |
| Mesajlar | Projenin mesaj sınıfları, alanları ve modüllerin kurduğu mesaj nesneleri. Bench kapalıyken de çalışır. |
| Etkileşimli | [Etkileşimli Bench](#bench). |

![Şema görünümü: üç hat, cihaz, node ve test modülü](schema.webp)

::: not
Modüler görünümdeki "LINK UP", "Bağlı" ve servislerdeki "ON" yazıları sabittir, hattı ölçmez. Bağlantıyı Bench, Kontrol et ile ya da Bench'i açarak görün.
:::

## İstasyon dosyasını düzenleme

![İstasyon dosyası düzenleyicisi](station.webp)

| Bölüm | Ne yazılır |
|---|---|
| Arayüzler | Projenin her kanalı için `via` ve o hattın ayarları. Eksik ya da fazla satır işaretlenir. |
| Adaptörler | Her `via` için ortak ayarlar, isterseniz kendi adaptör sınıfınız. |
| Güç kaynağı | Tip, bağlantı ve çıkışların gerilim / akım değerleri. |
| Node'lar ve DUT | `modül:Sınıf` adları. |

- **Yeni** ve **Kopyala** yeni istasyon açar. **Varsayılan** o istasyonu projenin varsayılanı yapar.
- **Doğrula ve önizle** istasyonu ayrı bir süreçte kurar ve sorunları listeler. Donanıma bağlanmaz.
- **Kaydet** sorun varsa yazmaz; gerekirse "Yine de kaydet" kullanın. Yorumlar korunur, eski dosya `stations/.backup` klasörüne kopyalanır.

| `via` | Hat | Satır ayarları |
|---|---|---|
| `sim` | Simülasyon, cihaz gerekmez | `protocol`, `interface` |
| `httpcom` | HttpCom servisi | `protocol`, `interface`, `config` |
| `serial` | Bilgisayarın COM portu | `port`, `baudrate`, `bytesize`, `parity`, `stopbits` |
| `udp` | Ethernet, UDP | `ip`, `port`, `local_port`, `local_ip` |
| `replay` | Kaydedilmiş koşu | `recorded` |

::: ornek Simülasyon istasyonundan gerçek masa istasyonu çıkarmak
1. `sim` istasyonunu seçip Kopyala deyin, adını `lab1` yazın.
2. `rs422.p0` satırında `via` için `serial` seçin, `port` alanına `COM5`, `baudrate` alanına `115200` yazın.
3. Güç kaynağında tipi `cpx400dp` yapın, `host` alanına cihazın adresini yazın.
4. Node'lardan cihazı taklit eden node'u silin; gerçek cihaz kendisi cevap verir.
5. Doğrula ve önizle, sonra Kaydet.

Oluşan dosya:

```toml
[interfaces]
"rs422.p0" = { via = "serial", port = "COM5", baudrate = 115200 }

[power]
type = "cpx400dp"
host = "192.168.1.60"
switch = [1]
[power.output.1]
voltage = 28.0
current = 3.0

[dut]
class = "lib.project.dut:MyDut"
```

Kanalların hepsine satır verin. Satırı olmayan kanal kontrol sırasında sorun olarak görünür.
:::

Satırlara sağ tıklayınca via değiştirme, ayarları satırı olmayan bir kanala kopyalama, TOML satırını kopyalama ve silme gelir.

## Yeni adaptör eklemek

Kütüphanedeki via'lar (sim, httpcom, serial, udp, replay) yetmiyorsa Adaptörler kartında **Yeni adaptör** deyin.

| Alan | Ne yazılır |
|---|---|
| ad (via) | Küçük harf, rakam ve `_`. Hem dosya hem via adı olur. |
| Tür | **Kanal başına port**: seri ya da UDP gibi her kanalın kendi portu var. **Serbest**: gönderme ve okumayı kendiniz yazarsınız (servis, kart sürücüsü). |
| satır ayarları | Her kanal satırına yazılacak ayarlar, örneğin `port, baudrate`. |
| zorunlu satır ayarları | Satırda bulunması gerekenler. |
| adaptör ayarları | `[<ad>]` bölümüne bir kez yazılanlar, örneğin `timeout`. |

Oluştur deyince header modülünün yanında `adapters/<ad>.py` yazılır, istasyona `[<ad>] class = "..."` eklenir ve seçtiğiniz kanalların via'sı yeni adaptör olur. Dosyadaki `open_port`, `read_port`, `write_port` (ya da `send`, `receive`) gövdelerini doldurun, sonra istasyonu kaydedin.

Kendi adaptörünüzün satır ayarları ve `[<ad>]` bölüm ayarları sınıftan okunur ve alan olarak çıkar. Sınıfa `config_keys = {"*": ["bufferSize"]}` yazarsanız satırın `config` bölümü bu alanları önerir. Dosyayı değiştirdikten sonra **Yeniden oku** deyin.

::: ornek Hatalı bir istasyonu bulmak
Bench menüsünden Kontrol et'i seçin. Sorun yoksa kaç kanalın kurulduğu yazılır (`✓ sim: 3 channels`). Yanlış sınıf adı ya da eksik ayar varsa hatanın metni aynı yerde çıkar.
:::

@@ testler | Testler | Testleri bulun, koşturun, sonucu izleyin ve test bilgilerini düzenleyin.

## Test ağacı

Soldaki ağaç dosya, sınıf ve test sırasıyla dizilir. `@spec(id=...)` verilmiş testler kimlikleriyle görünür. Bir teste tıklayınca sağ panelde açıklaması, gereksinimleri, ön koşulu, olayı ve kuralları çıkar.

Yeni bir test yazdıysanız Dosya, Projeyi yeniden oku ile ağacı yenileyin.

Bir teste sağ tıklayınca: bu testi ya da dosyayı koşma, testi / suite'i düzenleme, kodu gösterme, VS Code'da açma, adı, pytest kimliğini ya da gereksinimleri kopyalama. Dosya satırına sağ tıklayınca dosyayı koşma ve VS Code'da açma.

## Mesajlar

Bench, Mesajlar görünümü projenin mesaj sınıflarını (alanlar, ofsetler, boy, aile) ve modüllerde kurulan mesaj nesnelerini (kanal, yön, signature) listeler. Bench kapalıyken de çalışır. Arama kutusu sınıf, alan, nesne ya da kanal adıyla süzer.

Arayüz yalnızca header modülünün yanındaki modülleri ve `pyproject.toml` `[tool.asl] messages` satırındakileri okur. Mesajlarınız başka bir paketteyse (örneğin `lib/icd/`) panel sarı bir uyarı gösterir: işaretli modüller **pyproject.toml'a ekle** ile `messages` satırına yazılır.

Satırlara sağ tıklayınca: VS Code'da açma, Trace'te bu mesajı süzme, açık Bench'te o sınıftan gönderim satırı ekleme, adı ya da `import` satırını kopyalama.

## Koşturma ve durdurma

| İstediğiniz | Yol |
|---|---|
| Bütün testler | Koşu, Tümünü koş |
| Bir test | Ağaçtan seçin, Çalıştır |
| Bir dosya | Tests & Steps sekmesinde Koşum menüsü |
| Durdurma | Koşu, Koşuyu durdur |
| Bir türün testleri | Koşu, Test türü (`@spec` `type`): ağaç ve Tümünü koş yalnızca o türü alır |

![Koşu sürerken ağaç, ilerleme ve canlı çıktı](run_progress.webp)

![Koşu bitince: başarısız testin adımları, beklenen ve gerçekleşen değerleri](run_done.webp)

Aynı anda tek koşu olur. VS Code'dan ya da terminalden başlattığınız koşu da canlı görünür; o sürerken arayüz yalnızca izler.

::: ornek Başarısız bir testin nedenini bulmak
1. Ağaçta kırmızı simgeli testi seçin. "Adımlar ve Kontroller" kalan doğrulamanın beklenen ve gerçekleşen değerini, varsa kural ihlalini gösterir.
2. Trace & Messages sekmesinde arama kutusuna mesajın adını yazın. Son sütun paketin hangi teste ait olduğunu gösterir.
3. Report sekmesinde `errors.log` dosyasını açın. Checksum hataları, zaman aşımları ve hat hataları oradadır.
4. Bütün koşuyu tek sayfada görmek için terminalde `asl-report` yazın; koşu klasöründe `report.html` oluşur.
:::

::: ornek VS Code'dan koşup arayüzden izlemek
Arayüz açıkken testi VS Code'un Test panelinden başlatın. Durum şeridindeki Donanım alanı koşuyu gösterir, Trace ve Measurement kendiliğinden dolar. Bunun için projenin `log_dir` klasörü ile `[tool.asl] logs` aynı olmalıdır.
:::

::: not
"Adımlar ve Kontroller" testin adımlarını (`with step(...)` / `soft_step`), her adımdaki doğrulamaları (beklenen, gerçekleşen, zaman, sonuç), kural ihlallerini ve log satırlarını gösterir. Adıma girmeyen doğrulamalar "Adım dışı" başlığı altındadır. Kayıtlar koşunun `results.jsonl` dosyasından test bitince gelir; test sürerken boştur. Doğrulamanın zamanına tıklayınca Trace o anı gösterir.

Trace & Messages'ta aynı kayıtlar paketlerin arasında, zamanlarına göre görünür: adım (▶), doğrulama (✔ / ✘) ve kural (⚠) satırları. Araç çubuğundaki **Adımlar** ve **Log** düğmeleri bunları açıp kapatır; RX / TX süzgeci seçiliyken yalnızca paketler görünür.
:::

## Test bilgilerini düzenleme

Sağ paneldeki **Testi düzenle** ve **Suite'i düzenle**, testin üstündeki dekoratörleri değiştirir: `@spec` alanları, `@precondition`, sınıf için `@after_event` ve `@rules`. Testin gövdesine dokunmaz.

1. Alanları değiştirin. En alttaki kutudan yeni alan ekleyebilirsiniz.
2. Farkı göster ile dosyada ne değişeceğine bakın.
3. Dosyaya yaz. Eski dosya koşu klasörünün altındaki `.source-backup` klasörüne kopyalanır.

![Testi düzenle: alanlar ve yazmadan önceki fark](decorator.webp)

::: ornek Bir sınıfı her testten önce OPERATIONAL'a getirmek
1. Sınıftan bir test seçip Suite'i düzenle'ye basın.
2. `@precondition` listesinden `operational` seçin. Listede projenin tanımladığı adlar görünür.
3. Farkı göster, Dosyaya yaz. Sınıfın üstüne şu satır gelir:

```python
@precondition("operational")
class TestLive:
    ...
```
:::

::: ornek Power cycle sonrası testleri arayüzden koşturmak
1. Açılış kaydına bakan sınıfı seçin, Suite'i düzenle ile `@after_event` için `powerup` seçin.
2. Sınıftan bir testi ya da dosyanın tamamını koşturun. Cihaz sınıf başında bir kez kapatılıp açılır ve OPERATIONAL beklenir.
3. Sınıfın testleri o açılışın kaydını okur; her test için güç yeniden kesilmez.
4. Trace sekmesinde açılış sırasında gelen paketleri görebilirsiniz.

Olayın ve testlerin kodu, kod kılavuzunun "Ön koşul ve olay" sekmesindedir.
:::

@@ bench | Etkileşimli Bench | Cihazı elle açın, mesaj gönderin, node davranışını değiştirin, testleri açık Bench'te koşun.

## Bench'i açma ve kapatma

Open Bench düğmesi seçili istasyonla bağlantıyı kurar. Bütün işlemler ayrı bir koşu klasörüne yazılır; Trace ve Measurement onu canlı gösterir.

![Etkileşimli Bench: güç, DUT, node'lar](live0.webp)

Bench açıkken istasyon, header ve test dosyaları yazılamaz. Mesaj, kanal ya da node kodunu değiştirdiyseniz Bench'i kapatıp yeniden açın.

## Güç ve DUT

| Düğme | Ne yapar |
|---|---|
| ON / OFF | Gücü açar, kapatır. |
| dut.restart() | Kapatır, istasyondaki `off_time` kadar bekler, açar. |
| request IBIT | DUT sınıfında `go_IBIT` varsa görünür. Komutu gönderir ve cihazın o duruma geçmesini bekler. Yazdığınız her `go_<DURUM>` için bir düğme çıkar. |

![Güç açıldıktan sonra durum OPERATIONAL](live1.webp)

İstasyonda `[power]` yoksa arayüz elle adım sorar. Gücü siz değiştirip Evet'e basarsınız. Hayır, adımı başarısız yapar.

![Elle adım: operatöre güç sorusu](manual.webp)

::: ornek Cihazı kapatıp açmak ve OPERATIONAL'a geçişini görmek
1. Open Bench, sonra Güç bölümünde ON.
2. `dut.restart()` düğmesine basın.
3. Durum şeridinde DEV alanını izleyin. Simülasyonda BOOTING, PBIT ve OPERATIONAL sırayla geçer.
4. Measurement sekmesinde durum mesajının alanını eklerseniz geçişi grafikte görürsünüz.
:::

## Node'lar

Node kartında node'un değiştirilebilen özellikleri listelenir. Değeri yazıp Enter'a basın. Durdur node'u susturur, Başlat geri getirir.

::: ornek Cevap vermeyen cihazı denemek
1. `device` node'unun `scenario` alanına `no_answer` yazıp Enter'a basın.
2. Mesaj gönderme bölümünden `0x21` isteğini gönderin.
3. Trace'te isteğin TX satırı görünür, cevap gelmez.
4. Alanı `normal` yapıp aynı isteği yineleyin; cevap gelir.
:::

## Mesaj gönderme

Kayıtlı gönderim mesajları liste halinde görünür. Satırı açıp alanlarını değiştirin, uçak simgesiyle bir kez gönderin. Periyodu olan mesajda Başlat ve Durdur da vardır.

Listede olmayan bir mesaj için **Yeni gönderim satırı**'nı kullanın: mesaj sınıfını seçin, kurucu değerlerini yazın, isterseniz saniye olarak periyot verin. Değerler `0x21` biçiminde de yazılabilir.

![Mesaj gönderme listesi ve yeni gönderim satırı](live_send.webp)

::: ornek Yarım saniyede bir istek göndermek
1. Yeni gönderim satırında `comut` seçin.
2. `sourceid` 1, `destinationid` 2, `messageid` 0x21, periyot 0.5 yazıp Ekle'ye basın.
3. Yeni satırda `comut` değerini 5 yapın ve Başlat'a basın.
4. Trace'te her TX'ten sonra 0x20 cevabını görürsünüz; ilk değeri 6 olur.
5. Bitince Durdur.
:::

Her işlem Komut geçmişi bölümünde saatiyle ve sonucuyla kalır.

## Açık Bench'te test koşma

Bench açıkken Çalıştır, yeni bağlantı kurmadan testi açık Bench'in içinde koşar. Cihaz açık kalır, kaldığınız yerden devam edersiniz.

![Test açık Bench'in içinde koştu](live_run.webp)

- Testin başlattıkları test sonunda geri alınır, sizin başlattıklarınız sürer.
- Koşu sürerken gönderme ve güç düğmeleri kapalıdır.
- Test dosyaları her koşuda yeniden okunur; mesaj ve node modülleri okunmaz.

::: ornek Cihazı elle hazırlayıp yalnız bir testi yinelemek
1. Open Bench ve ON. DEV alanı OPERATIONAL olana kadar bekleyin.
2. Tests & Steps sekmesinde testi seçip Çalıştır'a basın.
3. Testi VS Code'da düzeltip kaydedin, yeniden Çalıştır'a basın. Cihaz yeniden açılmaz.

`@after_event("powerup")` yazılmış bir sınıfı koşturursanız cihaz yine kapatılıp açılır; olay bunu ister.
:::

@@ izleme | İzleme | Kuralları ve ihlalleri görün, paketleri okuyun, alanları çözün, değerleri grafikte izleyin.

## Parça ekleme

Bench araç çubuğundaki **Ekle** menüsünden adaptör, DUT, güç kaynağı ya da node eklenir. Seçim istasyon dosyasına yazılır. DUT için projedeki DUT sınıflarından biri seçilir ya da yeni bir DUT dosyası oluşturulur.

İstasyonda DUT ya da güç kaynağı yoksa Bench görünümünde o kartın yerinde kesik çizgili bir "+ ekle" kartı görünür.

**Yeni** düğmesi yeni bir Bench (istasyon) oluşturur: kanallar ve via, adaptör, güç, DUT ve node'ları sırayla seçersiniz.

## HttpCom servisi

Bench → Services sekmesinde istasyondaki her HttpCom bağlantısı için bir satır vardır.

| Alan | Ne yapar |
|---|---|
| Başlatma: otomatik | Bench açılırken servis cevap vermiyorsa adaptör onu başlatır. |
| Başlatma: elle | Adaptör servisi başlatmaz, yalnızca bağlanır. Servis cevap vermiyorsa Bench açılmaz. |
| Başlat / Durdur | Servisi arayüzden açar ya da kapatır. Durdur yalnızca arayüzün başlattığı servisi kapatır. |
| Durum | cevap veriyor, cevap vermiyor ya da bilinmiyor |

Seçim istasyon dosyasındaki `start` ayarına yazılır.

## Rules sekmesi

Tablo projede geçerli kuralları gösterir. Kurallar kodda yazılır; arayüz yalnızca gösterir.

| Kaynak | Nereden |
|---|---|
| varsayılan (Bench) | Her Bench'te: checksum, fazla bayt, bilinmeyen paket, hat hatası, RX zaman aşımı |
| ortak (proje) | `[tool.asl] rules` fonksiyonunun listesi (`lib/project/rules.py`), her test |
| variant B | Seçili variant'ın kendi kuralları (variant tablosunda `rules=`) |
| @rules | Testin ya da sınıfının `@rules(...)` dekoratörü; koşul sütununda hangi testte olduğu yazar |

Tablo seçili variant'a göre değişir. Variant'ta olmayan bir sinyale bağlı kural soluk görünür ve "bu variant'ta yok" yazar, çünkü o variant'ta denetlenmez. O variant'ta atlanacak testlerin kuralları listelenmez.

Sağdaki İhlaller paneli son koşunun ihlallerini gösterir (koşunun `errors.log` dosyasındaki `RULE` satırları): kural, neden, zaman ve o an koşan test. "Trace'te göster" pakete gider. Tablodaki İhlal sütunu aynı kuralın ihlal sayısıdır.

Kurallar menüsündeki **Kural ekle…** kuralı doğrudan koda yazar: her test için `project_rules()` listesine, bir suite ya da test için `@rules(...)` dekoratörüne. Kaydetmeden önce fark gösterilir, eski dosya yedeklenir. "Kural kodu oluştur…" ise kodu yalnızca panoya kopyalar.

Tests & Steps'te seçili testin altında o testte geçerli kurallar ve son koşudaki ihlalleri, hangi adımda olduklarıyla listelenir.


## Trace & Messages

Koşunun bütün paketleri zaman, kanal, yön, mesaj, boy, baytlar ve test sütunlarıyla listelenir.

![Trace: solda paketler, adımlar ve doğrulamalar, sağda seçili paketin çözülmüş alanları](trace.webp)

Bilerek bozulan paketlerin (`msg.inject`) yönü `TX-FAULT` yazar.

| İşlem | Nasıl |
|---|---|
| Yön ya da kanal seçme | Filtre menüsü |
| Mesaj arama | Üstteki arama kutusu |
| Alanları görme | "Alanlar" açıkken her satırda yazar; satıra tıklayınca sağ panelde ayrıntılı çözülür. Sınıf bulunamazsa sarı uyarı çıkar. |
| Mesajı yeniden gönderme | Sağ paneldeki `send()`; Bench açık olmalı |
| Listeyi durdurma | Duraklat. Kayıt sürer, yalnızca ekran durur. |
| Dosyaya alma | Trafik menüsünden CSV |

::: ornek Bir komuta kaç milisaniyede cevap geldiğine bakmak
1. Arama kutusuna mesajın adını yazın.
2. TX satırını bulun ve `time (s)` değerini okuyun.
3. Üstündeki ilk RX cevabının zamanından çıkarın. Liste en yeni paketten eskiye doğru dizilir.

Bunu testte doğrulamak için kod kılavuzundaki "Süre ölçme" örneğine bakın.
:::

## Measurement

Seçtiğiniz alanları zamana göre çizer. Veri koşunun `traffic.csv` dosyasından gelir, koşu sürerken iki saniyede bir yenilenir.

![Measurement: cihazın modu ve mesaj sayacı aynı grafikte](meas.webp)

::: ornek Cihazın modunu grafikte izlemek
1. Sağ panelde "Sinyal ekle" bölümünden durum mesajını seçin.
2. Altındaki listeden alanı seçin, örneğin `comut[0]`, ve Ekle'ye basın.
3. İkinci bir alan ekleyin, örneğin `messageCounter`. İkisi aynı zaman ekseninde çizilir.
4. Fareyi grafiğin üstünde gezdirerek o andaki değerleri okuyun.
:::

Tablodaki "Limit Aralığı" ve "Durum" sütunları denetim yapmaz. Sınır denetimi için kodda `Range` kuralını kullanın.

@@ rapor | Rapor | Koşuları karşılaştırın, gereksinimleri izleyin, dosyaları dışa aktarın.

## Koşu raporu

Üstteki listeden koşuyu, yanındaki süzgeçten sonucu seçin. Kartlar toplamları, tablo her testin sonucunu, süresini ve paket sayısını gösterir. Satıra tıklayınca ayrıntı sağda açılır.

![Rapor: sonuçlar, gereksinim matrisi ve test ayrıntısı](report.webp)

Gereksinimler testlerdeki `@spec(requirements=[...])` alanından gelir. Bir test birden çok gereksinime bağlıysa her biri için bir satır görünür.

::: ornek Hangi gereksinimin testi kaldığını bulmak
1. Koşuyu seçin, süzgeci FAILED yapın.
2. "Gereksinim" sütunu etkilenen gereksinimi gösterir.
3. `trace_matrix.csv` düğmesiyle tabloyu Excel'de açılacak biçimde indirin.
:::

## Koşu dosyaları

Her koşu kendi klasörüne yazılır: `<logs>/<tarih_saat>_<istasyon>/`.

| Dosya | İçinde |
|---|---|
| `traffic.csv` | Her paket ve koşu, sınıf, test, olay sınırları |
| `errors.log` | Zaman aşımı, bozuk ve tanınmayan paketler, hat hataları, kural ihlalleri (`RULE`) |
| `spec.csv` | Testlerin kimliği, gereksinimleri ve sonucu |
| `results.jsonl` | Her testin adımları, doğrulamaları ve ihlalleri; "Adımlar ve Kontroller" bunu okur |
| `report.html`, `doors/*.csv` | Terminalde `asl-report` yazınca oluşur. Ayrıntı kod kılavuzunun "Kayıt ve izleme" sekmesindedir |

## Dışa aktarma

- **Son koşunun dosyaları:** Dışa aktar menüsünün başındaki `traffic.csv`, `errors.log`, `spec.csv`.
- **Eski bir koşunun dosyaları:** Report sekmesinde koşuyu seçin, üstteki dosya düğmelerini kullanın.
- **Test adımları, kural ihlalleri, kural dökümü:** ekrandaki koşunun adımları, ihlalleri ve kuralları. Koşu bitince dolar.
- **Test case'ler (JSON):** bütün testlerin adları, açıklamaları, gereksinimleri ve ön koşulları.

::: ornek Hatalı koşuyu bir arkadaşınıza göndermek
Report'ta koşuyu seçip üç dosyayı indirin. Karşı taraf trafiği `replay` istasyonuyla aynı testlere oynatabilir; istasyon örneği kod kılavuzunun "Kayıt ve izleme" sekmesindedir.
:::

@@ yardim | Menüler ve sorunlar | Menülerin karşılığı, henüz çalışmayan alanlar ve sık karşılaşılan durumlar.

## Menüler

| Menü | Canlı projede kullandıklarınız |
|---|---|
| Dosya | Yeni proje, Aç, Farklı kaydet, istasyon seçimi, Projeyi yeniden oku, Projeyi VS Code'da aç |
| Dışa aktar | Son koşunun dosyaları, Test case'ler (JSON), pytest komutunu kopyala |
| Bench | Bench'i aç / kapat, Etkileşimli Bench, İstasyonu denetle, İstasyon dosyası, Güç aç / kapat, Güç kes-aç, DUT → `<durum>` (DUT'un `go_` istekleri) |
| Koşu | Tümünü koş, Koşuyu durdur, Seçili test / dosya, Test türü (@spec type) |
| Görünüm | Sekmeler, dil, tema, trafiği ve ölçümü duraklatma |
| Araçlar | Kural ekle, Mesaj gönder, Mesaj sınıfları, Header, Son koşunun raporunu oluştur, Testleri yeniden topla |
| Yardım | Arayüz kılavuzu, Kod kılavuzu (bu sayfalar), Tek donanım sahibi kuralı, Hakkında |

::: ornek Arayüzde seçtiğiniz koşuyu terminalde yapmak
Dışa aktar, "pytest komutunu kopyala" seçin ve terminale yapıştırın. Windows PowerShell'de değişkeni ayrı yazın:

```bash
$env:ASL_STATION = "stations/sim.toml"
pytest
```
:::

## Açık Bench'te düğmeler

Bench açıkken (Open Bench ya da Bench → Etkileşimli) şu düğmeler gerçek Bench'e komut gönderir:

| Düğme | Ne yapar |
|---|---|
| Kanal / adaptör kartı, sağ panelde Connected / Disconnected | O kanalın adaptörünü kapatır ya da yeniden açar. Aynı adaptördeki bütün kanallar birlikte gider. O kanallardaki periyodikler durur ve bağlanınca yeniden başlar. Kopukken `LinkOk` ve RX timeout kuralı susar. `traffic.csv`'ye `ADAPTER_DOWN` / `ADAPTER_UP` satırı yazılır. |
| PS kartında ON / OFF | `power.on()` / `power.off()` (PSU yoksa operatöre sorulur) |
| Node aç / kapat, senaryo | `node.close()` / yeniden bağlama; senaryo node sınıfında `scenario` özelliği varsa değişir |
| Servisler: CommLogger, ErrorLog, MonitorService | Kapatınca o dosyaya (traffic.csv, errors.log, spec.csv) yazmayı bırakır; `SERVICE_OFF` / `SERVICE_ON` satırı yazılır |

Koşu sürerken bu düğmeler kilitlidir. DUT ya da güç kaynağı istasyonda yoksa kartları görünmez; eklemek için Ekle menüsü ya da İstasyon dosyasında sağ tık.

## Ekran ayrıntıları

- **Tests & Steps → Python kodu:** renkli ve yalnızca seçili testin satırları. "Tüm dosya" düğmesi bütün dosyayı gösterir. **Run** seçili testi hemen koşar, **Run all** bütün testleri.
- **Trace & Messages:** sağ panelde iki sekme var. **Ayrıntı** tıkladığınız paketin alanlarını, **Gönder** etkileşimli Bench'in gönderim listesini gösterir.
- **Etkileşimli Bench:** her mesajın altında son gönderimin sonucu yazar: `✓ gönderildi <saat>` ya da `✗ gönderilemedi` (neden bildirimde ve Komut geçmişinde).
- **Üst şerit:** kapalıyken yalnızca `station=` yazar. Ok düğmesi variant, DEV, PSU ve donanım sahibini açar; raptiye bunları hep açık tutar. DUT, PSU ya da variant istasyonda yoksa görünmez.
- **Report:** "Rapor oluştur" seçili koşu için `asl-report` çalıştırır (report.html, doors/*.csv, python-docx kuruluysa test_report.docx). Rapor varsa "Raporu aç" yeni sekmede açar.
- **İstasyon dosyası:** her bölüm başlığına tıklayınca açılır / kapanır. Bölüm başlığında sağ tık ekleme menüsünü açar (arayüz, adaptör, güç kaynağı, node, DUT).

## Sağ paneldeki ayarlar ve kurallar (23 Aralık gece)

Arayüzde artık yalnızca gösteren ya da hiçbir şey yapmayan bir düğme yok. Karşılığı olmayan alanlar canlı projede gösterilmiyor.

| Nerede | Ne yapar |
|---|---|
| Bench, sağ panel, kanal | `[interfaces]` içindeki satırı (via, protocol, interface, config ...) ve o via'nın `[<via>]` bölümünü (ör. `manual`, `poll_interval`) düzenler. |
| Bench, sağ panel, güç kaynağı | `[power]` (type, host, switch ...) ve `[power.output.1]` (voltage, current, ovp). |
| Bench, sağ panel, DUT | `[dut] class`. Altında açık Bench'te DUT'un `go_<DURUM>` istekleri düğme olarak durur. |
| Bench, sağ panel, node | `[nodes]` tablosu: ad = "modül:Sınıf". Satırı silmek node'u kaldırır. |
| Bench, sağ panel, istasyon | Kanalların kullandığı her via için `[<via>]` bölümü. |
| Rules, askıya al / allow | Açık Bench'te kuralı kapatır ya da yalnızca uyarı yapar; Bench kapanınca kalkar. traffic.csv'ye RULE_SUSPENDED / RULE_ALLOWED satırı yazılır. |
| İçe aktar, istasyon dosyası | Dosyayı kontrol eder ve `stations/<ad>.toml` olarak yazar. Var olan dosyanın üstüne yazmaz. |

Alanları değiştirince **Kaydet** düğmesi çıkar. Kayıt istasyon dosyası düzenleyicisinin yolundan geçer: önce koşunun kontrolü, sorun varsa dosya yazılmaz (istenirse "Yine de kaydet"), eski dosya `stations/.backup` altına kopyalanır. Bench açıkken ya da koşu sürerken dosya kilitlidir; Bench'i kapatıp kaydedin, yeni ayarlar Bench bir sonraki açılışta geçerli olur.

İstasyonda DUT, güç kaynağı ya da node yoksa Bench'in kartlarında, şemasında ve sağ panelinde görünmez. Variant yoksa variant seçimi ve Signals kartı da görünmez. Güç kaynağı yoksa "Operatör" kartı çıkar: aç / kapa operatöre sorulur.

Demo veriye özgü olup canlı projede gösterilmeyenler: Bench etiketi ve açıklaması, splitter, adaptör filtresi, Reset kartı, DUT'un heartbeat / boot süresi alanları (bunlar DUT sınıfının kodunda), bozuk paket gönderme (kodda `msg.inject(Fault...)`), geçmiş rapor ve trafik kaydını içe aktarma (koşular Report ve Trace'te seçilir).

## Adaptör filtresi, yeni node ve yeni variant

- **Adaptör filtresi:** Bench açıkken kanala tıkla, sağ paneldeki "Adaptör filtresi"nden NONE / INCLUSIVE /
  EXCLUSIVE seç; gruplar VEYA, bir grubun `[bayt] == değer` koşulları VE. "Adaptöre yaz" filtreyi adaptöre yazar
  (Trace'te `FILTER_SET`), NONE temizler (`FILTER_CLEAR`). Bench kapanana kadar geçerli; Bench içindeki bir test
  değiştirirse test sonunda geri alınır. Yalnızca HttpCom ve sim filtre destekler. Testte aynı iş:
  `bench.adapters.set_filter(kanal, [[(0, 0x34)]])` ya da `add_filter(mesaj)`.
- **Yeni node:** Ekle → Node → "yeni sınıf": ad ve sınıf adı (MotorNode). Header modülünün yanına boş bir Node
  şablonu (`messages`, `on_open`, `on_reset`, `@on` örneği) yazılır ve istasyonun `[nodes]`'ına eklenir.
- **Yeni DUT:** Ekle → DUT → "Yeni DUT sınıfı yaz" boş bir Dut şablonu yazar ve `[dut] class`'a koyar.
- **Yeni variant:** İstasyon sağ paneli → "Yeni variant (şablon)". "Kendi mesajları": VARIANTS tablosuna
  `"C": Variant(signals=..., values={...})` satırı (değerler ilk variant'tan kopyalanır) ve `variant_c/` paketi
  (boş `SignalsC.build()`, ortak adlar `None` olarak listelenir; `messages.py`). "Başka bir variant gibi":
  `Variant(base="A", values={})`. Önce fark gösterilir, sonra yazılır; tablo dosyası yedeklenir. Projede variant
  yoksa `variants.py` ve `[tool.asl] variants` satırı da yazılır. Variant'ı seçmek için istasyona `variant = "C"`.
  Şablondaki gruplar doldurulana kadar o variant'ta bu gruplara dokunan testler hata verir.

## Mesaj ekleme ve düzenleme

Bench → Mesajlar. "Yeni mesaj": sınıf adı, aile (header'dan), modül dosyası, açıklama ve alanlar (tip: `c_uint16`,
`c_uint8 * 4` ya da modülde import edilmiş bir tip, ör. `CRC16`). İstersen bir nesne de yazılır
(`TEMP = temp_msg(0x0001, 0x0002, 0x0004)`, `instances.py`'ye; değerleri yaz, modülde tanımlı olmayan ad kabul edilmez).
Sınıfa tıkla → "Düzenle" (ya da sağ tık): alan ekle, sil, adını / tipini değiştir, sırala. Yalnızca gövdesi docstring
ve düz `_fields_` listesi olan sınıflar düzenlenir; kendi kodu olanlar (`_defaults`, metot, değişken boy) salt okunur
kalır ve nedeni yazılır. "Önizle" farkı ve kaldırılan / adı değişen alanı kullanan satırları (dosya:satır) gösterir;
bu satırlar değiştirilmez. "Yaz" eski dosyayı `<logs>/.source-backup`'a kopyalar; önizlemeden sonra dosya
değiştiyse yazmaz. Bench açıkken yazmak kilitli.

## Sorun giderme

| Gördüğünüz | Nedeni ve çözümü |
|---|---|
| Sağ üstte Canlı yazmıyor, demo veri var | Sayfa sunucuya ulaşamıyor. `asl-ui` penceresinin açık olduğuna bakın, sayfayı yenileyin. |
| Test ağacı boş | Testler toplanamadı. Terminalde `pytest --collect-only` ile hatayı görün. |
| Yeni test görünmüyor | Dosya, Projeyi yeniden oku. |
| Koşu yanlış istasyonla başladı | Fixture `ASL_STATION` okumuyor. [Bağlama](#proje/var-olan-projeyi-acma-ve-baglama) bölümündeki örneği kullanın. |
| Kaydet kapalı | Koşu ya da Bench sürüyor. Bitirin ya da kapatın. |
| Bench açılmıyor | Başka bir koşu donanımı kullanıyor ya da istasyon hatalı. Bench, Kontrol et ile hatayı görün. |
| Kaydederken tomlkit hatası | Ortama kurun: `pip install tomlkit`. |
| Kod değişikliği Bench'e yansımadı | Mesaj, kanal ve node modülleri Bench açılırken okunur. Kapatıp açın. |
| Bir koşu birden çok klasör yazdı | Aynı koşuda pytest `bench` fixture'ı ile `BenchTestCase` sınıfları birlikte var; her biri kendi Bench'ini açar. Ayrı koşturun. |
