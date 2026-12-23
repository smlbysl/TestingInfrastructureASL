# Faz 6: sınırlar, ön koşul, olay, kayıt, elle güç

> **Tarihsel belge.** Faz 6'nın tasarım kararlarıdır. Güncel kullanım: `docs/local-ai/kullanim/07_onkosul_olay.md`, `03`, `08`, `09`.

Durum: **uygulandı** (bu belge son tasarımdır; önceki taslaktaki `@transition` / `phase` / `rec` kalktı).

İlke: anlaşılırlık. İşlevler azaltılmadı; her işin tek bir sahibi, her kavramın tek bir adı var.

---

## 1. Katmanlar ve sınırlar

| Katman | Ne yapar | Bilmez |
|---|---|---|
| **İstasyon** (`stations/*.toml`) | Masanın tarifi: kanallar, güç, node'lar, DUT sınıfı | Hiçbir şeyi çalıştırmaz |
| **Comm** (adaptörler, mesajlar, history, olay yolu) | Gönderir / alır, her paketi kaydeder (alınan ve gönderilen paketler tek sıra numarası `seq` taşır), olay yayınlar | Test, kapsam, DUT, güç, kural |
| **Kurallar** (`bench.rules`) | Olayları izler, ihlali yazar, sonucu test sonunda verir | pytest / unittest |
| **Güç** (`bench.power`: `PsuPower` ya da `ManualPower`) | Aç, kapat, yeniden başlat | DUT, test |
| **Node** | Bir birimi taklit eder | Test, kapsam |
| **DUT** | Durumu paketlerden çıkarır; `ensure`, `request`, `power_on/off`, `restart`, açılış kaydı | Test çerçevesi, sıralama |
| **Ön koşul / olay tanımları** (projede `conditions.py`) | Cihaz nasıl hazırlanır (`@precondition_def`), olay nasıl tetiklenir ve ne zaman biter (`@event_def`) | Hangi testin kullandığı |
| **Bench** | Hepsini istasyondan kurar; kapsamlar (run, suite, test); ön koşulu ve olayı yürütür; işaret koyar | pytest / unittest (test nesnesindeki etiketleri okur) |
| **Çerçeve bağlantısı** (pytest eklentisi + conftest / `BenchTestCase`) | Bench'i doğru anda çağırır; sıralama; soft hata → FAILED | Hat, mesaj, DUT durumu |
| **Test** | Sorar ve doğrular | Kapsam, geri alma, sıralama |

Bu fazda düzeltilen sınırlar:

- Bench test başında history'yi **silmiyor**; işaret (`bench.test_mark`) koyuyor. Comm'un verisine Bench dokunmuyor.
- `bench.power` her zaman bir nesne: `[power]` yoksa `ManualPower` (operatöre Evet/Hayır). DUT "güç var mı" diye bakmıyor.
- unittest için tek taban sınıf `BenchTestCase`: pytest fixture'larıyla aynı işi yapar.

---

## 2. Ön koşul ve olay

| | `@precondition("operational")` | `@after_event("fault")` | Test içinde |
|---|---|---|---|
| Ne zaman | **Her testten önce** | Sınıf başında **bir kez** | Testin kendisi |
| Kim yapar | Bench | Bench: ön koşul → işaret → tetik → bitiş → kopya | Test |
| Testin işi | Cihazla serbestçe konuşmak | Olayın dondurulmuş kaydına bakmak | Hepsi |
| Sağlanamazsa | `ConditionFailed`: test ERROR; aynı suite'teki sonraki testler yeniden denemeden ERROR (kapı) | Sınıfın tüm testleri ERROR | Testin kendi hatası |

Tanım (projede bir dosya, conftest import eder):

```python
from asl_testing import event_def, precondition_def

@precondition_def("operational")
def operational(bench):
    bench.dut.ensure("OPERATIONAL")

@event_def("fault", requires="operational",   # önce bu ön koşul
           until="MALFUNCTION",                # bitiş: DUT bu duruma geçince (ya da bench alan bir fonksiyon)
           timeout=2.0,                        # bitiş bu sürede gelmezse olay ERROR
           extra=0.5,                          # bitişten sonra bu kadar daha kaydet
           messages=[status, fault_report])    # kopyalanacak RX mesajları (verilmezse hepsi)
def fault(bench):                              # gövde yalnızca tetik
    bench.comm.send(fault_cmd)
```

Kullanım:

```python
@precondition("operational")                   # her testten önce
class TestCommands:
    def test_speed(self, bench): ...

@after_event("fault")                          # sınıfta bir kez
class TestFault:
    def test_order(self, bench):
        rec = bench.event_record("fault")
        cmd = rec.sent(fault_cmd).last()                  # pencerede gönderilenler
        rep = rec.history(fault_report).last()            # pencerede alınanlar (rx_history ile aynı metotlar)
        verify_true(rep.seq > cmd.seq, "Cevap komuttan sonra")
        verify_less(rep.host_time - cmd.host_time, 0.2, "Cevap süresi")

    def test_duration(self, bench):
        verify_less(bench.event_record("fault").duration, 0.5, "Geçiş süresi")
```

- Ön koşul **her testten önce** çalışır: bir test cihazı STANDBY'a götürürse sonraki testten önce cihaz yeniden
  hazırlanır. Hiçbir test bir öncekinin bıraktığı duruma bağlı kalmaz.
- Ön koşul test kapsamı açılmadan çalışır: yaptığı şeyler (güç, durum) testin sonunda geri alınmaz. Ön koşul
  sırasındaki kural ihlalleri teste sayılmaz.
- Olay suite kapsamı içinde çalışır; olayın başlattığı şeyler (ör. periyodik) sınıf sonunda geri alınır. Kayıt
  sınıf bitince silinir.
- **Sıralama** (pytest): aynı ön koşulu ya da olayı isteyen testler art arda koşar, ilk testlerinin toplandığı
  sırayla. unittest'te sıra sınıfların sırasıdır.

---

## 3. Veri: history, işaret, olay kaydı

- **history** koşu boyunca kalır, silinmez. Her kaydın tüm mesajlarda geçerli bir sıra numarası (`seq`) var;
  gönderilen paketler (`MessageSent.seq`) de aynı sırayı paylaşır.
- **İşaret** (`bench.mark()`) bir sıra numarası. **İşaret, olayı kim başlattıysa ona aittir:**
  - Canlı testte olayı test başlatır; Bench test başında `bench.test_mark` koyar. Test başından önceki paketler başka
    teste aittir: `status.rx_history.since(bench.test_mark)`, `comm.wait_for(..., after=bench.test_mark)`.
  - `@after_event` sınıfında olayı Bench başlatır; işaret sınıf başında, tetikten hemen önce bir kez konur. Sınıfın
    testleri cihaza bir şey yapmaz, hepsi aynı kayda bakar; sıraları önemsizdir.
- **Olay kaydı** (`bench.event_record(ad)`): bitişte penceredeki RX (seçili ya da tüm mesajlar), TX ve DUT
  geçişleri **bir kez kopyalanıp dondurulur**; halka tampon dolmaya devam etse de kopya değişmez.
  `history(msg)`, `sent(msg)` (`MessageHistory`: `all`, `first`, `last`, `since`), `states`, `duration`,
  `start`/`end` (işaretler). Pencerenin başı tampondan düşmüşse olay ERROR verir.
- `wait_new` / `has_new` sayaçla çalışır, değişmedi (isteği göndermeden önce `msg.has_new()`).

---

## 4. Güç: PSU ya da elle

- `[power]` varsa `PsuPower`, yoksa `ManualPower`; arayüz aynı: `on()`, `off()`, `cycle()`, `is_on`, `off_time`.
- `ManualPower.on()` operatöre sorar: "Switch the power of the device ON. Is it on?" Hayır → `AssertionError`
  (test FAILED; fixture / ön koşulda ERROR).
- Pencere: varsayılan tkinter. Kendi pencereniz: `from asl_testing.bench import manual; manual.use(fonksiyon)`
  (soru → True/False), conftest'te bir satır.
- `set()` / `measure()` elle yapılamaz: `NotImplementedError`.

---

## 5. DUT ve node eklemeleri

- **`NO_RESPONSE`:** DUT gücü açtı (`power_on`), `boot_timeout` içinde hiç heartbeat yok. Altyapının koyduğu durumlar:
  `OFF`, `NO_RESPONSE`, `LOST`. `recover_from` varsayılanı `LOST`, `NO_RESPONSE`, `FAULT`.
- **Açılış kaydı:** her `power_on` bir `Boot`: `bench.dut.boots`, `bench.dut.last_boot.to_first_beat`, `.to_ready`.
  Hazır olunca satır: `DUT boot: first heartbeat 0.05 s, OPERATIONAL 0.35 s`.
- **Node `on_reset()`:** her test ve suite sonunda, özellikler geri döndükten sonra; özellik olmayan iç durum için.

---

## 6. Koşunun zaman çizelgesi

```
bench.open()                         run: adaptörler, kurallar, güç değerleri, node'lar, DUT
├─ @precondition("operational") sınıfı
│    ├─ test başı: ön koşul (ensure) → test_mark → test kapsamı
│    │    test ...
│    └─ test sonu: geri alma (periyodik, abone, filtre, güç değeri, node özelliği + on_reset), kurallar
├─ @after_event("powerup") sınıfı
│    ├─ suite başı: ön koşul "off" → işaret → power_on → OPERATIONAL beklenir → extra → kopya
│    ├─ test: event_record("powerup") okur
│    └─ test: event_record("powerup") okur
bench.close()
```

---

## 7. Kararlar

- Adlar: `@precondition_def` / `@precondition`, `@event_def` / `@after_event`, `bench.event_record`; olayın ön koşulu
  `requires=` (itiraz edilirse değişir).
- Kapı ERROR; istasyonda olmayan node `LookupError` (SKIP yok).
- `@spec` (test kimliği, gereksinim) sonraki faz, rapor tarafıyla birlikte.
- Tam veri dosyaya (test başına trace) ayrı açık iş.
