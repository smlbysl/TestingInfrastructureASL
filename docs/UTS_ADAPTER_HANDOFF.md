# Gerçek UTS adaptörü - Devir notu (yerel AI için)

Bu not, gerçek UTS servisiyle konuşan adaptörün **ayrı bir oturumda, yerel bir AI tarafından** yazılması için
hazırlandı. Branch: `v2.2-adapter`. Çekirdek tamam ve testli; yazılacak olan, eldeki `ApiWrapper` modülünün
**sunduğu her şeyi** (mesaj gönderme / alma, config, filtre ve wrapper'da olan diğer UTS işlemleri) `UtsAdapter`
üzerinden kullanılabilir yapan **bir alt sınıf**: `RealUtsAdapter`. Yalnızca `get` / `post` yazıp bırakılmaz.

---

## 0. Önce oku (tahmin etme)

| Dosya | Neden |
|---|---|
| `asl_testing/adapter/uts/adapter.py` | `UtsAdapter`: ne hazır, ne yazılacak (`post`, `get`, `read_*` / `write_*`) |
| `asl_testing/adapter/uts/protocols.py` | UTS gövde ve cevap biçimleri; yol adları; zaman birimi |
| `asl_testing/adapter/uts/fake.py` | Aynı sözleşmenin bellekteki örneği: cevaplar hangi biçimde dönmeli |
| `asl_testing/adapter/base.py` | `AdapterError`, `Polled`, `Received` |
| `tests/test_uts_reading.py`, `tests/test_protocol.py`, `tests/test_mil1553.py` | Adaptörün beklenen davranışı |
| `tests/base.py`, `tests/conftest.py` | Test yardımcıları, fixture'lar |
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

## 5. Testler (gerçek UTS ve gerçek wrapper ile)

Yerel ortamda `ApiWrapper` ve UTS servisi çalışıyor; testler doğrudan onlarla yazılır, sahte wrapper gerekmez.
Mevcut testler (158) `FakeUtsAdapter` ve onun `inject()` ile oynanan sahte cihazına dayanır; gerçek adaptör için
hazır bir test **yok**. Bu yüzden gerçek UTS testleri yeni bir dosyaya yazılır: `tests/test_real_uts.py`. İşaret
(marker) ya da atlama koşulu gerekmez; dosya doğrudan çalıştırılır.

Kurulum: UTS adresi ve kullanılacak interface'ler ortam değişkeninden ya da test başındaki sabitlerden; IP koda
gömülmez. Mümkünse **loopback** (aynı UTS'te bir interface'ten gönderip diğerinden almak, ya da kablo ile geri
döngü): böylece cihaz olmadan uçtan uca sınanır. Loopback düzeni yoksa kullanıcıya sor.

1. POST: `comm.send` True döner; `MessageSent.timestamp` dolu ve saniye cinsinden makul (UTS saatine yakın).
2. GET / loopback: gönderilen paket diğer interface'ten `comm.wait_new` ile geliyor, baytlar aynı.
3. Hata: var olmayan bir interface'e istek → `AdapterError` (`status`, `code` dolu); `comm.send` False, `LinkError`.
4. Zaman aşımı / bağlantı hatası: yanlış port ya da adresle wrapper → `AdapterError`, `__cause__` orijinal hata;
   `comm.open()` bu durumda hata verir.
5. Config / filtre: `set_config` sonra `get_config` aynı değeri okuyor; `add_filter(msg)` sonrası `get_filter` grubu
   içeriyor ve loopback'te yalnızca o mesaj geliyor; `clear_filter` sonrası `"NONE"`. Test sonunda config ve filtre
   eski haline getirilir. Bölüm 6'daki ek işlemlerin her biri en az bir kez çağrılır.
6. Açılış: `comm.open()` öncesi tamponda kalan paketler atılıyor (log: `old packets dropped`).
7. Yük: loopback'te 200 Hz ve 1000 Hz periyodik gönderim birkaç saniye; kayıp, `RxOverflow` ve GET süresi ölçülür
   (kayıt rapora).
8. Eşzamanlılık: birkaç kanal aynı anda okunurken ve gönderilirken hata yok.

Çalıştır:
- `python -m pytest -q tests/test_real_uts.py`: gerçek UTS ile.
- `python -m pytest -q`: mevcut 158 test de değişmeden geçmeli (gerçek UTS testleri de bu koşuya dahil olur).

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
- Her biri için en az bir test (gerçek UTS ile, bölüm 5).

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
- `tests/test_real_uts.py`: bölüm 5'teki testler (gerçek UTS ile)
- Kısa rapor:
  - `ApiWrapper` metotları → adaptör metotları eşleme tablosu; eşlenemeyenler
  - `ApiWrapper` ile beklenen UTS biçimi arasındaki farklar ve nerede çevrildikleri
  - thread-safety notu
  - bölüm 7'nin cevaplananları; yazılmayan ya da emin olunmayan her şey
- `asl_testing/` altında başka değişiklik yok.
