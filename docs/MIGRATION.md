# Geçiş notları: v2.2-adapter → v2.2-adapter-bench-dev

`v2.2-adapter` (7163149) için yazılmış test, proje ve adaptör kodunun bu dala geçerken değişmesi gerekenler.
Comm'un API'si (send, start, stop, start_all, stop_all, wait_new, wait_for, wait_sent, receive, subscribe,
on_receive, unknown) aynıdır; eski testler Bench olmadan `Comm(adapter, [Project])` ile koşmaya devam eder.

`<eski ad>`: servisin önceki adı (adlandırma kuralı gereği burada yazılmaz).

## Adlar

| Eski | Yeni |
|---|---|
| `asl_testing.adapter.<eski ad>` | `asl_testing.adapter.httpcom` |
| `<EskiAd>Adapter`, `Fake<EskiAd>Adapter`, `Real<EskiAd>Adapter` | `HttpComAdapter`, `FakeHttpComAdapter`, `RealHttpComAdapter` |
| `<EskiAd>Clock` | `HttpComClock` |
| okuma thread'i `<EskiAd>Read-<kanal>` | `HttpComRead-<kanal>` |
| `<eski ad>_config.py` | istasyon dosyası `stations/<ad>.toml` (`[httpcom]`, satır başına `via = "httpcom"`) |

## Davranış ve arayüz

| Eski | Yeni | Ne yapmalı |
|---|---|---|
| `channel.protocol` (`"ethernet"`, `"serials"`, `"mil1553"`) | `channel.link` (`Link.ETHERNET`, `Link.RS422` ...) | Kanalda "protocol" kelimesi artık yok (HttpCom'un protokolüyle karışmasın). HttpCom protokolü `adapter.protocol(channel)` |
| HttpCom protokol adı `"serials"` | `"rs422"` (RS-232/422/485 hepsi) | Yol / config anahtarı olarak kullanan kod güncellenmeli |
| kanal anahtarı `("mil1553", 4)`, metni `"mil1553:4"` | `channel.key` = `"mil1553.4"` | Kanal adıyla eşleme yapan kod |
| `Rs422Channel(0)` | aynen çalışır; yeni biçim `Channel("rs422.p1")` | — |
| açılışta GET ile tampon boşaltma | `delete_messages(path, interface, timeout)` (DELETE) | Alt sınıf adaptör yazmazsa açılış çalışır, tampon boşaltılmaz (uyarı) |
| `traffic.csv` sütunu `<eski ad>_time` | `httpcom_time`; sona `note` sütunu eklendi | CSV okuyan araçlar |
| `comm.listen(channel)` (v2.1-base) | yok: adaptör kendisi okur; elle okuma `manual=True` + `comm.receive(channel)` | — |

## Davranış değişiklikleri (bench-dev, kod incelemesi düzeltmeleri)

- Periyodik gönderim bir periyottan fazla gecikirse (takılan POST) kaçırılan periyotların hepsi art arda
  gönderilmez: bir telafi gönderimi, sonra takvim şimdiye hizalanır. Eski davranış: `comm.tx.catch_up = True`.
- Bir mesajın `pack`'i (on_send callout, alan hook'u) hata verirse o gönderim yapılmaz, `LinkError("pack")`
  yayınlanır; kanalın TX thread'i ve öteki mesajlar devam eder.
- HttpCom GET'i başarısız oldukça bekleme 1 s'ye kadar büyür (kanal başına saniyede bir LinkError).
- Hata veren bir kural testi ERROR yapar ("rule crashed"); olaylar `RuleEngine.flush_timeout` (5 s) içinde
  işlenemezse karar eksik sayılır (ERROR).
- Test sonunda geri alınamayan durum (filtre, config, güç, signals) testi ERROR yapar (`bench.end_problems`).
- `own_comm` süresince paylaşılan bench durur (`bench.pause()` / `bench.resume()`).
- Bir pytest koşusu tek bench açar: `examples/usage` başka testlerle birlikte koşulursa atlanır
  (`pytest examples/usage` ile ayrı koşun).

## Küçük düzeltmeler (k1-k11)

- `comm.stop_all()` durdurduğu her mesaj için trace'e "stop" yazar.
- `comm.close()` adaptörün kapanışı hata verse de thread'leri, zamanlayıcıyı ve aboneleri kapatır, sonra hatayı verir.
- `wait_for` koşulu tarihçe kilidinin dışında çalışır; `has_new` / `has_sent` kilit altında.
- `CommLogger` her satırda değil: kuyruk boşken, en geç `flush_interval` (0.5 s) ve `bench.flush()`'ta diske yazar.
- Seri akış bölücünün tuttuğu baytlar kanalda değil adaptörde (`adapter.pending(channel)`).
- `Adapter.__init__` tabanın durumunu kurar (alt sınıf `super().__init__()` çağırır; çağırmayan eski adaptör de çalışır).
- Paylaşılan bench / koşu durumu `asl_testing/bench/run.py`'de (`asl_testing.bench`'ten aynı adlarla alınabilir);
  `Bench.describe()` içeriği `asl_testing/report/bench_info.py`'de (`_public` oradan).
- `MonitorService(port=0)`: sistemin verdiği port `monitor.port` / `monitor.url`'de.
- `pip install .[test]` pyserial'ı da kurar (seri adaptör testleri atlanmaz).

## Test, suite ve koşu kapsamı

- Alınan veri (history) testler arasında SİLİNMEZ: bench varken (`Bench.keep_history = True`) bir mesaj yeniden
  yaratılınca önceki nesnenin geçmişini devralır; koşu boyunca kalır. Boşaltmak için `bench.clear_history()`;
  test başına eski davranış için `keep_history = False`. Bench'siz eski testlerde davranış aynı.
- Bu testin kayıtları: `msg.rx_history.this_case()` / `case_mark()`. `find_value`, `values`, `expect_in_history`
  varsayılan olarak bu testten bakar; tüm koşu için `after=0` verin. `since(0)` artık koşunun başından demek.
- Yalnızca `bench` fixture'ını isteyen pytest testi de test penceresi alır (reset ... end_test).
- Suite = test grubu: pytest/unittest sınıfı, fonksiyon testlerinde modül. Bench bunu `reset(suite=...)` /
  `begin_test(suite=...)` ile öğrenir; grup değişince ya da bench kapanınca önceki grup biter (`end_suite`).
- `with bench.for_suite():` içinde yapılan (abone, periyodik gönderim, yeni mesaj, kural, node özelliği, filtre /
  config, PSU değeri, signals çıkışı) test sonunda geri alınmaz, grup bitince geri alınır.
  `with bench.for_run():` bench kapanana kadar kalır. Blok dışında yapılan her şey test sonunda geri alınır (eskisi gibi).
- `@precondition(fn, scope="suite")` grupta bir kez, `scope="run"` koşuda bir kez çalışır (bloğun içinde);
  başarısız olursa sonraki testte yeniden çalışır. Varsayılan `scope="test"`.
- Hazır ön koşullar: `power_on` (kapalıysa açar, hiçbir zaman kapatmaz; `Power.ensure_on()`),
  `dut_state(State.OPERATIONAL)`. Güç ve DUT durumu hiçbir kapsamda geri alınmaz.
- powerup fazı: DUT grubun yalnızca ilk testinden önce kapatılır (`Dut.enter_phase(name, suite=...)`); grubun
  sonraki testleri aynı açılış ve aynı alınan veri üzerinde koşar.
- Sınıf özelliği `suite = "DEV.Modes"`: @spec'inde suite yazmayan testlerin rapordaki suite'i.
- Sahte HttpCom: bench'ler arası temizlik `adapter.forget_traffic()` (paket ve gönderimler); `reset()` config ve
  filtreleri de siler, artık bench'in `on_reset`'inde kullanılmaz (suite filtresi korunsun diye).

## Ayarlar ve komutlar (2026-12-13)

Komut satırında yalnızca istasyon seçilir (`pytest --station=<ad>`, unittest `ASL_STATION=<ad>`); ad bir
istasyon dosyası ya da `[tool.asl] benches` içindeki bir bench adıdır. Diğer her şey `pyproject.toml [tool.asl]`
ve istasyon dosyasındadır. Eski seçenek ya da ortam değişkeni kullanılırsa koşu açılmaz ve yerine geçeni yazar.
Tam tablo: `docs/local-ai/kullanim/15_ayarlar.md`.

| Eski | Yeni |
|---|---|
| `pytest.ini`: `addopts = ... --bench=sim`, `asl_benches = ...`, `asl_results = ...` | `addopts = -p asl_testing.pytest_plugin`; `[tool.asl] station = "sim"`, `benches = [...]`, `[tool.asl.report] folder` |
| `--bench`, `ASL_BENCH`, `ASL_BENCHES` | `--station`, `ASL_STATION`, `[tool.asl] benches` |
| `--no-station-check`, `ASL_STATION_CHECK=0` | `station_check = false` (istasyon dosyası) |
| `--asl-strict`, `--asl-requirements` | `strict = true`, `requirements = "x.csv"` |
| `--asl-results`, `--no-asl-*`, `ASL_RESULTS` | `[tool.asl.report] folder`, `files` |
| `--stations-dir`, `ASL_STATIONS` | `[tool.asl] stations` |
| `ASL_HARDWARE=1`, `ASL_TIMEOUT` | `hardware = true`, `[tool.asl] timeout` |
| `asl-station`, `asl-ui`, `python -m asl_testing.unittest_report --results ...` | `asl station`, `asl ui`, `asl unittest` |
| `[httpcom] ini / start / stop` çalışma klasörüne göre (start) | proje köküne göre; `{asl}` = kurulu paket; varsayılanlar gömülü servisten (`asl_testing/adapter/httpcom/service/defaults.toml`) |


## Paket klasörleri (2026-12-15)

Kökteki modüller klasörlere taşındı (DESIGN Tasarım 17). Testlerde değişiklik gerekmez:

| Eski | Yeni |
|---|---|
| `asl_testing.bench`, `.run`, `.scope`, `.power`, `.manual`, `.node`, `.dut` | `asl_testing.bench.<ad>` |
| `asl_testing.testcase`, `.checks`, `.marks`, `.preconditions`, `.rules`, `.spec`, `.strict`, `.trace` | `asl_testing.testing.<ad>` |
| `asl_testing.report` | `asl_testing.report.run_report` |
| `asl_testing.html_report`, `.live`, `.bench_info`, `.unittest_report` | `asl_testing.report.html`, `.live`, `.bench_info`, `.unittest_runner` |
| `asl_testing.settings` | `asl_testing.station.settings` |

Eski yollar çalışmaya devam eder (`asl_testing/_compat.py`). Değişen tek şey: `python -m asl_testing.unittest_report`
yerine `asl unittest ...`. Log filtresinde modül adı kullanan varsa yeni adı yazsın (`asl_testing.bench.bench`).
