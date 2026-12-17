# Faz 6 tasarımı: sınırlar, ön koşul, geçiş, kayıt, elle güç

Durum: **tasarım, kod yok.** Kodlamaya kullanıcı "başla" deyince geçilir. Bu belge Faz 6 tartışmalarını tek, temiz
bir hale getiriyor. Önce kimin ne yaptığı (sınırlar), sonra kavramlar, sonra değişiklikler ve açık kararlar.

İlke: anlaşılırlık. İşlevler azaltılmıyor, her işin tek bir sahibi var ve her kavramın tek bir adı var.

---

## 1. Katmanlar ve sınırlar

Her katman yalnızca altındakini bilir. "Bilmez" sütunu sınırın kendisi: o katman o konuda kod içermez.

| Katman | Ne yapar | Bilmez |
|---|---|---|
| **İstasyon** (`stations/*.toml`) | Masanın tarifi: hangi kanal hangi adaptörle, güç kaynağı, node'lar, DUT sınıfı | Hiçbir şeyi çalıştırmaz |
| **Comm** (adaptörler, mesajlar, history, olay yolu) | Hattan gönderir / alır, her paketi kaydeder (history), olay yayınlar | Test, kapsam, DUT, güç, kural |
| **Kurallar** (`bench.rules`) | Olayları izler, ihlali satır olarak yazar, sonucu test sonunda verir | pytest / unittest, DUT'un iç işleyişi (DUT yalnızca olay yayınlar) |
| **Güç** (`bench.power`: `PsuPower` ya da `ManualPower`) | Aç, kapat, yeniden başlat, değer yaz | DUT, test |
| **Node** | Masadaki bir birimi taklit eder, hattan konuşur | Test, kapsam |
| **DUT** | Cihazın durumunu paketlerden çıkarır; cihazı bir duruma getirir (`ensure`), durum ister (`request`), tetikler (`trigger` metotları) | Test çerçevesi, sıralama, kayıt aralıkları |
| **Bench** | Hepsini istasyondan kurar; kapsamları (run, suite, test) açar / kapatır; ön koşulu ve geçişi yürütür; kayıt işaretlerini koyar | pytest / unittest (yalnızca test nesnesindeki işaretleri okur) |
| **Çerçeve bağlantısı** (pytest eklentisi / unittest yardımcı sınıfı) | Bench'i doğru anda çağırır; sıralama, kapı, tetik listesinden test grupları; soft hata → FAILED | Hat, mesaj, DUT durumu |
| **Test** | Sorar ve doğrular (`verify_*`), gerekirse cihazla konuşur | Kapsam, geri alma, sıralama |

Bugünkü koddan düzeltilecek sınırlar (Bölüm 4'te ayrıntı):

- `bench.begin_test` mesaj geçmişini **siliyor**. Bu, Comm'un verisine Bench'in dokunması demek. Yerine **işaret**
  gelecek; history koşu boyunca kalır.
- `bench.power` PSU yoksa `None`. DUT bu yüzden "güç var mı" diye bakıyor. Yerine her zaman bir güç nesnesi
  (`ManualPower`) gelecek; DUT güce yalnızca `on/off` der.
- unittest tarafında Bench çağrıları her test sınıfına elle yazılıyor. Yerine tek bir `BenchTestCase` taban sınıfı
  gelecek; pytest eklentisiyle aynı işi yapar.

---

## 2. Kavramlar

### 2.1 Cihazı bir hale getirmek: üç yol

| | `@precondition("OPERATIONAL")` | `@transition("OPERATIONAL", "FAULT", trigger="inject_fault")` | Test içinde |
|---|---|---|---|
| Ne zaman | Her testten önce | Sınıf başında **bir kez** | Testin kendisi |
| Kim yapar | Bench (`dut.ensure`) | Bench (ensure → kayıt → tetik → bekle) | Test |
| Testin işi | Cihazla serbestçe konuşmak | Olmuş geçişin kaydına bakmak (`rec`) | Hepsi |
| Sağlanamazsa | O gruptaki testler ERROR (kapı) | Grubun tüm testleri ERROR (kapı) | Testin kendi hatası |
| Ne zaman seçilir | Testler cihazı belli bir halde ister | Birçok test aynı geçişi inceler | Tek test, kendi senaryosu |

Örnekler:

```python
@precondition("OPERATIONAL")              # her testten önce dut.ensure("OPERATIONAL")
class TestCalisma:
    def test_ibit(self, bench):
        bench.dut.request("IBIT", timeout=3)

@precondition("OFF")                      # her testten önce güç kapalı; test açar ve açılışı izler
class TestAcilis:
    def test_boot_time(self, bench):
        bench.dut.power_on()
        bench.dut.ensure("OPERATIONAL")
        verify_less(bench.dut.last_boot.to_ready, 5.0, "Boot time")

@transition("OPERATIONAL", "FAULT", trigger=["inject_fault", "cut_power"], timeout=2)
class TestArıza:                           # tetik başına bir grup: TestArıza[inject_fault], TestArıza[cut_power]
    def test_ne_kadar_surede(self, rec):
        verify_less(rec.duration, 0.5, "FAULT süresi")
    def test_hata_mesaji_geldi(self, rec):
        verify_true(rec.first(fault_report) is not None, "fault_report")
```

- **Sıralama:** pytest, aynı ön koşulu ya da geçişi isteyen testleri art arda koşturur. Böylece cihaz gereksiz yere
  kapatılıp açılmaz. Sıra DUT sınıfında yazılır: `order = ["OFF", "OPERATIONAL"]`. Geçiş grupları en sona gelir.
  unittest'te sıralama yoktur, ön koşul ve geçiş aynı şekilde çalışır.
- **Kapı:** bir ön koşul ya da geçiş bir kez sağlanamazsa o grubun kalan testleri yeniden denenmez, hepsi aynı
  sebeple ERROR olur.
- **Ön koşul adları** DUT'un durum adlarıdır. `"OFF"` özeldir: gücü kapatır (`dut.power_off()`). Başka bir hazırlık
  gerekiyorsa DUT'ta `prepare_<AD>()` metodu yazılır ve `ensure` yerine o çalışır.
- **Tetik** DUT'un bir metodunun adıdır (`inject_fault`, `cut_power`) ya da bir fonksiyondur. Verilmezse DUT'taki
  `go_<hedef>` kullanılır. Tetiği Bench çalıştırır, testler tetiğe dokunmaz. Liste verilirse her tetik ayrı bir
  grup olur. VS Code test ağacında tetik başına bir düğüm görünür, düğümde run denince tetik bir kez çalışır ve
  altındaki testler aynı kayıt üzerinde koşar. Tek teste run denince de tetik bir kez çalışır.

### 2.2 Veri: history, test işareti, kayıt

| | Ne | Ömür |
|---|---|---|
| **history** | Her mesajın aldığı paketler (Comm). Her paketin tüm mesajlar boyunca geçerli bir sıra numarası var. | Koşu boyunca; **silinmez** (bellek sınırı dolarsa en eskiler düşer) |
| **Test işareti** | Testin başladığı sıra numarası. Bench test başında koyar (yalnızca canlı testlerde). | Test boyunca |
| **`rec` (kayıt)** | Bir başlangıç ve bitiş işareti (+ zamanları, durum geçişleri). Geçişte Bench üretir; testte `bench.record()` ile de alınır. | Grubun sonuna kadar |

- **İşaret, olayı kim başlattıysa ona aittir.**
  - Canlı testlerde (`@precondition` ya da işaretsiz) olayı test başlatır, işaret **test başıdır**. Test cihaza bir
    şey gönderir ve cevabı bekler. Test başından önceki paketler başka bir teste aittir.
  - `@transition` grubunda olayı Bench başlatır, işaret **sınıf başında, tetikten hemen önce, bir kez** konur. Bu
    işaret `rec` penceresidir. Grubun testleri cihaza bir şey yapmaz, hepsi aynı pencereye bakar. Bu yüzden test
    sırası önemsizdir ve o grupta test başı işareti kullanılmaz: `rec.first(status)` her testte aynı cevabı verir.
    Örneğin "güç → OPERATIONAL" geçişini inceleyen 10 test aynı açılışın kaydını okur.
- **İzolasyon silerek değil işaretle sağlanır.** `wait_for`, `latest`, `wait_new` varsayılan olarak test işaretinden
  sonrasına bakar. Önceki bir testin paketi yanlışlıkla bu testin cevabı sayılmaz.
- Önceki veriye bakmak açıkça yazılır: `status.rx_history.since(rec)`, `status.rx_history.all()`.
- `rec` sorguları: `rec.first(msg)`, `rec.all(msg)`, `rec.states` (DUT geçişleri), `rec.duration` (tetikten hedefe),
  `rec.unknown` (aralıktaki bilinmeyen paketler).
- Test içinde de aynı araç: `with bench.record() as rec: ...` blok boyunca kayıt yapar.
- Tam veri dosyaya: bellek sınırı yüzünden uzun koşularda eski paketler düşebilir. Tam kayıt test başına trace
  dosyasına yazılır. Bu ayrı bir açık iş (trace klasörü), Faz 6'da yok.

### 2.3 Güç: PSU ya da elle

- `[power]` varsa `PsuPower`, yoksa `ManualPower`. İkisinin arayüzü aynı: `on()`, `off()`, `cycle()`, `is_on`.
- `ManualPower.on()` operatöre Evet/Hayır sorar: "Cihazın gücünü açın. Açıldı mı?" Hayır seçilirse test FAILED olur
  (fixture'da ise ERROR).
- Pencere varsayılan olarak tkinter ile açılır. Kendi pencereniz varsa conftest'te bağlanır: `manual.use(fonksiyon)`
  (fonksiyon: soru → True/False). `log.use` ile aynı mantık.
- `set()` ve `measure()` elle yapılamaz, anlaşılır bir hata verir.
- Sim istasyonunda sim PSU olduğu için pencere çıkmaz.

### 2.4 DUT eklemeleri

- **`NO_RESPONSE`:** güç açıldı ama `boot_timeout` içinde hiç heartbeat gelmedi. Altyapının koyduğu durumlar böylece
  üç tane: `OFF`, `NO_RESPONSE`, `LOST`. `recover_from` varsayılanı: `LOST`, `NO_RESPONSE`, `FAULT`.
- **Açılış kaydı:** her açılış kendiliğinden kaydedilir. `bench.dut.last_boot.to_first_beat`, `.to_ready` (güç
  açıldıktan sonraki saniye), tüm açılışlar `bench.dut.boots`. Her açılışta rapora bir satır yazılır:
  `DUT boot: first heartbeat 0.21 s, OPERATIONAL 0.32 s`.

### 2.5 Node eklemesi

- **`on_reset()`:** her test ve suite sonunda, özellikler geri döndükten sonra çağrılır. Özellik olmayan iç durum
  için kullanılır (ör. `self._faulted = False`, kuyruğu boşaltmak).

---

## 3. Bir koşunun zaman çizelgesi

```
bench.open()                       run: adaptörler, kurallar, güç değerleri, node'lar, DUT
│
├─ grup: @precondition("OFF")      suite başı (sınıf)
│    ├─ test başı: işaret, dut.power_off()       ← her test
│    │    test ...
│    └─ test sonu: geri alma (periyodik, abone, filtre, güç değeri, node özelliği, on_reset), kurallar
│
├─ grup: @precondition("OPERATIONAL")
│    └─ test başı: işaret, dut.ensure("OPERATIONAL") ...
│
├─ grup: @transition("OPERATIONAL", "FAULT", trigger="inject_fault")
│    ├─ grup başı: ensure("OPERATIONAL") → rec başlar → dut.inject_fault() → FAULT beklenir → rec biter
│    ├─ test: rec'e bakar
│    └─ test: rec'e bakar
│
bench.close()
```

---

## 4. Değişecek dosyalar

| Dosya | Değişiklik |
|---|---|
| `asl_testing/message/history.py` | `since(mark)` bir `Mark` ya da `rec` de kabul eder; `all()` |
| `asl_testing/bench/record.py` (yeni) | `Mark`, `Recording` (rec): aralık, `first/all/states/duration/unknown` |
| `asl_testing/bench/bench.py` | Test başında history silinmez, işaret konur; `bench.record()`; ön koşul ve geçişi yürütme (`begin_group(test_class)`), kapı |
| `asl_testing/comm.py` | `wait_for` varsayılanı test işareti (Bench bir işaret verdiyse) |
| `asl_testing/bench/power.py`, `manual.py` (yeni) | `ManualPower`, `manual.ask`, `manual.use` |
| `asl_testing/bench/dut.py` | `NO_RESPONSE`, `boots`/`last_boot`, `order`, `prepare_<AD>`, tetik metodu çağırma |
| `asl_testing/bench/node.py` | `on_reset()` |
| `asl_testing/testing/marks.py` (yeni) | `@precondition`, `@transition` (pytest ve unittest aynı işaret) |
| `asl_testing/testing/pytest_plugin.py` | Sıralama, grup fixture'ı, tetik listesinden test grupları (VS Code düğümleri), `rec` fixture'ı, kapı |
| `asl_testing/testing/unittest_case.py` (yeni) | `BenchTestCase`: setUpClass / setUp / tearDown / tearDownClass Bench'i çağırır, `self.rec` |
| Örnekler, testler, USAGE, FAZLAR, local AI notu | Yeni kullanım |

Comm'un gönderme / alma yolu değişmez.

---

## 5. Açık kararlar

1. **Ad:** `@precondition` / `@transition` uygun mu? (Önceki adı "phase" idi.)
2. **`wait_new`:** sayaç tabanlı (`has_new`) olarak kalsın mı, yoksa o da test işaretine mi baksın? Öneri: kalsın,
   test başında sayaçlar sıfırlansın. Davranışı bugünküyle aynı kalır.
3. **Geçiş grubu ve test sonu geri alma:** geçiş grubunda testler cihaza bir şey yapmadığı için test sonunda geri
   alınacak bir şey yok. Ama bir test periyodik başlatırsa yine durdurulur. Öneri: aynı kural, istisna yok.
4. **Kapı ERROR mı SKIP mi?** Öneri: ERROR (ön koşul sağlanamadı, test sonucu bilinmiyor). İstasyonda testin
   kullandığı bir node yoksa da hata (`LookupError`, kullanıcı kararı; Faz 5'te böyle). SKIP kullanılmaz.
5. **Elle güç penceresi:** varsayılan tkinter yeterli mi, yoksa ilk günden sizin pencerenize mi bağlanalım?
   (`manual.use` her iki durumda da var.)
6. **unittest sıralaması:** unittest'te sıralama yok. Gerekirse `BenchTestCase` için küçük bir yükleyici
   (`load_tests`) eklenebilir. Öneri: şimdilik yok.
