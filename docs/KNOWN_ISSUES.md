# Bilinen sorunlar

Yazar: İsmail Baysal

Bütün bilinen açıklar tek listede. Her madde: önem, durum, nerede, ne oluyor, önerilen düzeltme.
Ayrıntılı analiz için kaynak belgeler:
- `docs/RX_HISTORY_HANDOFF.md` (B1–B15: thread güvenliği, mesaj geçmişi, TX tutarlılığı)
- `docs/DESIGN.md` → "Açık konular" (tasarım gereği esnek bırakılanlar)

Önem: **Kritik** (veri kaybı / thread ölümü / yanlış veri hatta), **Yüksek**, **Orta**, **Düşük**.
Durum: **Açık**, **Karar bekliyor**, **Doğrulandı** (ölçümle ya da testle gösterildi), **Çözüldü**.

---

## Öncelik sırası (önerilen)

1. ~~K1: Uzunluk alanı RX thread'ini öldürüyor~~ (çözüldü)
2. ~~B1: `decode` okuyuculara yarım değer gösteriyor~~ (çözüldü)
3. ~~K3: Özel alan tipleri projenin endian'ını takip etmiyor~~ (çözüldü)
4. ~~B9–B11: `pack()` ile gönderilen baytlar tutarsız olabiliyor~~ (çözüldü)
5. ~~B2, B6: Mesaj geçmişi (ring buffer) ve çağırana ait imleç~~ (çözüldü)
6. B13: GIL kontrolü

---

## RX doğrulama

### K1 — Değişken boyda küçük uzunluk değeri RX thread'ini öldürüyordu
- **Önem:** Kritik — **Durum:** Çözüldü
- **Nerede:** `LengthType.on_receive` (`asl_testing/message/fields.py`), `validate()` (`message/base.py`),
  `RxPoller.poll_once()` (`runtime/rx.py`)
- **Ne oluyordu:** Uzunluk alanı checksum boyundan küçükse (0 veya 1) `_rx_body` negatif dönüyordu,
  `from_buffer_copy(raw, negatif)` `ValueError` fırlatıyordu. İstisna yakalanmadığı için RxPoller thread'i ölüyordu.
- **Düzeltme:**
  1. `LengthType.on_receive` değişken boyda alt sınırı da kontrol ediyor: `min_length(msg)` = uzunluk alanının
     bittiği yer + checksum boyu.
  2. `validate()` bir hook istisna fırlatırsa (ör. paket uzunluk alanını okuyacak kadar uzun değil) hatayı
     loglayıp `False` döner; paket `InvalidReceived` olarak raporlanır.
  3. `RxPoller.poll_once()` tek paketin dispatch hatasını loglayıp sonraki paketle devam eder.
- **Testler:** `tests/test_messages.py` (küçük uzunluk, kısa paket, geçerli değişken boy) ve
  `tests/test_comm.py::test_too_small_length_does_not_stop_the_receiver` (bozuk paketten sonra gelen geçerli paket
  hâlâ alınıyor). Düzeltme geri çekildiğinde bu testler kırılıyor.

### K2 — Paketin sonundaki fazla baytlar kabul ediliyor
- **Önem:** Orta — **Durum:** Çözüldü (kullanıcı kararı 2026-12-10: kabul edilsin ama takip edilsin)
- **Çözüm:** `MessageReceived.extra` fazla bayt sayısı; traffic.csv `note` sütunu `extra: N bytes`; varsayılan kural
  `ExtraBytes()` (WARN, raporda görünür; `ExtraBytes(severity="fail")` ile FAIL, `channel=` ile tek kanal).
- **Nerede:** `validate()` yalnızca `len(raw) < beklenen` kontrol ediyor.
- **Ne oluyor:** Sabit boylu mesajda paketin sonuna eklenen baytlar, değişken boylu mesajda uzunluk alanından
  uzun paket kabul ediliyor.
- **Karar:** Reddedilsin mi? Ethernet'te her paket tek mesaj olduğu için reddetmek mantıklı; akış protokollerinde
  splitter ayırıyor.

### K3 — Özel alan tipleri projenin endian'ını takip etmiyor
- **Önem:** Yüksek (big-endian projede Kritik) — **Durum:** Çözüldü
- **Çözüm:** `endian=ENDIAN` (proje `settings.py`). `EndianMeta` proje sınıfına ve özel tiplere aynı bayt sırasını
  verir; sırası mesajdan farklı bir özel tip mesaj tanımlanırken `TypeError` verir. Aşağıdaki ikiz tasarımı
  uygulanmadı (geçmiş için duruyor).
- **Nerede:** `FieldType(Structure)`; proje tipleri `Length16`, `Counter8`, `CRC16`, `CmdByte`
- **Ne oluyor:** `BigEndianStructure` alanları `ctypes._endian._other_endian` ile çevirir: temel tipler
  (`c_uint16` …) `__ctype_be__` karşılığına, diziler eleman tipine göre çevrilir; iç içe `Structure` ise **olduğu gibi
  bırakılır**. `FieldType` bir `Structure` olduğu için özel alanlar big-endian mesajda makinenin sırasında
  (x86: little-endian) kalır. Bit alanlarının konumu da değişmez: `a=1` big-endian'da `0x80` olmalıyken `0x01` gider.
  TX ve RX kendi aralarında tutarlı olduğu için simülasyonda testler geçer; hata gerçek cihazda görünür.
  Örnek proje little-endian olduğu için şu an etkilenmiyor.
- **Tasarlanan çözüm (prototiple doğrulandı, Python 3.13):**
  1. `FieldType.__init_subclass__` her özel tip için ters endian'lı bir ikiz üretir ve `__ctype_be__`
     (big-endian makinede `__ctype_le__`) olarak bağlar. ctypes big-endian mesajda bu ikizi kendisi seçer;
     proje tiplerinde hiçbir şey yazmak gerekmez. İkiz aynı metotları taşır, `val` / hook'lar aynı çalışır.
  2. İkiz `Length16`'dan türeyemez (ctypes'ta `_fields_` olan sınıftan türeyen sınıf alanları sona ekler),
     üst sınıftan (`LengthType`) türer. Bu yüzden `isinstance(alan, Length16)` big-endian mesajda `False` döner.
     - **Yol A (önerilen):** Sadece `FieldType` için ctypes'ın metaclass'ından türeyen küçük bir `_FieldMeta`;
       `__instancecheck__` / `__subclasscheck__` ikizin `_origin` bilgisine de bakar. Prototipte `isinstance`
       iki endian'da da doğru. Mesaj sınıflarına dokunmaz.
     - **Yol B:** Metaclass yok; `alan.kind is Length16` ile sorulur, `isinstance(alan, Length16)` kullanılmaması
       dokümante edilir. Risk: unutulursa yine sessiz hata.
  3. Güvenlik kontrolü: mesaj tanımlanırken ikizi olmayan ve endian'ı uyuşmayan bir özel alan `TypeError` verir
     (bayt sırası önemsiz alanlar, ör. tek bayt / `c_char` dizisi, hariç).
- **Karar bekliyor:** Yol A mı Yol B mi; konu şimdilik açık bırakıldı.

### K4 — `snapshot()` / `from_buffer_copy` ile oluşan nesnede metadata yok
- Bkz. B15. `__init__` çalışmadığı için `_channel`, `_rx`, `_tx` yok; `snap.channel` `AttributeError` verir.
  Kural olarak dokümante edildi: snapshot sadece alan değerleri içindir.

---

## Thread güvenliği ve mesaj geçmişi (ayrıntı: `docs/RX_HISTORY_HANDOFF.md`)

| No | Konu | Önem | Durum | Özet |
|---|---|---|---|---|
| B1 | `decode` yarım/sıfır durum gösteriyordu | Kritik | Çözüldü | `memset` + iki `memmove` GIL'i bırakıyordu. Artık yeni görüntü ayrı bir `bytearray`'de hazırlanıp tek `memoryview` atamasıyla yazılıyor. Test: `tests/test_threading.py` (eski kodda 0,3 sn'de binlerce bozuk okuma, yenisinde 0). |
| B2 | Aynı poll'deki paketlerin ara değerleri kayboluyordu | Yüksek | Çözüldü | `msg.rx_history` her geçerli paketi sırayla tutar (son N, varsayılan 64); `comm.wait_for(msg, koşul, after=mark)` her pakete bakar. Test: `tests/test_history.py`. |
| B3 | Gömülü alanlar ve diziler kilit tabanlı korumayı boşa çıkarır | Tasarım | Çözüldü (B1 ile) | `msg.cmd` aynı belleği paylaşan alt nesne. B1'in tek kopyalı yazımı ile çözüldü; tek alan okuması tutarlı; mutex yaklaşımı reddedildi. |
| B4 | Canlı nesneden çok alanlı okuma tutarsız | Tasarım | Çözüldü (kural) | `s = msg.snapshot()` eklendi; `USAGE.md` ve `DESIGN.md`'ye kural olarak yazıldı. `wait_for` koşulu da tek paketin kopyasında çalışır. |
| B5 | `RxState` güncellemesi veriyle atomik değil | Düşük | Kural | Değer + zaman birlikte gerekiyorsa history kaydı (`rec.snapshot()`, `rec.timestamp`) kullanılır. |
| B6 | `has_new()` paylaşılan tek imleç | Orta | Çözüldü | Her okuyan kendi `rx_history.mark()`'ını tutar, okuma veriyi tüketmez. `has_new` / `peek_new` aynen kalır. |
| B7 | Batch içindeki paketler aynı zaman damgasını taşıyor | Orta | Kısmen | Kayıtlarda global, monoton `seq` var. Açık: HttpCom listesinin kronolojik olduğu doğrulanmalı. |
| B8 | `msg.on_receive` callout'u canlı nesneyi değiştirebilir | Düşük | Çözüldü | `MessageReceived.image` ve history kaydı decode'un yazdığı baytları taşır; callout'un sonradan yaptığı değişiklik onlara yansımaz. Callout'un kalıp kalmayacağı ayrı bir karar. |
| B9 | `pack()`: yeni değer + eski CRC gidebiliyordu | Yüksek | Çözüldü | Ölçüldü: 1 sn'de 5.730 paketin 2.259'u CRC hatalı. Artık özel alanlar tek bir kopyada hesaplanıyor, baytlar o kopyadan alınıyor; sadece hook'un değiştirdiği özel alanlar nesneye geri yazılıyor (eşzamanlı yazılan değerler korunuyor). Test: `tests/test_threading.py`. |
| B10 | Değişken boyda `count` / uzunluk / CRC / gövde tutarsızlığı | Yüksek | Çözüldü | Ölçüldü: 4.246 paketin 2.258'i geçersiz. B9 ile aynı düzeltme; `body_size()` de kopyadan okunuyor. |
| B11 | `MessageSent.image` ile `raw` farklı olabiliyordu | Düşük | Çözüldü | `TxScheduler.send` ikisini tek `msg._pack()` çağrısından alıyor. |
| B12 | Periyodik gönderimde `after_send` yarışı | Orta | Çözüldü (`locked_update`) | Bit `with msg.locked_update():` içinde yazılınca kaybolmaz; düz yazmada risk sürer. Ayrıntı aşağıda. |
| B13 | Koruma GIL'e bağlı | Sınırlama | Açık | Free-threaded Python'da import sırasında hata verilsin. |
| B14 | İki yönlü mesajda RX, TX için yazılan değerlerin üzerine yazar | Tasarım | Kural | Kullanıcı kararı (2026-12-10): ayrı tampon yok; `Direction.BOTH` yerine iki nesne (TX ve RX) ya da iki sınıf. USAGE bölüm 2. |
| B15 | `snapshot()` nesnesinde metadata yok | Düşük | Kural | Snapshot sadece alan değerleri içindir; zaman kayıttan (`rec.timestamp`, `rec.host_time`), kanal canlı nesneden okunur. Dokümante edildi. |

---

### B12 — `after_send` istek bitini silebiliyor
- **Önem:** Orta — **Durum:** Çözüldü: `with msg.locked_update():`. Düz yazmada (`msg.cmd.startReq = 1`) aşağıdaki risk sürer.
- **Çözüm (uygulandı):** gönderim (pack, istek, `after_send`) mesajın kilidi altında; `locked_update()` aynı kilidi
  döndürür. Blok ya gönderimden önce biter (bit bu pakete girer) ya `after_send`'ten sonra başlar (sonraki pakete kalır).
- **Nerede:** `TxScheduler.send` → `msg._pack()` … HttpCom gönderimi … `msg._sent()` → `FieldType.after_send`;
  örnek: `CmdByte.after_send` `startReq` bitini sıfırlıyor.
- **Ne oluyor:** Periyodik bir mesaj TX thread'inde paketlenmiş ve gönderilmek üzereyken test thread'i
  `msg.cmd.startReq = 1` yazarsa bu değer o pakette yoktur (kopya önce alındı). Gönderim bitince `after_send`
  canlı nesnedeki biti sıfırlar; test thread'inin yazdığı istek hiç gönderilmeden silinir.
  Tek seferlik `comm.send()` kullanımında test thread'i send'i kendisi çağırdığı için sorun olmaz;
  sadece periyodik gönderimde görülür. Aralıklı ve yeniden üretilemez.
- **Önceki çözüm seçenekleri (uygulanmadı):**
  1. `after_send` sadece **gönderilen pakette** 1 olan biti sıfırlasın: hook'a gönderilen image verilir,
     canlı nesnede bit, paketteki değerle aynıysa sıfırlanır. Arada yeniden 1 yazılmışsa yine 1'dir, ayırt
     edilemez; bu yüzden tek başına yetmez.
  2. "Bir sonraki gönderimde bir kez" yardımcısı: `msg.once(lambda m: setattr(m.cmd, "startReq", 1))` gibi
     istek kuyruğa yazılır, TX thread'i bir sonraki `_pack` başında uygular ve gönderim bitince geri alır.
     İstek ve sıfırlama aynı thread'de olduğu için yarış kalmaz.
  3. İstek sayacı: bit yerine "istendi" sayacı tutulur; `after_send` sayacı sadece gönderilen kadar azaltır.
- **Karar:** Test tarafı bu yapıyı kullanmak zorunda değil; periyodik mesajda tek seferlik bit bilinçli kullanılır,
  gerekmiyorsa `comm.send()` ile tek seferlik gönderim yapılır. Düşük maliyetli bir daraltma (after_send'i
  kopyada çalıştırıp bit bit uygulamak) `DESIGN.md` → "Yapılabilecekler" bölümüne olası iyileştirme olarak yazıldı.

---

## Diğer açıklar

| Konu | Önem | Durum | Not |
|---|---|---|---|
| ~~Gerçek HttpCom adaptörü yok~~ | Yüksek | Çözüldü | `RealHttpComAdapter` (bench-dev dd042a3): `HttpClient` constructor'da, istekler tek kilitte. Gerçek HttpCom'da denenmedi. |
| HttpCom config yazıldı mı bilinmiyordu, test config'i sonrakine sızıyordu | Orta | Çözüldü | `config_check` (apply: yaz + geri oku), test sonunda config ve filtre geri alınır (2026-12-10). |
| HttpCom INIT modu (503) açılışı düşürüyordu | Orta | Çözüldü | Açılış `ready_timeout` (30 s) bekler. |
| Eşzamanlı `add_filter` birini kaybedebiliyordu | Düşük | Çözüldü | Filtre değişiklikleri adaptör kilidinde. |
| ~~Hata enjeksiyonu yok~~ | Özellik | Çözüldü | `msg.inject(Fault.bad_checksum() / bad_length / resize / flip / corrupt / extra / raw)`; `pack()` → fault → envelope → adaptör (2026-12-10). |
| ~~`comm.unsubscribe` kısayolu yok~~ | Düşük | Çözüldü | `comm.unsubscribe(sub)` (kullanıcı onayı, 2026-12-10). |
| ~~Monitor kayıtları bellekte sınırsız~~ | Orta | Çözüldü | Akış başına `capacity` (200 000) paket; dolunca en eski onda biri atılır. |
| Monitor zaman ekseni host saati | Düşük | Açık | HttpCom zamanı değil. |
| ~~Aynı adreste birden fazla envelope'lu kanalın sırası~~ | Orta | Geçersiz | Her kanal tek bir HttpCom interface'i (karar); her kanalın kendi RX thread'i var. Aynı interface'e iki kanal tanımlanmıyor. |
| HttpCom alım tamponu taşması (yüksek hızlı RX) | Orta | Açık | Okuma adaptörde (Tasarım 7, kanal başına thread, `poll_interval=0.005`); taşarsa `poll_interval` küçültülür ya da `EthernetConfig(buffersize=...)` büyütülür. Gerçek HttpCom'da ölçülmedi. |
| Pure-Python CRC yavaş | Düşük | Açık | 46 bayt ~33 µs; `binascii.crc_hqx` ~0,18 µs. |
| ~~`tests/conftest.py` pytest ile koşulmadı~~ | Düşük | Çözüldü | Repo testleri pytest ve unittest ile koşuluyor. |
