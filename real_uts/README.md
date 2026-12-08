# Gerçek UTS adaptörü - Devir notu (yerel AI için)

Bu klasör (`real_uts/`) gerçek UTS işine ait her şeyi tutar:

| Dosya | Ne | Kim yazar |
|---|---|---|
| `README.md` | Bu not | hazır |
| `settings.py` | Yerel istasyon: wrapper'ın kurulumu, kullanılan interface'ler, loopback çiftleri, yük limitleri | **yerel AI doldurur** |
| `conftest.py` | Test mesajı (`Probe`), `adapter` ve `comm` fixture'ları | hazır, değiştirme |
| `test_real_uts.py` | Gerçek UTS testleri (kabul kriteri) | hazır, değiştirme |

Testler hazır: adaptör yazılıp `settings.py` doldurulunca `python -m pytest -q -s real_uts` ile koşulur. Testleri
koşmak ve sonuçları kontrol etmek de bu işin parçası (bölüm 5). Hepsi geçince iş bitmiş sayılır. `pytest.ini` yalnızca `tests/`'i topladığı için varsayılan koşu (`python -m pytest -q`) bu klasörü
almaz; UTS olmayan ortam etkilenmez.

Bu not, gerçek UTS servisiyle konuşan adaptörün **ayrı bir oturumda, yerel bir AI tarafından** yazılması için
hazırlandı. Branch: `v2.2-adapter-bench-dev` (önce `v2.2-adapter`'dı). Çekirdek tamam ve testli; yazılacak olan, eldeki `ApiWrapper` modülünün
**sunduğu her şeyi** (mesaj gönderme / alma, config, filtre ve wrapper'da olan diğer UTS işlemleri) `UtsAdapter`
üzerinden kullanılabilir yapan **bir alt sınıf**: `RealUtsAdapter`. Yalnızca `get` / `post` yazıp bırakılmaz.

---

## Güncel durum (2026-12-08): `RealUtsAdapter` yazıldı

Kullanıcı `ApiWrapper`'ın metotlarını verdi; adaptör branch `v2.2-adapter-bench-dev`'de yazıldı:
`asl_testing/adapter/uts/real.py`, testleri `tests/test_real_adapter.py` (wrapper yerine geçen bir sınıfla).
Bu notun 1–4 ve 6. bölümleri artık **yazılacak iş değil, kontrol edilecek iş**:

| `UtsAdapter` isteği | `ApiWrapper` |
|---|---|
| (her istekten önce, değiştiyse) | `set_protocol_type(path)` — `path`: `ethernet`, `serials`, `mil1553` |
| `post(path, interface, body)` | `post(interfaceNo, RequestBody)` |
| `get(path, interface)` | `get_messages(interface)` |
| `delete_messages(path, interface)` | `delete_message(interfaceNo)` — 200 "Messages deleted", 404 geçersiz interface, 503 eINIT |
| `read_config(path, interface)` | `get_config(interfaceno)` (cevaptan `statusInfo` atılır) |
| `write_config(path, interface, settings)` | `post_configure_post_message(interfaceNo, RequestBody)` |
| `read_filter(path, interface)` | `get_filter(interfaceNo)` → `{"type", "filter": [[{filterBytePos, filterValue}]]}` |
| `write_filter(path, interface, kind, groups)` | `post_configure_filter_message(interfaceNo, RequestBody)` |

Hepsi `(resStatusCode, resHeader, resJson)` döndürür; adaptör `self.answer(status, json)` ile okur, wrapper'ın
istisnası `AdapterError` olur (`__cause__` orijinal).

**Yerel AI'nın işi:**
1. Metot adlarını gerçek wrapper ile karşılaştır (yazım, büyük/küçük harf: ör. `post` mu `Post` mu,
   `post_configure_filter_message` tam adı). Farklıysa yalnızca `real.py`'deki çağrıyı düzelt.
2. `set_protocol_type`'ın beklediği değerleri doğrula (`ethernet` / `serials` / `mil1553` mi, başka mı).
3. Cevap biçimlerini doğrula: `get_messages` `{"messages", "isBufferOverflow"}`, `post` `{"timestamp"}`,
   `get_config` ayar sözlüğü, `get_filter` yukarıdaki biçim. Fark varsa çeviriyi `real.py`'de yap.
4. `settings.py`'yi doldur, `python -m pytest -q -s real_uts` koş (bölüm 5), raporla (bölüm 7, 8).
5. Wrapper'ın listedekiler dışındaki metotları (kullanıcı ayrıca gönderecek) bölüm 6'daki kurala göre eklenir.

**Tek wrapper:** istasyonda tek bir wrapper nesnesi var (`scriptObject.apiWrapper` gibi), adaptöre o verilir.
Protokol bu nesnenin içinde bir durum olduğu için `set_protocol_type` ve istek tek bir kilit altında yapılır: bir
okuma thread'i diğerinin isteğinin altında protokolü değiştiremez. Protokol yalnızca değiştiğinde yeniden seçilir.
Bugün yalnızca Ethernet kullanıldığı için kilit istekleri sadece sıraya koyar.

**Riskler (rapora ölçümle yaz):**
- Seri ve Ethernet birlikte okunursa bütün istekler aynı sıraya girer ve protokol her geçişte yeniden seçilir;
  GET aralığı uzar. Bölüm 5'teki GET sürelerinde bunu ölç.
- **Timeout yok:** wrapper'ın isteklerinde süre sınırı yok; adaptörün `timeout`'u uygulanamaz. Cevap vermeyen bir
  istek okuma thread'ini ve kilit yüzünden diğer bütün istekleri (gönderim dahil) durdurur. Bölüm 5'teki
  "ulaşılamayan UTS" testi bu yüzden takılabilir; takılırsa testi değiştirme, durumu rapora yaz.

---

## 0. Önce oku (tahmin etme)

| Dosya | Neden |
|---|---|
| `asl_testing/adapter/uts/adapter.py` | `UtsAdapter`: ne hazır, ne yazılacak (`post`, `get`, `read_*` / `write_*`) |
| `asl_testing/adapter/uts/protocols.py` | UTS gövde ve cevap biçimleri; yol adları; zaman birimi |
| `asl_testing/adapter/uts/fake.py` | Aynı sözleşmenin bellekteki örneği: cevaplar hangi biçimde dönmeli |
| `asl_testing/adapter/base.py` | `AdapterError`, `Polled`, `Received` |
| `tests/test_uts_reading.py`, `tests/test_protocol.py`, `tests/test_mil1553.py` | Adaptörün beklenen davranışı |
| `real_uts/settings.py`, `real_uts/conftest.py`, `real_uts/test_real_uts.py` | Doldurulacak ayarlar ve hazır kabul testleri |
| `docs/DESIGN.md` → "Adaptör", "Protokol tanımları", "UTS yönetimi", "Tasarım 7" | Kararlar ve gerekçeler |
| Kullanıcının `ApiWrapper` modülü | HTTP isteğini gerçekte yapan mevcut kod (repoda yok, kullanıcı verir) |

Belirsiz bir şey varsa (URL, alan adı, hata biçimi) **tahmin etme**: listeye yaz, kullanıcıya sor.

---

## 1. Hedef

```python
class RealUtsAdapter(UtsAdapter):
    def __init__(self, wrapper, *, channels, manual=False, poll_interval=0.005,
                 time_unit=1e-6, timeout=None, log=None):
        super().__init__(time_unit, timeout, log, channels=channels, manual=manual, poll_interval=poll_interval)
        self.wrapper = wrapper                       # ApiWrapper örneği (dışarıdan verilir, import edilmez)

    # mesaj akışı (zorunlu)
    def post(self, path, interface, body, timeout) -> dict: ...
    def get(self, path, interface, timeout) -> dict: ...
    def delete_messages(self, path, interface, timeout) -> dict: ...   # open() bununla tamponu boşaltır
    # config ve filtre (wrapper destekliyorsa hepsi)
    def read_config(self, path, interface) -> dict: ...
    def write_config(self, path, interface, settings) -> None: ...
    def read_filter(self, path, interface) -> tuple[str, FilterGroups]: ...
    def write_filter(self, path, interface, kind, groups) -> None: ...
    # wrapper'ın sunduğu diğer UTS işlemleri (bölüm 6)
```

Kullanım:

```python
from asl_testing.adapter.uts.real import RealUtsAdapter
from my_tools.api_wrapper import ApiWrapper          # kullanıcının modülü; adaptör bunu import etmez

uts  = RealUtsAdapter(ApiWrapper(...), channels=MyChannels)
comm = Comm(uts, [ProjectBase])
comm.open()                         # adaptörü açar: kanal kontrolü, eski paketleri atma, okuma thread'leri
comm.adapter.set_config(MyChannels.CONTROL, baudRate=115200)
comm.adapter.add_filter(status)
```

**Yer:** `asl_testing/adapter/uts/real.py`. Adaptör `ApiWrapper`'ı **import etmez**; hazır bir nesne olarak
constructor'da alır (duck typing). Böylece kütüphane kullanıcının modülüne bağımlı olmaz. Wrapper'ın metot adlarına
yalnızca bu dosya bağlıdır. `asl_testing/adapter/uts/__init__.py` ve `asl_testing/__init__.py`'ye `RealUtsAdapter`
dışa aktarımı eklenebilir. Bench yapısı sonraki adım; bu işte yok.

**İlk iş:** `ApiWrapper`'ın bütün public metotlarını listele ve her birini bölüm 2 / 6'daki bir adaptör metoduna eşle
(tablo halinde, rapora koy). Eşlenemeyenleri de yaz.

## 2. Mesaj akışı: `post` ve `get` (zorunlu)

### `post(path, interface, body, timeout) -> dict`

- İstek: `POST /{path}/{interface}/messages`, JSON gövde `body` (protokol tanımı hazırlar, olduğu gibi gönder).
- `path`: `"ethernet"`, `"serials"` (RS422), `"mil1553"`. Gövde örnekleri:
  - Ethernet / RS422: `{"message": [b0, b1, ...]}`
  - 1553: `{"message": [rt, subnet, word_count, word, ...]}`
- Dönüş: cevap gövdesi (dict), `self.answer(status, body)` üzerinden:

```python
def post(self, path, interface, body, timeout):
    try:
        status, answer = self.wrapper.<post çağrısı>(path, interface, body, timeout=timeout)
    except <zaman aşımı / bağlantı hataları> as error:
        raise AdapterError(f"UTS POST {path}/{interface}: {error}") from error
    return self.answer(status, answer)
```

- Beklenen başarılı cevap: `{"statusInfo": {"status": "OK", "code": 200, "message": "..."}, "timestamp": t}`
  (`t` mikrosaniye; çekirdek `sent_time` ile okur).

### `get(path, interface, timeout) -> dict`

- İstek: `GET /{path}/{interface}/messages`. UTS bu interface'in tamponunu döndürür ve **boşaltır**.
- Beklenen cevap: `{"statusInfo": {...}, "messages": [{"message": [...], "timestamp": t}, ...], "isBufferOverflow": false}`.
- Aynı kalıp: `self.answer(status, answer)`; zaman aşımı / bağlantı hatası → `AdapterError`.

### `delete_messages(path, interface, timeout) -> dict`

- UTS'nin tampon temizleme isteği; `open()` içindeki `flush` her kanal için bunu bir kez çağırır (eski paketler
  okunmadan atılır).
- Wrapper: `delete_message(interfaceNo)` → `(resStatusCode, resHeader, resJson)`. Başarı: 200, `"Messages deleted"`.
  Hata: 404 geçersiz interface no, 503 UTS INIT (eINIT) modunda.
- Aynı kalıp: `self.answer(status, answer)` (404 / 503 → `AdapterError`, `open()` durur); zaman aşımı / bağlantı
  hatası → `AdapterError`.
- **Tamponlar protokol başına ayrı** (kullanıcı): aynı numaralı seri ve Ethernet interface'lerinin tamponları
  farklıdır. Bu yüzden silme `path`'e göre doğru protokolün tamponuna gitmeli; yalnızca interface no ile başka
  protokolün tamponunu silmek hata. Wrapper'da protokolün nasıl seçildiğini (protokol başına ayrı metot, parametre,
  ayrı wrapper nesnesi) kodundan bul ve `path` → o çağrı eşlemesini burada yap; bulamazsan sor, tahmin etme.

```python
def delete_messages(self, path, interface, timeout):
    try:
        status, _header, answer = self.wrapper.delete_message(interface)   # path'in protokolü için (yukarıya bak)
    except <zaman aşımı / bağlantı hataları> as error:
        raise AdapterError(f"UTS DELETE {path}/{interface}: {error}") from error
    return self.answer(status, answer)
```

### Kurallar

- `timeout` saniyedir; süre içinde cevap yoksa `AdapterError`. **Tekrar deneme yok** (çekirdek karar verir).
- 200 olmayan cevap: `self.answer` zaten `AdapterError(status, code)` yapar; kendi hata sınıfını üretme.
- `ApiWrapper` JSON'u farklı bir biçimde veriyorsa (ör. string, farklı anahtar adları) dönüşümü **burada** yap:
  `post` / `get`'in dönüşü yukarıdaki biçimde olmalı. Protokol tanımlarını değiştirme; fark varsa bölüm 7'ye yaz.

---

## 3. Yazılmayacaklar (base hazır)

- `send`, `receive`, `open`, `close`, `flush`, `reads`, `_poll`: **override etme.**
- `get_config`, `set_config`, `get_filter`, `set_filter`, `clear_filter`, `add_filter`, `remove_filter`: **override
  etme.** Bunlar kanal / mesajı `(path, interface)`'e çevirip ham istekleri (`read_*` / `write_*`) çağırır; loglar.
- Thread açma, okuma döngüsü, kuyruk: yok. Okuma thread'lerini (`UtsRead-<kanal>`) base açar.
- POST kilidi: base `send` interface başına bir POST'u zaten sıraya koyar. Ek kilit koyma.
- Çekirdekte değişiklik yok: `asl_testing/` altında yalnızca yeni `adapter/uts/real.py` ve dışa aktarım satırları.
  Bir şey eksikse çekirdeği değiştirme, bölüm 7'ye not düş.

---

## 4. Thread ve performans

- `get` **aynı anda birden fazla thread'den** çağrılır (kanal başına bir okuma thread'i, her biri ~5 ms'de bir).
  `post` da test thread'inden ve `Tx-<kanal>` thread'lerinden, farklı interface'ler için aynı anda gelebilir.
- `ApiWrapper` thread-safe değilse (ör. paylaşılan tek `requests.Session`): thread başına oturum kullan
  (`threading.local()`), ya da wrapper'ın güvenli olduğunu kodundan doğrula ve notu bölüm 7'ye yaz. Global bir kilit
  **koyma**: bütün kanalları tek sıraya sokar, okuma gecikir.
- Bağlantıyı yeniden kullan (keep-alive). Her istek için yeni TCP bağlantısı 5 ms aralıkla sürdürülemez.
- Her istek için INFO log yazma (saniyede yüzlerce istek). Gerekirse DEBUG.

---

## 5. Testler (hazır: `real_uts/test_real_uts.py`)

Testleri **yazma, değiştirme**; yalnızca `real_uts/settings.py`'yi doldur:

| Ayar | Ne |
|---|---|
| `make_wrapper()` | Yerel UTS'e bağlı `ApiWrapper` örneği (adres ortam değişkeninden, koda gömülmez) |
| `make_unreachable_wrapper()` | Cevap vermeyen bir adres / port'a bağlı wrapper (bağlantı hatası testi) |
| `RealChannels` | Testlerin kullandığı UTS interface'leri (INI'de olmalı) |
| `LOOPBACKS` | `(gönderilen, alınan)` çiftleri: kablo ya da UTS loopback'i. Hangi interface'lerin bağlı olduğunu kendin bul (INI, wrapper, deneme gönderimi) |
| `MISSING` | UTS'te olmayan bir interface |
| `CONFIG` | Yazılıp geri alınabilecek güvenli bir ayar; yoksa `None` (test atlanır) |
| `LOAD_RATES`, `LOAD_SECONDS`, `POLL_INTERVAL`, `WAIT` | Yük testi ve bekleme süreleri |

Testlerin sınadığı:

1. **Gönderim:** `comm.send` True; `MessageSent.timestamp` dolu, saniye cinsinden ve artan.
2. **Loopback** (her çift): giden baytlar aynen geri geliyor; ilk cevabın süresi yazdırılır.
3. **Olmayan interface:** gönderim False + `LinkError`; `receive` `AdapterError` (`status` / `code` yazdırılır).
4. **Ulaşılamayan UTS:** `comm.open()` `AdapterError` verir; orijinal hata `__cause__`'da (`raise ... from error`).
5. **Açılış:** açılıştan önce tampona düşen paket `delete_message` ile silinir (`receive buffer cleared` logu) ve işlenmez.
6. **Config:** `set_config` sonra `get_config` aynı değeri okur; test sonunda eski değer geri yazılır.
7. **Filtre:** `set_filter([[(0, 0x5A)]])` sonrası yalnızca o paket gelir; `get_filter` aynı grubu döndürür;
   `clear_filter` sonrası `"NONE"`; test sonunda eski filtre geri yazılır.
8. **Yük** (`LOAD_RATES`, ilk çift): kayıp, sıra bozulması, `RxOverflow`, `LinkError` yok; GET süreleri (ortalama,
   p95, en büyük) yazdırılır.
9. **Eşzamanlılık:** bütün çiftler aynı anda gönderirken hepsi eksiksiz gelir, `LinkError` yok.

**Koşma ve sonuçların kontrolü senin işin** (kullanıcı koşmaz):

1. `python -m pytest -q -s real_uts` koş; çıktıyı oku.
2. Geçmeyen her test için sebebi bul: adaptör mü, `settings.py` mi (yanlış interface, loopback yok), UTS davranışı mı.
   - Adaptör ya da ayar hatasıysa düzelt ve yalnızca geçmeyen testi yeniden koş (`-k <ad>`); hepsi geçince bir kez
     tümünü koş.
   - UTS davranışıysa (ör. 1000 Hz'de UTS tamponu taşıyor, eşzamanlı istek reddediliyor) adaptörde geçici çözüm
     uydurma; ölçümü ve sebebi rapora yaz.
   - Testi değiştirme, atlatma, süreleri gevşetme. `settings.py`'deki değerler (`WAIT`, `LOAD_RATES`) yerel istasyonun
     gerçeğine göre ayarlanabilir; değiştirdiysen nedenini rapora yaz.
3. Ölçüm satırlarını (`-s` çıktısı) değerlendir: ilk cevap süresi, GET süreleri (ortalama / p95 / en büyük), yük
   testindeki kayıp ve overflow. 5 ms okuma aralığına göre yeterli mi, yorumla.
4. `python -m pytest -q`: mevcut 158 test de geçmeli.

Takıldığın ve ancak kullanıcının cevaplayabileceği bir şey olursa (ör. hiç loopback yok, UTS'e erişim yok), işi
durdurma: o testi raporda "koşulamadı" diye işaretle, sebebini yaz, diğerleriyle devam et.

---

## 6. Config, filtre ve diğer UTS işlemleri

Wrapper'ın desteklediği her şey yazılır. Base'deki ham istekler (şu an `NotImplementedError`):

| Metot | Ne yapar | Test API'si (base, hazır) |
|---|---|---|
| `read_config(path, interface) -> dict` | Interface ayarlarını okur | `comm.adapter.get_config(kanal ya da mesaj)` |
| `write_config(path, interface, settings)` | Ayar yazar | `comm.adapter.set_config(hedef, **ayarlar)` |
| `read_filter(path, interface) -> (kind, groups)` | Filtreyi okur; `kind`: `"INCLUSIVE"` / `"NONE"`; `groups`: `[[(bayt_konumu, değer), ...], ...]` | `get_filter(hedef)` |
| `write_filter(path, interface, kind, groups)` | Filtreyi yazar | `set_filter`, `clear_filter`, `add_filter(msg)`, `remove_filter(msg)` |

- Filtre gövdesi (master'daki biçim, wrapper başka diyorsa o geçerli):
  `{"type": kind, "filter": [[{"filterBytePos": p, "filterValue": v}, ...], ...]}`. `groups` ile bu biçim arasındaki
  dönüşüm `read_filter` / `write_filter` içinde yapılır.
- Config ayar adları (`baudRate` gibi) wrapper / UTS'in kullandığı adlarla aynen geçirilir; çeviri tablosu icat etme.
- Hepsi `self.answer(status, body)` ve `AdapterError` kurallarına uyar (bölüm 2).

**Wrapper'da olup base'de karşılığı olmayan işlemler** (ör. interface listesi, UTS sürümü / durumu, tampon temizleme,
1553 RT etkinleştirme): `RealUtsAdapter`'a public metot olarak eklenir.
- Ad: ne yaptığını söyleyen, snake_case (`interfaces()`, `version()`, `clear_buffer(target)`).
- Hedef alan işlemler base'deki gibi kanal ya da mesaj alır; `(path, interface)`'e `self._interface(target)` çevirir.
- Her çağrı INFO loglanır (config / filtre gibi). Dönüş Python tipi olur (dict / list / str), ham HTTP cevabı değil.
- Her biri için en az bir test: `real_uts/test_real_uts_extra.py` (bölüm 5).

**INI kapsam dışı:** interface sayısı / türü, 1553 periyodik tablosu gibi UTS'in açılışta INI'den okuduğu ayarlar bu
adaptörde yazılmaz (DESIGN.md "Ertelenen: INI ve config yönetimi"). Wrapper INI okuyabiliyorsa yalnızca **okuma**
metodu eklenebilir (`read_ini()`), yazma yok.

## 7. Gerçek UTS'te ölçülecek ve doğrulanacaklar (rapora yaz)

1. Ethernet ve 1553 cevapları seri port ile aynı biçimde mi (belgelenmiş olan seri)?
2. `timestamp` mikrosaniye mi (`time_unit=1e-6`)?
3. Aynı anda gelen istekler (farklı interface'lere GET + POST) kabul ediliyor mu, sıraya mı giriyor?
4. Hata cevabının biçimi: `statusInfo` her hata kodunda var mı?
5. Bir GET'in ortalama süresi (5 ms okuma aralığına göre).
6. 1553 periyodik olmayan RX için etkinleştirme POST'u gerekiyor mu (DESIGN.md tasarım 4)?

---

## 8. Teslim

- `asl_testing/adapter/uts/real.py`: `RealUtsAdapter` (mesaj akışı, config, filtre, wrapper'ın diğer işlemleri)
- `real_uts/settings.py`: yerel istasyona göre doldurulmuş
- `real_uts/test_real_uts_extra.py`: ek işlemlerin testleri (varsa)
- `python -m pytest -q -s real_uts` son çıktısı: hepsi geçmeli; geçmeyen ya da koşulamayan varsa sebebiyle
- Kısa rapor:
  - `ApiWrapper` metotları → adaptör metotları eşleme tablosu; eşlenemeyenler
  - `ApiWrapper` ile beklenen UTS biçimi arasındaki farklar ve nerede çevrildikleri
  - thread-safety notu
  - ölçümlerin değerlendirmesi (bölüm 5, adım 3) ve bölüm 7'nin cevapları
  - geçmeyen / koşulamayan test varsa sebebi; `settings.py`'de değiştirilen değerler; emin olunmayan her şey
- `asl_testing/` altında başka değişiklik yok; `test_real_uts.py` ve `conftest.py` değişmedi.
