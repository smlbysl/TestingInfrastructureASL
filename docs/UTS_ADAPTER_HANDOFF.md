# Gerçek UTS adaptörü - Devir notu (yerel AI için)

Bu not, gerçek UTS servisiyle konuşan adaptörün **ayrı bir oturumda, yerel bir AI tarafından** yazılması için
hazırlandı. Branch: `v2.2-adapter`. Çekirdek tamam ve testli; yazılacak olan tek şey, UTS'in HTTP isteklerini eldeki
`ApiWrapper` modülüyle yapan **bir alt sınıf**.

---

## 0. Önce oku (tahmin etme)

| Dosya | Neden |
|---|---|
| `asl_testing/adapter/uts/adapter.py` | `UtsAdapter`: ne hazır, ne yazılacak (`post`, `get`, `read_*` / `write_*`) |
| `asl_testing/adapter/uts/protocols.py` | UTS gövde ve cevap biçimleri; yol adları; zaman birimi |
| `asl_testing/adapter/uts/fake.py` | Aynı sözleşmenin bellekteki örneği: cevaplar hangi biçimde dönmeli |
| `asl_testing/adapter/base.py` | `AdapterError`, `Polled`, `Received` |
| `tests/test_uts_reading.py`, `tests/test_protocol.py`, `tests/test_mil1553.py` | Adaptörün beklenen davranışı |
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
        self.wrapper = wrapper                       # ApiWrapper örneği (dışarıdan verilir)

    def post(self, path, interface, body, timeout) -> dict: ...
    def get(self, path, interface, timeout) -> dict: ...
    # config / filtre: yalnızca UTS'in REST uçları biliniyorsa (bölüm 6)
```

Kullanım (değişmez):

```python
uts  = RealUtsAdapter(ApiWrapper(...), channels=MyChannels)
comm = Comm(uts, [ProjectBase])
comm.open()                 # adaptörü açar: kanal kontrolü, eski paketleri atma, okuma thread'leri
```

**Yer:** adaptör kütüphanenin dışında, kullanıcının tarafında durur, çünkü `ApiWrapper`'a bağlı:
`benches/uts.py` (bench yapısı gelene kadar bu klasör yoksa oluştur). `asl_testing/` içine `ApiWrapper` import'u
**eklenmez**.

---

## 2. Yazılacak iki metot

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
- Thread açma, okuma döngüsü, kuyruk: yok. Okuma thread'lerini (`UtsRead-<kanal>`) base açar.
- POST kilidi: base `send` interface başına bir POST'u zaten sıraya koyar. Ek kilit koyma.
- Çekirdekte (`asl_testing/`) değişiklik: yok. Bir şey eksikse yazma, bölüm 7'ye not düş.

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

## 5. Testler (donanımsız)

`tests/test_real_uts.py` (yeni). Gerçek `ApiWrapper` yerine sahte bir wrapper ver:

1. POST: doğru `path` / `interface` / gövde / timeout ile çağrılıyor; cevaptaki `timestamp` `comm.send` sonrası
   `MessageSent.timestamp`'e saniye olarak geliyor.
2. GET: `messages` öğeleri `Received`'a dönüyor; `isBufferOverflow` → `RxOverflow`.
3. 200 olmayan cevap → `AdapterError` (`status`, `code` dolu); `comm.send` False döner, `LinkError` yayınlanır.
4. Zaman aşımı / bağlantı hatası → `AdapterError`, `__cause__` orijinal hata.
5. Comm ile uçtan uca: `channels=MyChannels`, sahte wrapper'a cihaz paketi koy, `comm.wait_new` paketi görüyor.
6. Eşzamanlılık: birkaç kanal aynı anda okunurken hata yok (sahte wrapper'da küçük `sleep`).

Çalıştır: `python -m pytest -q` (hepsi geçmeli; mevcut 158 test değişmeden).

**Donanımda (kullanıcı yapar):** `tests/settings.make_adapter()` gerçek adaptörü döndürecek şekilde değiştirilir,
`ASL_HARDWARE=1 python -m pytest -q -m hardware`. Loopback testinde logda şunlara bakılır: açılışta atılan eski paket
sayısı, `receive buffer ... overflowed` uyarısı, sayaçta atlama.

---

## 6. Config ve filtre (isteğe bağlı, REST uçları biliniyorsa)

Base'deki ham istekler (varsayılan `NotImplementedError`; mesaj akışı onlarsız çalışır):

| Metot | Ne yapar |
|---|---|
| `read_config(path, interface) -> dict` | Interface ayarları |
| `write_config(path, interface, settings)` | Ayar yazma |
| `read_filter(path, interface) -> (kind, groups)` | `kind`: `"INCLUSIVE"` / `"NONE"`; `groups`: `[[(bayt_konumu, değer), ...], ...]` |
| `write_filter(path, interface, kind, groups)` | Filtre yazma (master'daki biçim: `{"type": kind, "filter": [[{"filterBytePos", "filterValue"}]]}`) |

- Yalnızca UTS'in **REST** ile değişen, çalışırken ayarlanabilen şeyleri kapsar.
- **INI kapsam dışı:** interface sayısı / türü, 1553 periyodik tablosu gibi UTS'in açılışta okuduğu ayarlar bu
  adaptörde yazılmaz (bkz. DESIGN.md "Ertelenen: INI ve config yönetimi").
- Uçlar ve gövdeler belli değilse bu bölümü yazma; `NotImplementedError` kalsın, bölüm 7'ye not düş.

---

## 7. Gerçek UTS'te doğrulanacaklar (kullanıcıya rapor et)

1. Ethernet ve 1553 cevapları seri port ile aynı biçimde mi (belgelenmiş olan seri)?
2. `timestamp` mikrosaniye mi (`time_unit=1e-6`)?
3. Aynı anda gelen istekler (farklı interface'lere GET + POST) kabul ediliyor mu, sıraya mı giriyor?
4. Hata cevabının biçimi: `statusInfo` her hata kodunda var mı?
5. Bir GET'in ortalama süresi (5 ms okuma aralığına göre).
6. 1553 periyodik olmayan RX için etkinleştirme POST'u gerekiyor mu (DESIGN.md tasarım 4)?

---

## 8. Teslim

- `benches/uts.py`: `RealUtsAdapter`
- `tests/test_real_uts.py`: bölüm 5'teki testler (sahte wrapper ile)
- Kısa rapor: `ApiWrapper` ile gerçek UTS arasındaki biçim farkları, thread-safety notu, bölüm 7'nin cevaplananları,
  yazılmayan ya da emin olunmayan her şey.
- `asl_testing/` altında değişiklik yok.
