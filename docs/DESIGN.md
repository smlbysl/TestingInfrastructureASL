# BaseMessageStructure - Tasarım Notları

Yazar: İsmail Baysal

Python ctypes ile Ethernet, RS422 ve MIL-STD-1553 üzerinden haberleşen projeler için test altyapısı.
Şemalı mimari: `docs/architecture.html` (`python tools/build_architecture.py` ile üretilir).
ICD'ye bağlı mesaj nesneleri oluşturulur; haberleşme HttpCom (HTTP servisi) üzerinden yapılır.
Ayrıntılı tasarım ve yol haritası: "HttpCom Haberleşme Katmanı – Tasarım ve Yol Haritası" belgesi.
Kod içindeki yorumlar İngilizce.

## Dosya yapısı
```
asl_testing/                 ÇERÇEVE (projeden bağımsız)
  __init__.py                kısa erişim: from asl_testing import Comm, EthernetChannel, Timing ...
  comm.py                    Comm: test tarafının tek giriş noktası
  bench.py                   Bench: istasyon (projeler, adaptörler, DUT, varsayılan kurallar); open / reset /
                             end_test / close; service(); paylaşılan bench (shared_bench)
  power.py                   Power: on / off / cycle; PsuPower, ManualPower (operatör), SwitchPower (röle, sim)
  manual.py                  Manual: step (popup / konsol), verify (Evet / Hayır, trace'e kontrol)
  node.py                    Node + @on: bench'in simüle ettiği birimler; senaryo test sonunda varsayılana döner
  marks.py                   @use_rules, @allow, @precondition (pytest ve unittest aynı)
  dut.py                     Dut: durum makinesi (OFF..OPERATIONAL), heartbeat, BIT, ensure, fazlar (PHASES)
  rules.py                   RuleEngine + hazır kurallar (Integrity, Periodic, Counter ...), Violation
  trace.py                   testin zaman çizelgesi (eylem, kontrol, hata, ihlal, durum), step()
  spec.py                    @spec: test tanımı (Level, Technique, Kind, Priority, Change)
  report.py                  RunReport: report.json (gereksinim, kapsam, suite, etki), test klasörleri
  pytest_plugin.py           pytest'i bilen tek modül: fixture'lar, marker'lar, faz sırası, kapı, kural kararı
  message/                   1. Mesaj modeli: ne gönderilir
    base.py                  BaseMessageStructure: init, validate/decode, pack, callout, varsayılanlar
    fields.py                FieldType hook'ları, Length/Counter/Checksum/Ascii
    endian.py                EndianMeta: endian="big" / "little" (mesaj ve özel tipler)
    signature.py             Signature: alan listesinden offset+mask, tek ID
    registry.py              Registry: aile başına kayıtlar, lookup, yer değiştirme kuralı
    timing.py                Timing(period, tolerance), Direction
    state.py                 RxState (HttpCom zamanı, yeni paket), TxState
  channel/                   2. Kanal: nereden gider
    channel.py               Channel (interface + protokol adı + framing), kanal tipleri, ChannelSet
    framing.py               Splitter, Envelope, Framing
  adapter/                   3. Adapter: baytlar cihaza nasıl taşınır
    base.py                  Adapter (send, receive; config / filtre isteğe bağlı), AdapterError, Received
  adapter/httpcom/               HttpCom'a ait her şey
    adapter.py               HttpComAdapter: mesaj akışı (send, receive), config ve filtre (kanal ya da mesajla),
                             HttpCom istekleri (post, get, read_config, write_config, read_filter, write_filter)
    protocols.py             Protocol (path, timeout, encode, decode, simulate); Ethernet / RS422 / 1553 tanımları
    filters.py               filtre hesapları (mesaj -> hattaki byte konumu, değer)
    fake.py                  FakeHttpComAdapter: HttpCom yerine bellekte (posted, inject)
  runtime/                   4. Çalışma zamanı: ne zaman ve nasıl taşınır
    transport.py             TX: envelope → adaptör; RX: `frames_of` (splitter, envelope)
    sink.py                  RxSink: adaptörün okuduğu paket → WireReceived → dispatch (adaptörün thread'inde)
    rx.py                    RxWatchdog: zaman aşımı, adaptörün okumadığı kanal uyarısı
    tx.py                    TxScheduler: send (kilit), periyodik gönderim, WireSent
    dispatcher.py            lookup + decode + olay, unknown listesi
    clock.py                 HttpComClock: tahmini HttpCom "şimdi"si
  events/                    5. Olaylar
    types.py                 mesaj ve hat seviyesi olaylar
    bus.py                   EventBus: abone başına kuyruk + thread
  services/                  6. Olay aboneleri
    comm_logger.py           CommLogger: gönderilen ve alınan paketlerin CSV kaydı
    errors.py                ErrorLog: HttpCom hataları, RX zaman aşımı, abone hataları (ayrı dosya)
    monitor/                 MonitorService: mesaj değerlerini zamanla izleme sayfası (canlı / CSV)
projects/
  example_project/           PROJEYE ÖZEL (ICD)
    header.py                ProjectBase (header, varsayılan kanal) ve aileler
    types.py                 Length16, Counter8, CRC16 ...
    settings.py              ENDIAN (projenin bayt sırası)
    channels.py              MyChannels
    framing.py               örnek EthHeader
    messages.py              mesaj sınıfları (dut_status / dut_cmd: örnek DUT)
    dut.py                   ExampleDut: mesajların DUT için anlamı
    sim_device.py            SimDevice: sim bench'in sahte cihazı (açılış, PBIT, IBIT)
    nodes.py                 MotorNode: örnek düğüm (motor_cmd'ye motor_status cevabı, heartbeat)
benches/                     istasyonlar: sim.py (FakeHttpComAdapter + SimDevice), demo.py (sim + MotorNode), lab1.py
examples/                    python -m examples.example (depo kökünden)
  usage/                     kullanım örnekleri: test_usage_pytest.py, test_usage_unittest.py (demo bench)
docs/DESIGN.md
```

Bağımlılık yukarıdan aşağıya: `pytest_plugin` → `bench` → `dut`, `rules`, `trace`, `comm.py` → `services` /
`runtime` → `events`, `adapter` → `message`, `channel`. `rules` ve `dut` yalnızca `events`'i bilir (Comm'u
bench üzerinden kullanır); `spec` ve `report` hiçbir katmanı bilmez. `projects/` `message`, `channel` ve
kendi DUT'u için `dut`'u kullanır.

## Katmanlar
```
pytest eklentisi fixture'lar (bench, comm, dut, rules), marker'lar (phase, rules, allow), faz sırası, rapor
Bench            istasyon: Comm'u kurar, reset / end_test; parçaları Comm'un yanında:
  Power/Manual   bench.power (PSU / operatör / sim), bench.manual (popup adımları ve sorular)
  Node           bench.node(ad): simüle birimler (olay yolu abonesi + kendi mesajları, koşu boyunca)
  Dut            cihazın durumu (olay yolunu dinler), güç bench.power ile
  RuleEngine     arka plan kuralları (olay yolunun bench'e ait tek abonesi), test sonunda karar
  Trace/Report   testin kaydı ve report.json
Test kodu        mesaj nesneleri + Comm (send, start/stop, on_receive, unknown)
Comm             katmanları kurar, open/close
TxScheduler      ne zaman gönderilir        RxSink     adaptörün okuduğunu işler; RxWatchdog: zaman aşımı
                                            Dispatcher registry ile eşleme, decode, olay
EventBus         olayları abonelere dağıtır (CommLogger, ErrorLog, test dinleyicileri, ileride simülasyon/UI)
Transport        kanal başına: envelope, splitter; baytları adaptöre verir / alır
Adapter          çekirdeğin gördüğü sözleşme: send / receive, reads / open(sink) / close (config, filtre isteğe bağlı)
  HttpComAdapter     HttpCom'a ait her şey: protokol tanımını seçer, config ve filtre, HttpCom istekleri (post / get, read_ / write_)
    Protocol     protokol tanımı: baytlar <-> HttpCom isteği / öğesi (encode, decode), URL yolu
```

## Adaptör
- Çekirdek ile cihaza giden sistem arasındaki sınır `Adapter` (`adapter/base.py`): `send(kanal, bayt)`,
  `receive(kanal)`. Config ve filtre isteğe bağlı; olmayan adaptörde `AdapterError`. HttpCom yerine başka bir sistem
  gelirse yeni bir adaptör yazılır; mesaj, kanal, framing, RX/TX ve testler değişmez.
- HttpCom'a ait her şey tek sınıfta: `HttpComAdapter` (`adapter/httpcom/adapter.py`). Üç bölüm: mesaj akışı (`send`, `receive`;
  Transport kullanır), config ve filtre (`get_config`, `set_config`, `get_filter`, `set_filter`, `clear_filter`,
  `add_filter(msg)`, `remove_filter(msg)`; test `comm.adapter` üzerinden kullanır), HttpCom istekleri (`post`, `get`,
  `read_config`, `write_config`, `read_filter`, `write_filter`; gerçek adaptörde yazılır). `get_` / `set_` kanal ya da
  mesaj alır; `read_` / `write_` HttpCom'a giden ham istektir (yol, interface).
- Gerçek HttpCom için `HttpComAdapter`'ın alt sınıfı yazılır: `super().__init__()`, `post`, `get` (eldeki `HttpClient` ile),
  gerektiğinde `read_` / `write_`. `FakeHttpComAdapter` aynı sınıftan türer, istekleri bellekte yapar.
- Önceki adlar: `HttpComClient` + `HttpComControl` + `FakeHttpComClient` -> `HttpComAdapter` + `FakeHttpComAdapter`; `comm.control` ->
  `comm.adapter`; `HttpComError` -> `AdapterError`; `httpcom/` -> `adapter/httpcom/`. `HttpComClock` aynı (HttpCom saatini anlatıyor).

## Protokol tanımları (`HttpComAdapter`)
- Kanal sadece protokolünün adını taşır (`Channel.protocol`: "ethernet", "rs422", "mil1553"; HttpCom yolları
  `ethernet`, `serials`, `mil1553`); HttpCom'a ait hiçbir şeyi
  import etmez. Tanımlar `HttpComAdapter`'dadır (`adapter/httpcom/protocols.py`, `HttpComAdapter.protocols`): yol, `encode`, `decode`,
  `simulate`. Ortak kod `Protocol` temel sınıfında bir kez; 1553 sadece 16 bitlik çeviriyi (`to_list`, `to_bytes`) ekler.
- `HttpComAdapter.send(kanal, bayt)`: tanımı seçer, `encode`, `post(yol, interface, gövde)`, cevaptan gönderim zamanı
  (`sent_time`). `receive(kanal)`: `get`, cevabın `messages` öğelerine `decode`, `isBufferOverflow` → `Polled(received,
  overflow)`. Gerçek HttpCom için sadece `post` ve `get` yazılır, ikisi cevap gövdesini döndürür; `FakeHttpComAdapter` aynı
  tanımları ve aynı cevap biçimini kullanır.
- HttpCom cevabı: `{"statusInfo": {status, code, message}, ...}`. POST'ta `timestamp` (µs), GET'te `messages` ve
  `isBufferOverflow`. 200 olmayan cevabı `HttpComAdapter.answer(status, gövde)` `AdapterError(status, code)` yapar;
  mevcut modül JSON'u nasıl verirse versin gerçek adaptör `post` / `get` içinde bunu çağırır.
- Taşma: HttpCom tamponu ring olarak tutar, GET boşaltır, taşınca sadece bayrak verir (silme isteği yok). RX thread'i uyarı
  loglar, `RxOverflow(kanal)` yayınlar (ErrorLog yazar), paketleri işlemeye devam eder.
- Gönderim zamanı: `Transport.send` → `(tel, zaman)`, `MessageSent.timestamp` (CSV log'da `httpcom_time`).
- Ayarın yeri: 1553 kelime sırası mesaj yapısına bağlı, kanalda (`Mil1553Channel(byte_order=...)`); HttpCom zaman birimi
  HttpCom'a bağlı, adaptörde (`HttpComAdapter(time_unit=...)`, varsayılan 1e-6: mikrosaniye).
- Protokol mesajı, signature'ı, envelope'u, splitter'ı ve zamanlamayı bilmez. Envelope TX'te `encode`'dan önce
  eklenir; splitter ve envelope RX'te `decode`'dan sonra çalışır (bugünkü gibi).
- İstek timeout'u: protokol tanımında (Ethernet ve 1553: 2 sn, RS422: 3 sn; HttpCom'un TX timeout'u + pay), ya da
  `HttpComAdapter(timeout=...)` ile hepsi için tek değer. `send` / `receive` süreyi `post` / `get`'e verir; gerçek adaptör
  süre içinde cevap yoksa `AdapterError` fırlatır. İstek tekrar denenmez. RS422 süresi baud'dan hesaplanmıyor (sabit).
- Ethernet ve RS422'nin HttpCom biçimi bugün aynı (`{"message": [baytlar]}`) ama ayrı sınıflar:
  biri değişirse diğeri etkilenmez.
- MIL-STD-1553 (`Mil1553Protocol`, `Mil1553Channel`): HttpCom paketi `[rt, subnet, word_count, word, word, ...]` listesi
  olarak taşır, ör. `[30, 1, 3, 0x0001, 0x3344, 0x1122]`. `rt`, `subnet`, `word_count` mesajın ilk alanlarıdır
  (projede `c_uint16`); protokol sadece mesaj baytlarını 16 bitlik değer listesine çevirir ve geri. Değerler
  kontrol edilmez. Tanıma bugünkü signature ile: `Signature("rt", "subnet")`.
  Her alan 16 bitlik sınırda başlamalı ve çift bayt olmalı; değilse bir kelime iki alanın parçasını taşır (kontrol yok).
  Kanalın `byte_order`'ı mesaj yapısının endian'ıyla aynı olmalı: little + "little" → 32 bit alanın düşük kelimesi önce,
  big + "big" → yüksek kelime önce; uyuşmazsa her değerin baytları ters gider (`30` → `7680`).
- Açık: Ethernet ve 1553 cevaplarının seri port ile aynı biçimde olduğu (belgelenmiş olan seri port).

## Kanal ve framing
- `Channel`: bir interface = interface numarası + protokol adı + `Framing`
  (alt sınıflar: `EthernetChannel`, `Rs422Channel`, `Mil1553Channel`; protokol adını belirler, 1553 `byte_order` ekler).
  IP, port, baud gibi fiziksel ayarlar kanalda yok. Eşitlik kimliğe göre: her kanal bir kez tanımlanır.
- `Framing(splitter, envelope)`, ikisi de isteğe bağlı; varsayılanları bir şey yapmaz.
  - Splitter: akış seviyesi; HttpCom'dan geleni paketlere böler.
  - Envelope: paket seviyesi; `on_send` ekler, `on_receive` çıkarır, kabul etmezse `None` (paket bilinmeyen olur).
- Proje kanallarını `ChannelSet` ile tanımlar (`project/channels.py`): isimleri verir, sınıf tanımlanırken bir
  interface'in iki kez kullanılmadığını kontrol eder. `Comm`'a verilmez.
- Kanal mesaja sınıf varsayılanı olarak verilir (`_channel = MyChannels.CONTROL`); nesne oluştururken verilmez.
- Bir interface'in tek kanalı var; gelen paketin kanalı her zaman bellidir. Envelope'u kabul etmeyen paket o kanalda
  unknown olur.
- Okunan kanallar: adaptöre `channels=` ile verilenler (RX mesajı olmasa da okunur, paketleri unknown olur); her
  kanal adaptörün kendi okuma thread'inde. Kanal içi paket sırası korunur; farklı kanalların olayları arasında sıra yok.
```
TX:  msg.pack() -> envelope.on_send -> adapter.send(kanal) [protocol.encode -> post(path, interface, timeout) -> sent_time]
RX:  HttpComRead-<kanal>: adapter.receive(kanal) [get(path, interface, timeout) -> items -> protocol.decode, overflow] -> RxSink: splitter -> envelope.on_receive -> Dispatcher
```

## Monitor (services/monitor)
- Ayrı bir servis; mevcut koda dokunmaz. Yerel bir web sayfası (sadece standart kütüphane, internet gerekmez).
  `MonitorService(comm, [ProjectBase], port=8050).start()` -> http://127.0.0.1:8050.
- Canlı: Tools > Start, `MessageReceived` / `MessageSent` olaylarına abone olur (Stop: abonelik kalkar).
  Offline: File > Import CSV (CommLogger dosyası); satırlar mesaj sınıfı adıyla çözülür. Testsiz açmak için:
  `python -m asl_testing.services.monitor projects.example_project.header:ProjectBase projects.example_project.messages`
  (mesaj sınıflarının modülü de verilir, sınıflar adla bulunur).
- Recorder her mesaj akışı (yön, sınıf, kanal, signature) için (zaman, ctypes görüntüsü) tutar; alan değerleri sadece
  görüntülenen sinyaller için, istendikçe çözülür. Alan yolları: `speed`, `comut[0]`, `cmd.startReq`; özel tiplerde `.val`.
- Sayfa: RX/TX ağacı (tık: alanlar ve son değerler; sağ tık: "Add all fields" / "Add to plot"; çift tık: ekle),
  sinyal başına ayrı renkte grafik, ortak zaman ekseni (10/30/60 s / All), Pause, imleçle değer okuma, tekerlek ile
  yakınlaştırma, sürükleyerek kaydırma, grafikte sağ tık ile kaldırma.
- Maliyet: canlı modda iki abonelik (olay başına ~2–3 µs); çözme sadece sayfa açıkken ve seçili sinyaller için.
- Açık: kayıtlar bellekte sınırsız birikir (uzun koşularda sınır gerekebilir); zaman ekseni bu bilgisayarın saati
  (HttpCom zamanı değil); değişken boylu mesajlarda CSV'den çözülen görüntüde kullanılmayan kısım sıfırdır.

## HttpCom yönetimi (comm.adapter)
- Mesaj akışından ayrı, dikine bir yol: test -> `comm.adapter` (`HttpComAdapter`: `get_config`, `add_filter`, ...) ->
  HttpCom istekleri (`read_config`, `write_filter`, ...). RX/TX thread'leri ve
  olaylar kullanılmaz; çağrı senkron, sonucu döner ya da istisna fırlatır (`AdapterError`). Her çağrı INFO loglanır.
- Hedef bir mesaj nesnesi ya da kanal; mesaj kendi kanalını verir. Kanalın protokol tanımının yolu (adaptörden) +
  interface'i HttpCom arayüzünü seçer.
- `get_config` / `set_config(**ayarlar)`, `get_filter -> (kind, groups)`, `set_filter(groups, kind)`, `clear_filter`.
- `add_filter(msg)` / `remove_filter(msg)`: filtreyi okur, mesajın signature byte'larını ekler/çıkarır, geri yazar.
  Konumlar hattaki konumlardır: kanal envelope'unun `offset`'i (mesajın önündeki byte sayısı) eklenir
  (`Envelope.offset`, varsayılan 0; örnek `EthHeader.offset = 8`).
- HttpCom'un config ve filtre istekleri (`read_config`, `write_config`, `read_filter`, `write_filter`) soyut değil
  (varsayılan `NotImplementedError`); mesaj akışı sadece `post` / `get` ile çalışır. FakeHttpComAdapter bunları saklar,
  gelen paketlere uygulamaz.
- Dikkat: ilk `add_filter` arayüzü "her şey geçer"den "sadece filtre geçer"e çevirir; aynı arayüzdeki
  filtreye eklenmemiş mesajlar artık gelmez.

## Kanala göre tanıma (signature'sız aile)
- Sınıfta açıkça `_signature = None` yazılırsa (aile ya da proje) RX mesajı sadece kanalından tanınır:
  anahtar `(kanal, None)`. Kanal başına en fazla bir RX mesajı (ikincisi çakışma hatası).
  `_signature` hiç yazılmamış bir proje eskisi gibi kalır: ona doğrudan bağlı RX mesajları kayda girmez.
- Sıra: önce bütün projelerde signature eşleşmesi, yoksa kanalın signature'sız mesajı. Böylece aynı kanalda
  sabit boylu mesajlar (ör. length = signature) ile tek bir değişken boylu mesaj birlikte çalışır.
- Kanal eşleştiği için doğrulamayı geçemeyen paket invalid olur (unknown değil). Değişken boyda boy length alanından.
- Sabit boylu mesajlarda length alanı signature olarak kullanılabilir (`Signature("length")`); boy her
  mesajda farklıysa ayrışırlar. Değişken boyda length kimlik olamaz.

## Yeni paket kontrolü
- `msg.has_new()`: son çağrıdan bu yana gelen geçerli paket sayısı (0: yok); çağrı sıfırlar.
  `rx_state.count` (toplam) ile son kontrol edilen değer (`_seen`) karşılaştırılır; kilit gerekmez, paket kaçmaz.
- `comm.wait_new(msg, timeout)`: yeni paket gelene kadar bekler; gelen paket sayısını ya da zaman aşımında 0 döner.
  Bir isteği göndermeden önce `msg.has_new()` çağrılır ki önceki paket cevap sanılmasın.

## Mesaj geçmişi (rx_history)
- Her RX nesnesi son N geçerli paketi sırayla tutar (`asl_testing/message/history.py`). Canlı nesne son paketi
  gösterir; tek yoklamada gelen aradaki paketler geçmişte kalır (B2).
- Kayıt (`Record`) `decode`'un nesneye yazdığı baytların aynısıdır; `MessageReceived.image` de aynı baytları taşır.
  Kayıtlar değişmez; `snapshot()` ayrı, kayıtsız bir nesne verir.
- Okuma veriyi tüketmez: her okuyan kendi `mark()`'ını tutar (B6). `has_new` / `wait_new` aynen kalır.
- `comm.wait_for` / `history.wait_for` kilit + koşul değişkeniyle bekler, yeni kayıtta uyanır (5 ms yoklama yok).
  Koşul her kaydın snapshot'ında, yeni kayıtlar için bir kez çalışır.
- Kapasite: sınıfta `_history` (varsayılan 64), nesnede `history=`. Dolunca en eski düşer, `dropped` artar, ilk
  taşmada bir kez WARNING. Geçmiş `RxState` içinde olduğu için nesne yeniden oluşturulunca boşalır.
- `seq` bütün mesajlar için tek sayaçtır (`itertools.count`, GIL altında atomik); aynı zaman damgalı paketlerin
  sırası buradan anlaşılır. HttpCom listesinin kronolojik olduğu varsayılıyor, doğrulanmalı.
- TX geçmişi yok (yüksek frekanslı periyodik gönderim kapasiteyi doldurur); gerekirse aynı yapıyla eklenir.

## Son paketin zamanı (mesaj üzerinden)
- `msg.rx_timestamp`: HttpCom'un bildirdiği geliş zamanı (saniye).
- `msg.rx_host_time`: paketin bu bilgisayarda alındığı tarih-saat (`time.time`).
- `msg.rx_age`: son paketten bu yana geçen saniye (bu bilgisayarın saati).
- Paket gelmediyse ya da mesaj TX-only ise `None`. `rx_` öneki, ICD'deki `timestamp` gibi alanların
  property'yi gölgelememesi için. Belirli bir paketin zamanı için olaydaki `ev.timestamp` / `ev.host_time` kullanılır.

## Olaylar
- Mesaj seviyesi (değişmedi): `MessageReceived`, `MessageSent`, `InvalidReceived`, `UnknownReceived`
  (`raw` = mesaj byte'ları, envelope çıkarılmış).
- Hat seviyesi: `WireReceived` (hattan gelen her paket, envelope dahil; mesaj eşleşmesinden önce) ve
  `WireSent` (hatta giden paket). Abonelik: `comm.subscribe(WireReceived, handler)`.
- Bir paket için önce hat seviyesi, sonra mesaj seviyesi olay yayınlanır.

## Loglama
- Genel log: her modül standart `logging` ile kendi logger'ına yazar (`logging.getLogger(__name__)`,
  ör. `asl_testing.runtime.rx`). Altyapı handler eklemez; kayıtların nereye gideceğini test tarafı bir kez
  ayarlar (ör. `logging.basicConfig(filename=...)`). Ayar yoksa WARNING ve üstü konsola düşer.
- Altyapının yazdıkları: HttpCom send/poll hatası ERROR (traceback ile), abone exception'ı ERROR,
  RX zaman aşımı / invalid / unknown paket WARNING, open/close, listen, periyodik başlat/durdur,
  RX geri geldi INFO, her gönderilen/alınan mesaj DEBUG.
- `Comm(..., logger=x)`: tüm parçalar (bus, RX, TX, dispatcher) `x`'e yazar. `x`'in `debug`, `info`, `warning`,
  `error`, `exception` metotları olması yeterli (standart olmayan logger için küçük adaptör).
  Alternatif: mevcut logger'a yönlendiren bir `logging.Handler` kök logger'a eklenir; o zaman her şey oraya gider.
- Mesaj geçmişi (`CommLogger`, CSV) log değil veri; ayrı servis olarak kalır.
- `ErrorLog` event tabanlı, ayrı dosya. Kendi logger'ı (`asl_testing.errors`) genel loga iletmez (tekrar olmasın);
  abone hataları için bus logger'ına da handler ekler. Comm'a özel logger verilse de çalışır
  (o durumda abone hataları o logger'a gider, bu dosyaya değil).

## Thread modeli
- RX: adaptörün kanal başına 1 okuma thread'i (`HttpComRead-<kanal>`: GET, `RxSink` ile `WireReceived` ve dispatch,
  adaptörün `poll_interval`'i kadar bekle; `manual=True` ise yok) ve frame'de 1 denetçi (`RxWatchdog`: RX zaman
  aşımları, adaptörün okumadığı kanal için bir kez hata). Frame'in kendi RX thread'i yok (tasarım 7, adım 5).
  Cevap vermeyen bir kanal diğerlerini ve zaman aşımı kontrolünü bekletmez. `HttpComClock` bütün okuma thread'lerinden
  güncellenir, kendi kilidi var. `comm.close()` cevap bekleyen bir GET'i en fazla timeout kadar bekler.
- TX: periyodik mesajı olan kanal başına 1 thread (`Tx-<kanal>`), kanalın ilk `comm.start(msg)`'inde açılır; her
  kanalın kendi tablosu ve uyandırma olayı var. POST'u takılan bir kanal diğerlerinin periyodik gönderimini durdurmaz.
  Kanal kaydını (tablo, thread) küçük bir iç kilit korur: aynı kanal için iki thread açılmaz; gönderimde alınmaz.
  `comm.close()` cevap bekleyen bir POST'u en fazla timeout kadar bekler. Abone başına 1 thread. Mesaj başına thread yok.
- Gönderim mesajın kilidi (`RLock`) altında: kancalar, counter, checksum, byte, HttpCom isteği, `after_send`. Aynı mesajın
  iki gönderimi (test ve periyodik) birbirini bekler; farklı mesajlar beklemez.
- `HttpComAdapter` aynı interface'e bir anda tek POST gönderir (`(yol, interface)` başına kilit, sadece POST çevresinde);
  farklı interface'ler birbirini beklemez. GET kilit almaz. Kilit sırası: mesaj -> interface.
- `decode` yeni durumu ayrı tamponda hazırlayıp nesneye tek kopyayla yazar: tek alan okuması eski ya da yeni
  paketi görür, yarım değer görmez (B1). Birden fazla alan için `msg.snapshot()`.
- `pack` özel alanları (length, counter, CRC) nesnenin bir kopyasında hesaplar ve baytları o kopyadan üretir;
  nesneye sadece hook'un değiştirdiği özel alanlar geri yazılır (B9–B11).
- Bu koruma GIL'e dayanır (B13); free-threaded Python'da geçerli değildir.
- Periyodik gönderimde bir sonraki zaman `due + period`: periyot birebir tutar, geç kalınan gönderim telafi edilir.
  (Bir süre `gönderimin başladığı an + period` denendi; asıl sorun Windows saati ve HttpCom alım tamponuydu, geri alındı.)
- Windows'ta zaman: `time.monotonic()` 3.12 ve öncesinde 15,6 ms adımlı (GetTickCount64), uyuma da varsayılan olarak
  15,6 ms'ye yuvarlanır. TX `time.perf_counter()` kullanır; `Comm.open` `runtime/timer.py` ile `timeBeginPeriod(1)`
  çağırır, `close` geri verir (birden fazla Comm sayılır). 15,6 ms adımlı saatle `due + period` her uyanışta 3
  gönderimi peş peşe yapıyordu; yüksek çözünürlüklü saatle bu kalktı.
- HttpCom alım tamponu: iki GET arasında gelen paketler tampona sığmazsa HttpCom `isBufferOverflow` verir (`RxOverflow`).
  Yüksek hızlı RX'te `Comm(poll_interval=...)` küçültülür ya da HttpCom tampon boyutu büyütülür.
- ctypes nesneleri hash'lenemez: scheduler tablosu ve zaman aşımı kümesi `id(msg)` ile tutulur.

## Mesaj katmanı (özet)
- Hiyerarşi: BaseMessageStructure -> Proje -> Aile (`_signature`, kendi Registry'si) -> mesaj sınıfı -> nesne.
- Bayt sırası (`message/endian.py`): `BaseMessageStructure` ve `FieldType`'ın metaclass'ı `EndianMeta`.
  `endian="big"` verilen sınıfa `BigEndianStructure` tabanını ekler ve uygun metaclass'ı seçer (big metaclass
  little olandan türediği için çakışma olmaz, ikinci kök sınıf gerekmez). Varsayılan little; alt sınıflar
  tabanlarının sırasını alır. Değer projede tek yerde (`settings.py: ENDIAN`), proje sınıfı ve proje özel tipleri
  `endian=ENDIAN` ile alır. ctypes iç içe `Structure`'ı çevirmediği için mesaj, sırası farklı bir özel tipi
  tanımlanırken `TypeError` ile reddeder (K3). Python 3.13 ve 3.14'te denendi.
- Yerleşim: `BaseMessageStructure` ve `FieldType`'ta `_pack_ = 1` ve `_layout_ = "ms"`. `_pack_` 3.14'te sadece MSVC
  kurallarıyla geçerli (`gcc-sysv` ile `ValueError`); açıkça yazılmazsa Windows dışında uyarı verir, 3.19'da hata
  olacak. 3.13 `_layout_`'u yok sayar. Fark yalnız karışık tipli bit alanlarında (Linux'ta 3.13 ile 3.14 farklı);
  bit grubu tek tiple yazılır.
- İsimlendirme: `_x_` sadece ctypes; sınıf ayarları `_x`; nesne bilgisi alt çizgili, dışarıya property.
  Çerçeve kodu her zaman alt çizgili bilgiyi kullanır (ICD alan adlarıyla çakışmaz).
- `decode(raw, timestamp)`: HttpCom zamanı `rx_state.timestamp`'e yazılır (ctypes alanı değil).
- `_defaults` + `initialize()`; alan tipi hook'ları; `msg.on_send` (pack içinde, checksum'dan önce).
- Alan tipi hook'ları: `on_init`, `on_send` (pack içinde), `on_receive` (doğrulama), `after_send`
  (TX katmanı, HttpCom isteği başarılı olunca, gönderim kilidi altında; HttpCom hatasında çağrılmaz).
  Olaylar gönderilen değeri taşır (sıfırlamadan önce).
- Aynı byte'ı paylaşan bitler tek bir özel tipte toplanır (örnek `CmdByte`): ilk değerler `on_init`'te,
  bir kez gidecek istek biti `after_send`'de sıfırlanır. Erişim `msg.cmd.startReq`; bu tipte `.val` yok,
  `_defaults` kullanılmaz.
- `msg.on_receive` (RX thread'inde) ve `comm.on_receive` (kendi thread'inde) ikisi de var; hangisinin
  kalacağı açık.

## CRC ve değişken boy
- CRC header'da değil: her mesaj tanımı CRC'yi (`ChecksumType`) son alan olarak ekler.
- Kablodaki paket = gövde + CRC. Sabit boylu mesajda gövde CRC'ye kadar olan kısım, paket = `bytes(self)`.
- Değişken boylu mesaj: `_variable_size = True`. ctypes yapısı max boydur; gerçek boy length alanındadır.
  - RX: paket ≥ length, length ≤ max; CRC `raw[L-T:L]`'den okunur; decode gövdeyi başa, CRC'yi CRC alanına
    yazar, kullanılmayan kısmı sıfırlar.
  - TX: mesaj `body_size()`'ı override eder (ör. `entries.offset + count * 4`); length = gövde + CRC,
    CRC gövde üzerinden hesaplanır, paket gövde + CRC olarak gider.
- Olaylar iki kopya taşır: `raw` (kablodaki paket, loglanır) ve `image` (ctypes yapısı, `snapshot()` için).

## Registry
- `all`, `dispatch` (`(channel, signature_id) -> nesne`, sadece RX), `channels` (dispatch'ten),
  `periodic_rx` (zaman aşımı). Periyodik gönderim `comm.start` ile başlar.
- Aynı sınıf + channel + signature + yön ile yeniden oluşturulan nesne eskisinin yerini alır;
  eskisi tüm listelerden çıkar, `_registered = False` olur, scheduler onu tablodan düşürür.
- Farklı sınıf aynı channel + signature ile RX'e girerse `ValueError`.

## Açık konular (esnek bırakıldı)
- HttpCom GET JSON biçimi, data kodlaması, timestamp birimi -> sadece `adapter/httpcom/` değişir.
- HttpCom toplu/periyodik gönderim desteği -> sadece TX katmanı değişir.
- `msg.on_receive` kalacak mı.
- Aynı channel'ı paylaşan ailelerde bir paket iki ailenin signature'ıyla eşleşebilir (ilk aile kazanır).
- `Counter8` 16 bitlik alanda tutuluyor; ICD ile kontrol edilmeli.
- Unknown paket WARNING olarak loglanıyor; `listen` edilen kanalda beklenen paketler için seviye düşürülebilir.
- Her mesajın genel loga DEBUG yazılması (CSV ile tekrar) kalacak mı.
- HttpCom filtresi: arayüz (kanal) başına; kısmi bit maskeli signature byte'ını HttpCom'un
  destekleyip desteklemediği; config alan adları/tipleri (doğrulama yok); gerçek HTTP gövdeleri; seri akışta filtre
  konumunun anlamı; okuma-ekleme-yazma tek işlem değil (aynı anda iki thread add_filter çağırırsa biri kaybolabilir);
  alım tamponunu boşaltma (clear) RX thread'iyle yarış yüzünden eklenmedi.
- Aynı kanalda signature'sız iki RX mesajı desteklenmiyor (gerekirse projenin tanıma fonksiyonu ile).
- Length = signature olan sabit boylu mesajlarla değişken boylu (kanala göre) bir mesaj aynı kanaldaysa, değişken
  paketin boyu sabit bir mesajın boyuna eşit olduğunda paketi sabit mesaj alır (signature önce denenir; CRC de
  tutabilir). Bu boylar çakışmamalı ya da signature'a ayırt edici başka bir alan eklenmeli.
- Periyodik gönderimde `after_send` yarışı (B12): `with msg.locked_update():` ile çözüldü. `locked_update()` mesajın
  kilidini döndürür (ek API yok; `update(...)` fonksiyonu, yol önbelleği ve erteleme eklenmedi: blok kısa tutulur).
  Düz yazmada test thread'i biti pack ile after_send arasında yazarsa sıfırlama bu değeri siler.
- **RX doğrulamada kilitlenme (K1, çözüldü):** değişken boylu mesajda uzunluk alanı checksum boyundan küçük
  gelince RxPoller thread'i ölüyordu. Artık `LengthType.on_receive` alt sınırı (`min_length`) kontrol ediyor,
  `validate()` hook istisnasında `False` dönüyor, RX döngüsü tek paketteki hatayı loglayıp devam ediyor.
  Ayrıntı: `KNOWN_ISSUES.md` → K1. Paketin sonundaki fazla baytlar (K2) hâlâ karar bekliyor.
- Sonraki fazlar: sinyal geçmişi + UI köprüsü, CAPL benzeri SimulationNode (on_message, on_timer).

## Yapılabilecekler (olası iyileştirmeler)
Zorunlu değil; ihtiyaç olursa ele alınacak fikirler.

- **`after_send` yarışını daraltmak (B12):** `after_send` hook'ları da `on_send` gibi gönderilen paketin kopyasında
  çalışır; değişiklik canlı nesneye **bit bit** uygulanır: bir bit, gönderildiği değerden bu yana canlı nesnede
  değişmediyse hook'un sonucu yazılır, değiştiyse (test thread'i arada yazdı) canlı değer korunur.
  - `startReq=1` gitti, kimse dokunmadı → 0'lanır; `startReq=0` gitti, test arada 1 yazdı → 1 kalır, sonraki
    pakette gider; aynı bayttaki başka bitler (`mode`) korunur.
  - Maliyet: `_sent()` içinde ~15 satır + test; yeni API yok, proje tipleri değişmez.
  - Kısıtlar: pencere tamamen kapanmaz (okuma ile yazma arasında birkaç Python işlemi kalır; bugün tüm HttpCom isteği
    süresince açık); aynı değerin yeniden yazılması (1 → 1) ayırt edilemez, iki istek tek pakette birleşir;
    hook'un nesneye eklediği Python özellikleri (`msg.foo`) korunmaz, sadece alan değerleri geri yazılır.
  - Alternatif: "bir sonraki gönderimde bir kez" yardımcısı (`msg.once(...)`); istek TX thread'inde uygulanıp geri
    alınır, yarış yapısal olarak kalkar ama yeni API gerektirir.

## Tasarım 1: mesaj başına kilit ve `update()` (büyük kısmı uygulandı)

> **Durum:** mesaj başına kilit (`msg._lock`, `RLock`) ve `with msg.locked_update():` uygulandı. Ayrı bir
> `update()` fonksiyonu ve kilitli periyodik mesajın ertelenmesi eklenmedi (sade API tercihi). Aşağıdaki metin
> tasarım anındaki halidir.

**Sorun.** Periyodik gönderimde paketi TX thread'i hazırlıyor, test thread'i aynı mesaja yazıyor.
- Birbirine bağlı iki alan (`speed`, `mode`) ayrı ayrı yazılırken paket araya girerse yarım güncellenmiş içerik gider
  (CRC tutarlı, içerik karışık).
- B12: test `startReq=1` yazdığında gönderim ile `after_send` arasına denk gelirse `after_send` isteği gönderilmeden siler.

**Tasarım.** Her mesaj nesnesinin bir kilidi (`RLock`) var; bayrak, bekleyen listesi, gölge tampon yok.

| İşlem | Kilidi ne kadar tutar |
|---|---|
| TX gönderim döngüsü: kancalar → kopya → hesap → POST → `after_send` | Bir gönderim süresi (bir HttpCom isteği) |
| `msg.update(...)` | Sadece alanları yazarken |

```python
motor.update(speed=500, mode=2)
motor.update(startReq=1)                            # istek kaybolmaz; bir sonraki pakette gider
motor.update({"cmd.startReq": 1, "cmd.mode": 2})    # iç içe alan: nokta ile, sözlük olarak
```

- Alanlar adıyla yazılır; karşılaştırma yok, aynı değeri yazmak da istek sayılır.
- Değer atama `_defaults` ile aynı kural: hedef `FieldType` ise `.val`'e yazılır.
- `update` döndüğünde değerler canlı nesnededir.
- B12: `update` ile `after_send` aynı kilidin içinde; `update` ya gönderimden önce (değer bu pakete girer) ya
  `after_send`'ten sonra (bir sonraki pakete kalır) olur. İstek gönderilmeden silinmez.
- Bedel: `update`, aynı mesaj o an gönderiliyorsa en fazla bir gönderim süresi bekler. TX thread'i `update` yüzünden
  sadece alan yazma süresi kadar bekler. Kilit mesaj başına; diğer mesajlar etkilenmez.
- Kilitlenme yok: `update` kilidin içinde başka kilit almaz; TX'te sıra her zaman genel gönderim kilidi, sonra mesaj
  kilidi. `RLock` olduğu için kanca içinden aynı mesajın `update`'i kilitlenmez.

**Kapsam dışı.**
- Düz yazma (`motor.speed = 5`) kilitsiz kalır: CRC tutarlılığını `pack()`'teki kopya sağlar; alanlar arası tutarlılık
  ve B12 koruması yoktur. Kural: birbirine bağlı alanlar ve istek bitleri `update` ile yazılır.
- RX `decode` kilit almaz (tek kopyayla yazıyor). Alsaydı iki yönlü (`BOTH`) mesajda RX thread'i TX'in HttpCom isteğini beklerdi.
- Kanca içinde başka bir mesajı `comm.send` ile göndermemek.

**Tahmini maliyet.** `message/base.py` ~20 satır (`RLock`, `update`), `runtime/tx.py` ~3 satır (gönderim döngüsü
`with msg._lock:`), testler ~80 satır, dokümanlar ~30 satır.

**Değerlendirilen alternatifler.**
- Sadece `update` + kopya için kısa kilit (B12'yi kapatmaz).
- Bayrak + bekleyen değerler sözlüğü (B12'yi kapatır; `update` beklemez ama değer canlı nesneye gönderim bitince geçer,
  ek durum tutar).
- Gölge tampon + XOR ile birleştirme (aynı değerin tekrar yazılmasını göremez; daha fazla mekanik).

**Kararlar (sonradan verildi, aşağıda "Tasarım 1'e eklenen kararlar").**
1. İsim `update`; aynı adlı ICD alanı sınıf tanımında hata verir.
2. İç içe alanlar noktalı sözlükle, yol önbellekli; blok biçimi de var.
3. `snapshot()` sadece TX yönü olan mesajda kilit alır.

**`snapshot()` ve kilit.** `bytes(self)` tek bir bellek kopyası ve GIL altında yapılıyor; bir Python thread'inin tek
bir alan yazması da tek adım. Bu yüzden snapshot hiçbir zaman yarım yazılmış bir alan görmez ve `decode` ile her zaman
tutarlıdır (`decode` de tek kopyayla yazıyor). Görebileceği tek tutarsızlık başka bir thread'in **birden fazla alanlık**
bir `update`'inin ortası. Bu sadece aynı TX mesajını iki ayrı thread kullanırken olur.
- Kilit alırsa: `update`'in yarısını hiç görmez. Bedel: o mesaj o an gönderiliyorsa en fazla bir gönderim süresi bekler.
  Sadece RX olan mesajları TX hiç kilitlemediği için onlarda beklemez.
- Almazsa: bekleme yok; aynı mesajı tek thread yazıyorsa (normal kullanım) fark yok.
- `Record.snapshot()` (geçmiş) ve `event.snapshot()` değişmeyen baytlardan kopyalar; kilit gerekmez.
- Free-threaded Python'da (GIL yok, B13) tek kopyanın atomikliği garanti değildir; o durumda kilit şart olur.

## Tasarım 2: HttpCom sürücü katmanı (kısmen geçersiz)

> **Durum:** sürücü katmanının yerini `Adapter` / `HttpComAdapter` yapısı aldı (interface kilidi, HttpCom cevap biçimi,
> `AdapterError`). Kalan fikirler ertelendi: istek süresi ölçümü ve performans istatistikleri (`comm.stats()`),
> `TxLate` gecikme uyarısı, eşzamanlı istek sınırı. Aşağıdaki metin tasarım anındaki halidir.

**Bugün HttpCom'a kim istek atıyor.**

| Kim | Thread | İstek | Sıra |
|---|---|---|---|
| Periyodik gönderim | TX | POST | `TxScheduler._send_lock` |
| `comm.send` | Test | POST | Aynı `_send_lock` |
| `comm.on_receive` işleyicisinden `comm.send` | Abone | POST | Aynı `_send_lock` |
| Alım yoklaması | RX | GET, kanal başına, sırayla | Kendi içinde sıralı; TX ile aynı anda gidebilir |
| `comm.control` (config, filtre) | Test | GET / POST | Sırasız; TX ve RX ile aynı anda gidebilir |

TX gönderimleri kendi aralarında sıralı; RX yoklaması ve kontrol çağrıları bu sıranın dışında. HttpCom'a aynı anda en fazla
bir POST, bir RX GET'i ve bir kontrol isteği gidebiliyor; HttpCom'un eşzamanlı istekleri nasıl karşıladığı bilinmiyor.
RX döngüsü `poll_interval`'i turu bitirdikten sonra bekliyor: tur = aralık + (kanal sayısı × GET süresi)
(3 kanal, 2 ms → 16 ms, ~190 GET/s). HttpCom yavaşladıkça yoklama aralığı da uzar.

**Tek thread TX kapasitesi (ölçüm, sahte HttpCom 2 / 5 ms gecikmeyle).** Kapasite ~1 / istek süresi. Aşılınca periyotlar
uyarısız uzuyor (2 ms'de 3 mesaj × 5 ms: 200 yerine 152 paket/s; 5 mesaj × 5 ms: 91). Geride kalınca
`sonraki = önceki + periyot` kuralı kaçanları peş peşe göndermeye çalışıyor.

**Tasarım.** `HttpComDriver`, `HttpComClient` ile aynı arayüzü sunar ve gerçek istemciyi sarar; Transport ve HttpComControl değişmez,
`Comm` istemciyi sürücüyle sarar. Sorumlulukları:
1. Eşzamanlılık kuralı tek yerde: sınırsız (bugünkü) / tek istek (giden istek bitmeden diğeri gitmez) / en fazla N
   (semafor). HttpCom ölçülene kadar ayarlanabilir; varsayılan bugünkü davranış.
2. HttpCom düzeyinde bildirimler: istek hatası (`LinkError` tek kaynaktan), HttpCom yavaşladı / düzeldi, bağlantı koptu /
   geldi, TX gecikmesi (`TxLate`). Her istek için olay yok; sayaçlar ve süre istatistikleri `driver.stats`'ta.
3. HttpCom'un cevabı: `post` cevabı döndürür, sürücü protokolden bağımsız `HttpComAck(ok, httpcom_time, ham_cevap)`'a çevirir;
   `MessageSent` bunu taşır, başarısız onay gönderilmedi sayılır. Protokole özel kısım (ör. 1553 durum kelimesi)
   gerekirse protokolün isteğe bağlı bir metoduyla okunur.
4. İleride: bağlantıyı açık tutma, yeniden bağlanma, yeniden deneme, HttpCom destekliyorsa tek GET'te çok interface.

**Tek istek kuralının bedeli.** RX yoklamaları aynı sıraya girer ve TX kapasitesinden yer (yukarıdaki ~190 GET/s).
Seçilirse ya öncelik gerekir (TX, RX yoklamasının önüne geçer; kilit yerine öncelikli sıra) ya da daha seyrek / toplu
yoklama.

**Tasarım 1 ile ilişkisi.** Kilit sırası: mesaj kilidi → `_send_lock` → sürücü kilidi (en içte, içinde başka kilit yok;
kilitlenme olmaz). Sürücü sıraya koyarsa TX bir RX isteğini bekleyebilir; mesaj kilidi ve `update` beklemesi o kadar
uzar (birkaç ms).

**Tahmini maliyet.** `httpcom/driver.py` ~80 satır, yeni olaylar ~15, `comm.py` ~5, testler ~120. API gelince `HttpComAck` ~30;
gerekirse öncelikli sıra ~40.

**Sıra.** (1) Sürücüyü sarmalayıcı olarak eklemek: ayarlanabilir eşzamanlılık (varsayılan sınırsız), süre ölçümü,
sorun bildirimleri; davranış değişmez, HttpCom ölçülebilir hale gelir. (2) Ölçümden sonra tek istek / öncelik kararı ve
cevap biçimi.

**TX zamanlaması için ayrıca.** (a) Gecikme algılama: gönderim periyodun belli oranından fazla geç kalırsa uyarı ve
`TxLate` (~10 satır). (b) Geride kalınca kaçan periyotları peş peşe göndermek yerine takvimi şimdiye kaydırmak: denendi, geri alındı
(periyot tam tutmuyordu; asıl sorun saat ve RX tamponuydu).

**Açık sorular (HttpCom).** Eşzamanlı istekleri kabul ediyor mu / sıraya mı koyuyor / hata mı veriyor? Bir GET ile birden
fazla interface okunabiliyor mu? POST cevabında durum, HttpCom zamanı, istek numarası var mı?

**Tasarım 1'e eklenen kararlar.** Blok biçimi aynı isimle: `msg.update(a=1)` alanları yazar; `with msg.update(): ...`
blok boyunca kilitler. Blok kuralları: kısa tutulur; içinden `comm.send` çağrılabilmesi için `tx.py`'de kilit sırası
önce mesaj kilidi sonra `_send_lock` olur.

**Karar: blok kısa tutulur ve TX bütün haberleşmeyi bekletmez.**
- Kural: blok mümkün olduğunca kısa; içinde `sleep`, `wait_new`, `wait_for`, HttpCom'a giden çağrı olmaz.
- Erteleme: TX thread'i periyodik bir mesajın kilidini beklemeden dener (`acquire(blocking=False)`). Doluysa o mesajın
  zamanını kısa bir adım ileri alır (ör. 1 ms, periyottan uzun olmamak üzere), `_send_lock`'u hiç almadan diğer
  mesajlarla devam eder. Böylece uzun bir blok sadece kendi mesajını geciktirir; diğer periyodik mesajlar ve RX etkilenmez.
- Ertelenen mesaj periyodundan fazla geç kalırsa TX gecikme uyarısı (`TxLate`, Tasarım 2) verilir; blok sorunu sessiz kalmaz.
- Tek seferlik `comm.send` (test ya da işleyici thread'i) kilidi bekleyerek alır: isteği yapan thread'in kendisi bekler.
- Maliyet: `tx.py`'de ~6 satır (deneme, erteleme), test: uzun blok sürerken diğer periyodik mesajın gecikmemesi.

**Karar: `update` biçimleri ve iç içe alanlar.**
- Argümanlı biçim: `msg.update(speed=500)` ve iç içe alanlar için noktalı sözlük
  `msg.update({"speed": 500, "cmd.mode": 2})`. Noktalı yol, sınıf ve yol başına bir kez bölünüp önbelleğe alınır
  (`functools.lru_cache`); alan arama ve `FieldType` kontrolü her çağrıda yapılır, yanlış ad `AttributeError` verir.
- Blok biçimi: `with msg.update(): msg.cmd.mode = 2`. En hızlısı; ama düz atama olduğu için yanlış alan adı hata vermez
  (nesneye yeni bir Python özelliği eklenir), bugünkü düz yazmayla aynı.
- Ölçüm (`speed` + `cmd.mode` birlikte, yazma başına): düz atama kilitsiz 0,17 µs; blok 0,32 µs; noktalı sözlük yol
  önbellekli 0,81 µs; iç içe sözlük `{"cmd": {"mode": 2}}` 1,02 µs; noktalı sözlük önbelleksiz 1,11 µs. Hepsi bir HttpCom
  isteğinin (ms) binde birinden az; seçim kullanım ve güvenlik için. `snapshot()` sadece TX yönü olan mesajda kilit alır; RX'te `decode`
tek kopyayla yazdığı için gerekmez. `pack()`'teki kopya ve seçerek geri yazma kalır: düz yazmalar kilitsiz olduğu için
CRC tutarlılığını onlar sağlar.

## Tasarım 3: kanal başına thread ve kilitler (uygulandı)

> **Durum:** kanal başına RX thread'i (`Rx-<kanal>`) ve watchdog (`RxWatchdog`), periyodik mesajı olan kanal başına
> TX thread'i (`Tx-<kanal>`), interface başına POST kilidi uygulandı. Aşağıdaki metin tasarım anındaki halidir.

Amaç: cevap vermeyen ya da yavaş bir interface diğerlerini bekletmesin. Kanal ile interface bire bir eşleşir;
"kanal başına" ile "interface başına" aynı anlamdadır.

**Thread'ler.**

| Thread | Sayı | Görevi | Ne zaman açılır |
|---|---|---|---|
| `Rx-<kanal>` | Dinlenen kanal başına 1 | GET → decode → dispatch → `poll_interval` bekle | Denetçi, kanalda RX mesajı görünce ya da `listen` edilince |
| `RxWatchdog` | 1 | Yeni kanalların RX thread'ini başlatır; RX zaman aşımlarını kontrol eder | `comm.open()` |
| `Tx-<kanal>` | Periyodik mesajı olan kanal başına 1 | O kanalın periyodik mesajları (kendi tablosu, kendi uyandırma olayı) | O kanalda ilk `comm.start(msg)` |
| Test thread'i | — | `comm.send()` | — |

Zaman aşımı kontrolü tek bir denetçide: kanal thread'i isteğinde takılıyken kendi mesajlarını kontrol edemez.
Yoklama sabit aralıkla (`poll_interval`); denetçi de aynı aralıkla döner.

**Kilitler: her biri koruduğu şeye ait, aynı işi yapan iki kilit yok.**

| Kilit | Sahibi | Kapsadığı iş |
|---|---|---|
| Mesaj kilidi (`RLock`) | Her mesaj nesnesi | Paketleme (kancalar, sayaç, CRC) → envelope → istek → `after_send` |
| Interface kilidi | `HttpComClient` (`(yol, interface)` başına) | Yalnızca POST (HttpCom'un ezme kuralı) |
| Yaprak kilitler | `HttpComClock`, `FakeHttpComClient` tamponu, geçmiş, olay yolu | Tek bir veri yapısı; içinde başka kilit alınmaz |

- Sıra: mesaj → interface → yaprak. Ters sırada alınan kilit yok, kilitlenme yok.
- Kanal kilidi yok. Mesaj tutarlılığını mesaj kilidi, ezmeyi interface kilidi sağlar; kanal kilidi bunların ikisini
  birden, daha kaba yapan bir kilit olurdu (aynı kanaldaki iki mesaj birbirinin kancasını beklerdi). Bir interface'in
  tek kanalı olduğu için kanal kilidi interface kilidiyle aynı kapsamdadır.
- Yalnızca interface kilidi yetmez: paketleme ve `after_send` kilidin dışında kalır; aynı mesajın iki gönderimi
  aynı sayacı alabilir, paketler ters sırada gidebilir, `after_send` başka thread'in isteğini silebilir (B12).
- RX'te mesaj kilidi yok: bir mesaja sadece kendi kanalının RX thread'i yazar (tek kopyayla). GET'i de sadece o
  thread atar; kilit gerekmez.
- `update()` ve kilitli periyodik mesajın ertelenmesi (Tasarım 1) sonra eklenir; aynı mesaj kilidini kullanır.

**Envelope ve kilit (tasarım ihtiyacı).** Envelope paketi değiştirmez; verilen baytlardan yeni bayt üretir. Durum
tutmayan envelope'u (sabit başlık, pakete göre hesaplanan uzunluk ya da başlık CRC'si; bugünkü `EthHeader`) aynı
kanaldaki iki mesaj aynı anda çağırabilir, kilit gerekmez. Kanal genelinde değişen bir değer tutan envelope farklıdır:

- Örnek: her pakette bir artan sıra numarası yazan başlık (`self.seq += 1`). Kanal kilidi olmadığı için aynı
  kanaldaki iki mesaj (test thread'inden `comm.send` ve periyodik TX) `on_send`'i aynı anda çağırabilir; ikisi de
  aynı değeri okuyup aynı numarayla gönderebilir. Mesaj kilidi bunu önlemez (iki mesajın kilidi ayrı).
- Numara tekrar etmesin yeterliyse: kilit envelope'un içinde (`on_send` içinde oku-artır-yaz). Altyapıda değişiklik yok.
- Numara gönderim sırasıyla kesin artmalıysa: numaranın verilmesi ile POST aynı kilit altında olmalı; envelope içi kilit
  yetmez (6'yı alan, 7'yi alandan sonra POST edebilir). Bu durumda o kanalın gönderimleri sıraya girmeli.
  Öneri: `Envelope.ordered = True` işareti; TX katmanı böyle bir envelope'un kanalında envelope + `client.send`'i
  kanal başına bir kilit altında yapar. Sıra: mesaj → kanal (sadece `ordered`) → interface.
- RX'te durum tutan envelope ya da splitter (son sıra numarası kontrolü, yarım paket tamponu) kilit gerektirmez:
  bir kanalı sadece kendi RX thread'i okur.
- Bugünkü projede durum tutan envelope yok; bu ihtiyaç böyle bir cihaz gelince ele alınır.

Bu kararın etkilediği yerler:

| Yer | Etki |
|---|---|
| `channel/framing.py` (`Envelope`) | Kural açıklamaya yazılır: varsayılan durumsuz; durum tutan envelope kilidini kendisi taşır. `ordered` işareti gerekirse buraya eklenir (varsayılan `False`). Bugün kod değişmez. |
| `runtime/tx.py` | Kanal kilidi yok; envelope aynı kanalda paralel çağrılabilir. `ordered` gelirse: o kanalda envelope + `client.send` için kanal başına kilit (~6 satır). |
| `httpcom/client.py` | Etkilenmez; interface kilidi en içte kalır. |
| RX (`runtime/rx.py`, `transport.poll`) | Etkilenmez; kanal başına tek thread. |
| Mesaj kilidi (Tasarım 1) | Etkilenmez; kancalar sadece mesaj kilidi altında çalışır. |
| Testler | Durum tutan envelope eklenirse: aynı kanaldan paralel gönderimde numara tekrar etmez; `ordered` ise numaralar gönderim sırasıyla artar. |
| Belgeler | `USAGE.md` framing bölümüne kural. |

**Paylaşılan yapılar.** `HttpComClock` bütün RX thread'lerinden güncellenir, denetçiden okunur: kilit gerekir.
Dispatcher, registry, `comm.unknown` bugün de test thread'iyle paylaşılıyor; tek adımlık işlemler (GIL). Zaman aşımı
durumunu sadece denetçi yazar. Kanalın periyodik tablosunu test thread'i değiştirir, TX thread'i kopyasında döner.

**Ön koşul: istek timeout'u.** Kanal başına thread ile takılan bir istek diğer kanalları bekletmez, ama
`comm.close()` o thread'i beklerken takılır. Client'a istek timeout'u bu yapıdan önce eklenir.

**Değişen davranış.** Takılan ya da yavaş bir interface diğerlerinin RX'ini, TX'ini ve zaman aşımı kontrolünü
bekletmez. TX kapasitesi (~230/s) interface başına olur. Farklı kanalların olayları arasındaki sıra kesin değildir;
kanal içi sıra korunur.

**Etkilenen dosyalar (thread ve kilit yapısı).**

| Dosya | Değişiklik | Adım | Tahmini |
|---|---|---|---|
| `httpcom/client.py` | İstek timeout'u (client ya da protokol tanımı başına süre; gerçek client `post` / `get` içinde kullanır). `send` içinde `(yol, interface)` başına kilit, sadece `post` çevresinde. | 1, 2 | ~15 satır |
| `httpcom/fake.py`, `httpcom/http.py` | Timeout parametresini temel sınıfa geçirir; kilit temel sınıftan gelir. | 1 | ~3 satır |
| `runtime/clock.py` | `HttpComClock` kilidi (bütün RX thread'leri günceller, denetçi okur). | 3 | ~5 satır |
| `runtime/rx.py` | Tek döngü yerine: `poll_channel(kanal)` (yokla, olay, dispatch), kanal başına `Rx-<kanal>` thread'i, `RxWatchdog` (yeni kanalın thread'ini başlatır, zaman aşımı kontrolü). Gerekmeyen kanalın thread'i biter. `poll_once()` testler için kalır (bütün kanallar + zaman aşımı, çağıran thread'de). | 3 | ~+40 satır |
| `runtime/tx.py` | Genel `_send_lock` kalkar; `send` mesaj kilidi altında (pack → envelope → `client.send` → `after_send`). Tek tablo ve thread yerine kanal başına tablo, uyandırma olayı ve `Tx-<kanal>` thread'i (ilk `start(msg)`'de açılır). `tick` kanal başına. | 4 | ~+40 satır |
| `message/base.py` | `__init__`'te `self._lock = threading.RLock()`. `_pack`'in kopyası kilidi de taşır; kancalar mesaj kilidi altında çalışır. | 4 | ~3 satır |
| `comm.py` | `open` / `close` aynı çağrılar; `close` cevap bekleyen isteği en fazla timeout kadar bekler (açıklama). | 3, 4 | ~2 satır |
| `runtime/dispatcher.py`, `message/registry.py` | Kod değişmez. Birden fazla RX thread'inden çağrılır; işlemler tek adım (GIL), uygularken tek tek kontrol. | 3 | — |
| `events/*`, `services/*`, `channel/*` | Değişmez. | — | — |
| `examples/` | Değişmez (`comm.tx.is_running` kalır). | — | — |
| Testler | Yeni: takılan kanal diğerinin RX'ini ve zaman aşımını bekletmez; takılan POST diğer kanalın periyodik TX'ini durdurmaz; `open`'dan sonra tanımlanan kanal dinlenir; `close` bütün thread'leri durdurur; aynı interface'e iki POST üst üste gitmez, farklı interface'ler beklemez; timeout. Mevcut testler değişmez. | 1–4 | ~200 satır |
| Belgeler | `DESIGN.md` (Thread modeli), `USAGE.md`, `TEST_API.md`, `manual.html` (`open` açıklaması), `KNOWN_ISSUES.md` (RX sırası notu), mimari sayfa (thread kutuları, TX/RX akış notları). | 3, 4 | kısa |

**Sıra (her biri ayrı onay ve commit).**
1. Client'ta istek timeout'u. **Uygulandı.**
2. Client'ta interface kilidi. **Uygulandı** (mesaj kilidiyle birlikte, thread'lerden önce).
3. RX: kanal başına thread, denetçi, `HttpComClock` kilidi. **Uygulandı.**
4. TX: kanal başına thread ve mesaj kilidi. **Uygulandı.** Kanal kaydı için iç kilit (denetçiye bırakmak yerine).
5. Tasarım 1'in sade hali: `with msg.locked_update():` (mesaj kilidini döndürür). **Uygulandı.** `update(...)`,
   yol önbelleği ve erteleme eklenmedi.


## Tasarım 4: 1553 RX etkinleştirme (tasarım aşamasında, uygulanmadı)

**İhtiyaç:** 1553'te periyodik olmayan bir RX mesajının gelmesi için HttpCom'a önce bir TX (node / rt, subnet, word count)
gönderilmesi gerekiyor. Bu TX bir kez yapılınca o mesaj etkinleşiyor; sonra GET ile alınıyor.

**Kanal parametresi değil:** bir node'un birden fazla subnet'i olabilir; kanalda tanımlanırsa her subnet ayrı kanal olur.
Gerekli bilgi RX mesajının tanımında zaten var:

```python
class rt30_status(Bus1553):
    _defaults = {"rt": 30, "subnet": 1, "wordCount": 3}      # etkinleştirme: [30, 1, 3]
```

**Önerilen yapı** (1553'e özgü, protokol + adaptör katmanında; runtime sadece tetikler):

1. `Mil1553Protocol.enable(channel, msg) -> body | None`: mesajdan `rt`, `subnet`, `wordCount` okur,
   `{"message": [rt, subnet, wordCount]}` döner. Ethernet / RS422 `None` döner.
2. `Adapter.enable(channel, msg)`: base'de boş. `HttpComAdapter`'da gövdeyi protokolden alır; (interface, rt, subnet)
   daha önce etkinleştirildiyse bir şey yapmaz, değilse interface kilidi altında POST eder ve anahtarı kilitli bir
   sette tutar. `FakeHttpComAdapter` etkinleştirmeleri kaydeder (testler görsün).
3. Tetikleme: RX thread'i, `poll_channel` içinde GET'ten önce kanalın kayıtlı RX mesajlarını `adapter.enable`'a verir.
   Etkinleşmiş olanlar için sadece set kontrolü yapılır. Yeni tanımlanan RX mesajı bir sonraki turda etkinleşir.
   Hata: bugünkü yol (`LinkError` + log); anahtar kaydedilmediği için sonraki turda tekrar denenir.
4. Elle kullanım: `comm.adapter.enable(msg)`; HttpCom yeniden başladıysa `adapter.reset_enabled()`.

Tahmini değişiklik: `protocols.py` ~8, `adapter/base.py` ~3, `httpcom/adapter.py` ~15, `fake.py` ~3, `rx.py` ~5 satır,
artı testler ve dokümanlar.

**Netleşmesi gerekenler (HttpCom'dan öğrenilecek):**
1. Etkinleştirme POST'unun gövdesi: sadece `[rt, subnet, wordCount]` mı, normal TX'ten (BC→RT veri) nasıl ayrılıyor
   (ayrı alan / path)?
2. Ne kadar geçerli: HttpCom yeniden başlayınca ya da config / filtre değişince tekrar gerekiyor mu? Gerekiyorsa adaptör
   o anda setini temizler.
3. Periyodik 1553 RX mesajlarında gerekiyor mu, yoksa sadece periyodik olmayanlarda mı?
4. Anahtar (rt, subnet) mi, word count da dahil mi?

## Tasarım 5: `wait_new` / `wait_sent` için Condition (UYGULANDI 2026-12-10)

**Bugün:** `comm.wait_new(msg)` ve `comm.wait_sent(msg)` sayaca yoklamayla bakıyor (`comm.py`, `_wait`):

```python
while True:
    new = check()                      # msg.has_new() / msg.has_sent()
    if new or time.monotonic() >= deadline:
        return new
    time.sleep(interval)               # 5 ms
```

RX / TX thread'i sayacı (`RxState.count`, `TxState.count`, `message/state.py`) kimseye haber vermeden artırıyor.
Sonuç: paket geldikten sonra en fazla 5 ms geç fark ediliyor; paket gelmezse 1 s beklemede ~200 boş uyanma oluyor.

**Öneri:** `RxState` ve `TxState` birer `threading.Condition` taşır; sayaç artınca bekleyenler uyandırılır.

```python
_cond: threading.Condition = field(default_factory=threading.Condition)

def on_receive(self, timestamp=None):
    with self._cond:
        ...
        self.count += 1
        self._cond.notify_all()

def wait_new(self, timeout: float) -> int:
    with self._cond:
        self._cond.wait_for(lambda: self.count > self._seen, timeout)
        return self.check_new()
```

`TxState` aynı şekilde (`on_send` içinde `notify_all`, `wait_sent(timeout)`).

- Bekleyen paket gelir gelmez uyanır; gecikme ve boş döngü yok. `_wait` ve `interval` kalkar.
- `Event` değil `Condition`: sayı önemli ve birden fazla thread aynı mesajı bekleyebilir.
- Bedeli: her pakette / gönderimde kısa bir kilit (bugün sayaç kilitsiz, tek yazan RX / TX thread'i).
- Değişiklik: `state.py` ~15 satır, `comm.py`'den `_wait` / `interval` kalkar, testlerde `interval` kullanan yerler.
- Birlikte düşünülecek: bekleme fonksiyonlarını mesaja taşımak (`msg.wait_new()`, `msg.wait_sent()`,
  `msg.wait_for()`), geçmişte arama (`rx_history.find` / `select`, zaman aralığı).
- Benzer yapı bugün TX thread'inde var: `ChannelTx.wake` (`Event`) tablo değişince thread'i uyandırıyor.

## Tasarım 6: Ağ / ICD tanımından test sınıflarını üretmek (mimari not, uygulanmadı)

**Amaç:** projenin bütün ağını (düğümler, iç / dış arayüzler, bus'lar, mesajlar, alanlar) tek kaynakta tanımlamak;
test altyapısının sınıflarını bu kaynaktan üretmek ve tanımı baştan doğrulamak.

**Katmanlar** (1–9 sistemi, 10 test tezgâhını tanımlar; ayrı tutulur):

| # | Katman | İçerik |
|---|---|---|
| 1 | Meta | ICD adı, sürüm, tarih, referanslar |
| 2 | Tipler | uint/int/float/ascii, enum, bit alanı, dizi, birim, ölçek, aralık |
| 3 | Özel alanlar | Length (kapsam), Counter (bit), Checksum (algoritma, polinom, init, kapsam) |
| 4 | Topoloji | Düğümler, bus'lar, bağlantılar, iç / dış |
| 5 | Bus parametreleri | Ethernet IP/port/UDP-TCP, RS422 baud/parity, CAN bitrate/ID, 1553 BC/RT |
| 6 | Çerçeve | Header / footer / envelope, endian, hizalama |
| 7 | Mesajlar | Kimlik (signature), üreten / tüketen, bus, boy, alanlar ve bit konumları, varsayılanlar |
| 8 | Zamanlama | Periyodik, olay, istek-cevap |
| 9 | İşlemler | İstek → ack eşleşmesi, timeout, tekrar, NAK, parçalı aktarım |
| 10 | Tezgâh | DUT, simüle edilen düğümler, HttpCom protokol / interface / config |

- Mesajın yönü (`Direction`) tanımda yok; tezgâhta "simüle edilen düğüm üretiyorsa TX" kuralıyla türetilir.
- Kaynak dosyalar YAML (yorumlu, gözden geçirilebilir) + JSON Schema doğrulaması; CAN için DBC içe aktarma
  (`cantools`). Excel ICD varsa Excel → YAML dönüştürücü.
- Dosya düzeni: `icd/<proje>/{network,types,framing,transactions}.yaml`, `messages/*.yaml`, `can/*.dbc`;
  `bench/<lab>.yaml`. Atıflar adla.
- Bağlantı: kod üretimi (önerilen; IDE desteği, diff) → `settings.py` (ENDIAN), `types.py`, `header.py`
  (ProjectBase, aileler), `messages.py`, `channels.py` + HttpCom config (tezgâhtan), `operations.py` (işlemlerden).
  Projeye özel davranış (özel CRC, hook) elle yazılan ayrı dosyada; üretilen dosyalar elle değişmez.
- Doğrulama: şema, atıflar, alan çakışması, bus boy sınırı (CAN 8/64 B, 1553 32 kelime), 1553 16 bit hizası,
  karışık tipli bit grubu, aynı bus'ta tekrar eden kimlik, bus doluluğu, tezgâhta eksik bağlantı.
- Açık: ICD'lerin bugünkü biçimi (Excel / Word), CAN ve DBC var mı, bus türleri (ARINC 429?), sinyal başına
  endian gerekiyor mu, kod üretimi mi çalışırken yükleme mi, kaynağın sahibi kim.
- Kaynak, ortak tek dosya veri tabanı olursa (araçtan bağımsız) bu üretim onun üzerinden yapılır.

## Tasarım 7: Adaptörden bağımsız haberleşme (branch `v2.2-adapter`; adım 1, 2 ve 5 uygulandı)

**Amaç:** test altyapısı adaptörden bağımsız olsun; HttpCom, doğrudan Ethernet, seri (Moxa), CAN aynı yapıyla ve birlikte
kullanılabilsin. Mevcut yapı en az değişsin; her adımda mevcut testler çalışsın. Gelen paketin işlenmesi için tek davranış
seçildi (doğrudan adaptör thread'inde); diğer konulardaki seçenekler aşağıda "Karar bekleyenler"de.

### Hedef mimari

```
TX:  msg → Transport → Router (kanal → adaptör) → adaptor.send
RX:  adaptörün okuma thread'i → sink.received(kanal, paket) → splitter → envelope → mesaj/history → publish
     frame: sadece RxWatchdog (zaman aşımı); kanal başına RX thread'i ve poll_interval yok
```

- **Okumayı adaptör yapar** (HttpCom: GET yapan poller; Ethernet/seri: bekleyen okuma thread'i; CAN: python-can Notifier),
  gelen paketi `sink`'e verir. Paketi işleme (dispatch) **doğrudan adaptörün thread'inde** çalışır; kuyruk ve ayrı dispatch
  thread'i yok. Bugünkü model ile aynı: dispatcher zaten kanal thread'lerinden paralel çağrılıyor (mesaj `RLock`).
  Dispatch kısadır; yavaş işler subscriber thread'lerindedir. Dispatch hatası adaptör thread'ini durdurmaz.
- **Birden fazla adaptör:** projede bağlama tablosu, `Comm(LINKS, ...)`; `Comm(adapter, ...)` aynen çalışır.
- **Kanal mantıksal kalır:** fiziksel ayarlar (IP, COM port, baud) adaptörün ayarlarındadır.

### Adaptör sözleşmesi (hedef)

| Metot | |
|---|---|
| `open(channels, sink)` / `close()` | bağlantı, config, okuma thread'leri |
| `send(channel, wire) -> Optional[float]` | bugünkü gibi |
| `sink.received / overflow / error` | adaptör çağırır → işleme, `RxOverflow`, `LinkError` |
| `pull(channel)` | elle okuma (opsiyonel) |
| filtre / config | adaptörün yeteneği; desteklemeyen `AdapterError` verir |

Akış (stream) hatlar (seri, TCP) için frame'de kanal başına durumlu splitter gerekir; zaman tabanı adaptör başınadır.

### Adımlar

| Adım | İş | Frame'e etkisi |
|---|---|---|
| 1 | `HttpComAdapter`'a okuma: `open` / `close`, periyodik okuma, `manual` (uygulandı) | yok |
| 2 | `Adapter.reads(ch)`, `open(sink)` / `close()`; Comm açar/kapatır; adaptörün okuduğu kanala RX thread'i açılmaz; `RxSink`; `comm.receive` (uygulandı) | `comm.py`, `rx.py`, `transport.py`, yeni `sink.py` |
| 3 | Birden fazla adaptör: `Router`, `Comm(LINKS)`, adaptör başına saat (plan; şimdilik odak HttpCom) | `transport.py`, `comm.py`, `rx.py` |
| 4 | Durumlu splitter; `UdpAdapter`, `SerialAdapter`, `CanAdapter` | `framing.py`; yeni dosyalar |
| 5 | Frame'in kanal başına poll thread'leri kalkar; `rx.py` sadece watchdog (uygulandı, 3–4'ten önce) | `rx.py`, `transport.py`, `comm.py` |

### Adım 1: `HttpComAdapter` içinde okuma (uygulandı)

Ayrı bir sınıf yok: tek HttpCom adaptörü. Okuma `HttpComAdapter`'a eklendi; gerçek HttpCom alt sınıfı ve `FakeHttpComAdapter` bunu
kendiliğinden alır. Değişen dosyalar: `adapter/httpcom/adapter.py`, `adapter/httpcom/fake.py` (parametreleri üst sınıfa geçirir),
yeni `tests/test_httpcom_reading.py`. Frame (Comm, runtime) değişmedi.

```python
httpcom  = MyHttpCom(channels=MyChannels)            # manual=False, poll_interval=0.005, queue_limit=10000
comm = Comm(httpcom, [ProjectBase])
with httpcom, comm:                              # httpcom.open(): kanal kontrolü → eski paketleri at → okuma thread'leri
    ...
```

- **Kanallar:** `channels=` ile projenin `ChannelSet`'i (ya da kanal listesi) verilir; `(path, interface)` kanalın
  `protocol` / `interface` bilgisinden çıkar. `open()` sonrası listede olmayan kanal için `AdapterError` (Comm'da
  `LinkError` olarak loglanır); başka bir şey yapılmaz.
- **Okuma şekli adaptör başına, tek bayrak `manual` (varsayılan `False`).** Kanal başına ya da çalışırken değiştirme yok.
  - `manual=False`: kanal başına `HttpComRead-<kanal>` thread'i `poll_interval`'de bir GET yapar, paketleri saklar;
    `receive()` saklananları beklemeden döner, GET yapmaz. `queue_limit` aşılırsa en eski paketler atılır, sonraki
    `receive()` taşma bildirir. Okuma hatası, döndürecek paketi olmayan sonraki `receive()`'ta fırlatılır; okuma
    sürer.
  - `manual=True`: okuma thread'i yok; `receive()` GET yapar. Adım 1'de Comm'un RX thread'leri hâlâ yokladığı için
    davranış bugünküyle aynıdır; adım 5'ten sonra okumayı sadece kullanıcı yapar.
  - `open()` çağrılmadıysa `receive()` GET yapar (eskisi gibi) ve bir kez uyarı loglar.
- **`open()`:** kanal kontrolü (aynı interface iki kez, HttpCom'da olmayan protokol) → her kanalda bir GET ile eski paketleri
  atma (önceki koşudan kalan loopback paketleri; atılan sayı loglanır) → okuma thread'leri. GET başarısızsa `open`
  `AdapterError` ile durur, test başlamaz.
- **`close()`:** okuma thread'leri durur (süren GET en fazla timeout kadar), alınmamış paketler atılır.
- **Diğer:** `flush()`, `pending(ch)`, `with httpcom:`.
- **Adım 1'in sınırları (adım 2'de düzelir):** açılış elle (`with httpcom, comm:`); paketler Comm'un `poll_interval`'inde
  işlenir (`Comm(..., poll_interval=0.005)` önerilir); `host_time` paketin `receive()` ile alındığı an; manual adaptörün
  periyodik RX mesajları için `RxTimeout` gelebilir; adaptör kuyruğu taşması ve HttpCom tamponu taşması aynı `RxOverflow`
  (log mesajı farklı).

### Adım 2: frame adaptörün okumasını kullanır (uygulandı)

Kapsam: frame, adaptörün kendisi okuduğu kanalları yoklamaz; okunan paket adaptörün thread'inde işlenir.

- **`Adapter` (base):** `manual = False`; `reads(channel)` (varsayılan False: frame yoklar); `open(sink)` / `close()`
  (varsayılan boş). Mevcut adaptörler değişmeden çalışır.
- **`RxSink` (`runtime/sink.py`):** `deliver(channel, polled)` → `RxOverflow` (varsa), split / envelope, saat,
  `WireReceived`, dispatch; `fail(channel, error)` → `LinkError`. Kanal başına kilit; dispatch hatası loglanır, çağıran
  devam eder. Kod `RxPoller.poll_channel`'dan taşındı; split / envelope `transport.frames_of`'a alındı.
- **`RxPoller`:** sadece `adapter.reads(ch)` False olan kanallara RX thread'i açar (`polled()`); okuma `sink`'ten
  geçer. `adapter.manual` ve `reads(ch)` ise zaman aşımı denetimi yok.
- **`HttpComAdapter`:** `channels` verilmişse `reads()` True (listede olmayan kanal okunmaz, bir kez hata loglanır);
  `open(sink)` okuma thread'lerinin paketlerini `sink.deliver`'a, hatalarını `sink.fail`'e verir; sink'siz açılışta
  1. adımdaki kuyruk kalır. Kanalsız adaptörde `open` bir şey yapmaz (frame eskisi gibi yoklar).
- **`Comm`:** `open` → `adapter.open(rx.sink)` (hata olursa zamanlayıcı geri alınır) → RX → TX; `close` → TX → RX →
  `adapter.close()` → olay yolu. `receive(ch)`: sadece manual adaptörün kanalında; tek okuma, `sink.deliver`, frame'ler döner.
- `with httpcom, comm:` gerekmez; `comm.open()` / `close()` yeter.
- `add_channel` / `remove_channel` yapılmadı: adaptör kendi `channels` listesini okur.

### Adım 5: frame okuma yapmaz (uygulandı)

Adım 3 ve 4'ü beklemeden yapıldı: tek adaptör HttpCom olduğu ve `FakeHttpComAdapter` da `channels=` ile çalıştığı için eski
yoklama yoluna gerek kalmadı.

- **`runtime/rx.py`:** `RxPoller` → `RxWatchdog`. Kalanlar: `sink`, saat, zaman aşımı denetimi; yeni: RX mesajı olup
  adaptörün okumadığı kanal için bir kez hata logu (`... not in channels=`). Silinenler: `Rx-<kanal>` thread'leri,
  `_threads` / `_guard`, `poll_channel`, `poll_once`, `polled`, `listen`, `channels=` parametresi.
- **`runtime/transport.py`:** `Transport.poll` silindi; `frames_of` kaldı (`RxSink` kullanır).
- **`comm.py`:** `listen()` ve `Comm(channels=)` silindi (adaptör `channels=` listesindeki her kanalı okur; RX mesajı
  olmayan kanalın paketleri unknown olur). `open()` iki kez çağrılırsa ikinci çağrı bir şey yapmaz (önceden watchdog
  ikinci kez başlıyordu). `poll_interval` adı korundu; artık sadece zaman aşımı denetiminin aralığı.
  `receive(ch)`: kanal adaptörde yoksa ya da periyodik okunuyorsa `AdapterError` (mesaj ayrı).
- **`HttpComAdapter`:** 1. adımın sink'siz yolu silindi: `_RxQueue`, `queue_limit`, `pending()`, `with httpcom:`, "açılmadı"
  uyarısı, listede olmayan kanal için `AdapterError`. `receive()` her zaman tek GET (manual'da `comm.receive`, ya da
  adaptör Comm'suz kullanılırken). `open(sink)` sink ister; `reads(ch)` = kanal `channels` içinde mi.
  Kanalsız `HttpComAdapter` hiçbir şey okumaz (watchdog her RX kanalı için hata loglar).
- **`Adapter` (base):** sözleşme: okumayı adaptör yapar. Sadece gönderen bir adaptör varsayılanlarla kalır: `reads`
  False, `open` / `close` boş. Mesaj akışı olmayan cihazlar (güç kaynağı, röle) adaptör değil, cihazdır (tasarım 8).
- **Testler:** `tests/settings.make_adapter()` → `FakeHttpComAdapter(channels=MyChannels)`; 1553 testleri `channels=Bus`.
  `test_rx_threads.py` okuma thread'lerine göre güncellendi; `test_httpcom_reading.py` adaptör testleri kuyruk yerine
  sahte bir sink ile.

**Birden fazla adaptör (plan, adım 3):** yetenek olarak korunacak, şimdilik odak HttpCom. Örnek ihtiyaçlar: HttpCom
kullanılmadığında seri (Moxa) ve doğrudan Ethernet adaptörü birlikte. (Güç kaynağı burada değil: mesaj hattı
değil, cihazdır; bkz. tasarım 8.) Bugünkü sözleşme (`reads`, `open(sink)`, `close`, `manual`) adaptör başına
olduğu için adım 3'te sadece yönlendirme (`kanal → adaptör`), `Comm`'un adaptör listesini açıp kapatması ve adaptör
başına saat eklenir.

### Açılışta tampon temizliği (`flush`)

`HttpComAdapter.flush()` (open içinde) her kanal için tek bir `delete_messages(path, interface, timeout)` isteği
yapar; GET ile okuyup atmaz. Gerçek HttpCom: `wrapper.delete_message(interfaceNo)`, 200 "Messages deleted"; 404 geçersiz
interface, 503 init mode. Hata `answer()` ile `AdapterError` olur ve `open()` durur. `FakeHttpComAdapter.delete_messages`
bellekteki paketleri ve taşma bayrağını siler. `delete_messages` `post` / `get` gibi zorunlu (abstract).
Tamponlar protokol başına ayrı (aynı numaralı seri ve Ethernet interface'i ayrı tampon), bu yüzden istek
`(path, interface)` ile yapılır; fake de bu anahtarla tutar.

### `RealHttpComAdapter` (`adapter/httpcom/real.py`)

Kullanıcının `HttpClient`'ı (istasyonda tek nesne, `station.client`) constructor'da verilir, import
edilmez. Her istekten önce protokol değiştiyse `set_protocol_type(path)`; ikisi tek kilit altında (protokol
wrapper'ın durumu). Eşleme: `post` → `post`, `get` → `get_messages`, `delete_messages` → `delete_message`,
`read_config` / `write_config` → `get_config` / `post_configure_post_message`, `read_filter` / `write_filter` →
`get_filter` / `post_configure_filter_message`. Dönüş `(status, header, json)` → `answer()`. Wrapper'da timeout
yok: adaptörün `timeout`'u uygulanmaz (risk, devir notunda). Wrapper'ın diğer metotları gelince eklenecek.

### Ertelenen: INI ve config yönetimi

- **Ayarlar (proje dosyası):**

```python
class MyHttpComSettings(HttpComSettings):
    ethernet = {...}                                 # protokol bazlı: o protokoldeki her kanala
    rs422    = {...}
    channels = {MyChannels.CONTROL: {...}}           # kanal bazlı: protokol ayarının üstüne yazar
    ini      = {"Bölüm": {"Anahtar": "Değer"}}       # HttpCom dizinindeki INI dosyası
    check    = "apply"                               # "apply" | "verify" | "none" (aşağıda)
```

- **`open()` sırası (tam hali):**
  1. INI: tanımlı anahtarlar karşılaştırılır. Fark varsa `check`'e göre: `verify` → `open` farkı listeleyip durur;
     `apply` → yedek (`.bak`), sadece farklı satırlar değişir (yorum ve sıra korunur), `open` "INI güncellendi, HttpCom
     yeniden başlatılmalı" hatasıyla durur (HttpCom INI'yi sadece açılışta okur); `none` → sadece log. İstenirse yeniden
     başlatma kancası `restart=...` (varsayılan yok).
  2. Config: kanal başına (protokol + kanal ayarı) okunur, sadece tanımlı anahtarlar karşılaştırılır; `check`'e göre
     `apply` → farklılar yazılır ve tekrar okunup doğrulanır, `verify` → durur, `none` → log. HttpCom config okumayı
     desteklemiyorsa sadece yazılabilir.
  3. Flush (`flush=True` ise): her interface'te bir GET, eski paketler atılır (önceki koşudan kalan loopback paketleri).
  4. Poller'lar başlar. Her adım INFO loglanır.
- **`close()`:** `restore=False` (istenirse test sırasında değişen config, ayarlardaki değere döner).

### Frame tarafı (adım 2–5)

**İlke:** frame okuma yapmaz; adaptörün verdiği paketi işler. İşleme kodu bugün `RxPoller.poll_channel` ve
`Transport.poll` içinde; yeni yere taşınır, yeniden yazılmaz.

**Bileşenler**

| Bileşen | Dosya | Görev |
|---|---|---|
| `RxSink` | `runtime/sink.py` (yeni) | adaptörün çağırdığı uç: `received(ch, Received)` → splitter → envelope → saat → `WireReceived` → `dispatch`; `overflow(ch)` → `RxOverflow`; `error(ch, exc)` → `LinkError`. Hatayı yakalar, adaptör thread'ini durdurmaz |
| `Transport` | `runtime/transport.py` | TX: kanal → adaptör (yönlendirme) → `send`. RX tarafı `RxSink`'e geçer; `poll` geçiş sürecinde kalır |
| `RxPoller` → `RxWatchdog` | `runtime/rx.py` | adım 2–4: sadece push yapmayan adaptörlerin kanallarını yoklar (bugünkü kod). Adım 5: sadece zaman aşımı denetimi |
| `Dispatcher` | değişmez | |
| `TxScheduler` | değişmez | `transport.send` zaten kanal alıyor |
| `Comm` | `comm.py` | adaptörleri açar/kapatır, yönlendirme, modlar |

**Elle okuma (manual):** adaptörün özelliğidir (`manual=True`), frame'in değil. Gelen paket her zaman hemen işlenir;
frame'de bekletme kuyruğu yoktur.
- `comm.receive(ch)` → `adapter.pull(ch)` (HttpCom: tek GET) → her paket `RxSink`'ten işlenir → işlenen paketler döner.
  History ve `wait_*` aynen çalışır.
- `wait_*` sadece bekler, kendisi okumaz: elle okuma bilinçli bir seçimdir, okumayı kullanıcı yönetir (örneğin kendi
  döngüsünde `comm.receive(ch)`).
- Manual adaptörün kanalları zaman aşımı denetimine girmez (`adapter.manual`).
- Kendiliğinden paket veren hatlarda (socket, seri, CAN) manual yoktur; `pull` opsiyoneldir.

**Comm**

```python
Comm(httpcom, [ProjectBase])                                   # tek adaptör: bugünkü gibi
Comm({httpcom: [CH.DIAG], moxa: [CH.CONTROL]}, [ProjectBase])  # adım 3: bağlama tablosu
```

- `open()`: `timer.begin` → her adaptör için `adapter.open(kanalları, sink)` → `rx.start` (push yapmayan adaptörler için)
  → `tx.start_thread`. Bir adaptör açılamazsa açılanlar kapatılır, hata yükselir.
- `close()`: `tx.stop_thread` → `adapter.close()` (okuma thread'leri durur, sink'e çağrı biter) → `rx.stop` →
  `bus.close` → `timer.end`.
- Tek adaptörde kanallar: kayıtlı mesajların kanalları + `listen` ile eklenenler (bugünkü `rx.channels()`).
- Erişim: `comm.adapter` (tek adaptör ya da ilki), `comm.adapter_of(ch)`, `comm.adapters`.
- Yeni: `comm.receive(ch)` (manual adaptörde elle okuma).
- `poll_interval` adım 5'te `check_interval` olur (eski ad uyarıyla kabul edilir).

**Adaptör tabanı (`adapter/base.py`), adım 2:** `pushes = False`, boş `open(channels, sink)` / `close()`,
`pull(channel)` varsayılanı `receive(channel)`. Mevcut adaptörler değişmeden çalışır (push yapmaz, frame yoklar).

**Adaptör başına saat (adım 3):** `RxSink` adaptör başına; her sink kendi `HttpComClock`'unu tutar (`AdapterClock`).
Zaman aşımı denetimi mesajın kanalının adaptör saatini kullanır.

**Akış hatlar (adım 4):** `framing.py`'ye `StreamSplitter` (kalan baytları tutar, `reset()`); mevcut `Splitter`
değişmez. Bir kanalı tek bir adaptör thread'i okuduğu için kilit gerekmez; `open` ve flush'ta `reset`.

**Adım 5 (uygulandı):** `RxPoller`'ın kanal thread'leri kalktı; `rx.py` sadece `RxWatchdog`. `poll_interval` adı
korundu (zaman aşımı denetim aralığı). Ayrıntı: yukarıda "Adım 5".

**Thread'ler (son hali):** adaptör okuma thread'leri (dispatch dahil), `RxWatchdog`, kanal başına `Tx-<ch>`,
subscriber thread'leri.

**Tahmini satır (kod, test hariç):** adım 2 ~90 (sink ~60, comm ~20, base ~10), adım 3 ~60, adım 4 ~40 + adaptörler,
adım 5 ~−60 (silme).

### Gönderim ve cevap akışı

Test API'si değişmez (gönder, cevabı bekle); değişen sadece cevabı hattan kimin okuduğu.

```
test thread : mark → comm.send(req) → adapter.send → HttpCom POST (~4.5 ms) → döner
                 └─ wait_value / send_and_wait: koşul sağlanana ya da süre dolana kadar bekler
                                                       ▲
cihaz cevabı → HttpCom tamponu → adaptör poller'ı (poll_interval'de GET) │ mesaj güncellenir,
            → sink → splitter / envelope → dispatch ─────────────────┘ history'ye eklenir
```

- İşaret gönderimden önce alınır (`send_and_wait`, `mark()`); `send` dönmeden gelen cevap kaçmaz.
- İki ayrı "cevap" vardır:
  1. **HttpCom'un POST cevabı** (gönderimin sonucu): cihazdan değil HttpCom'dan gelir, içinde cihaz verisi yoktur. Başarılı →
     `WireSent`, `MessageSent` (`wait_sent`, `has_sent`); başarısız → `LinkError`, `send` False döner. Received olarak
     yayınlanmaz; `send`'i çağıran thread (test ya da `Tx-<ch>`) alır.
  2. **Cihazın cevap mesajı** (hattan gelen paket): TX'e bağlı değildir; hattan gelen her paket gibi işlenir. Önce
     `WireReceived`, sonra `MessageReceived` (geçerli), `InvalidReceived` (CRC, boy), `UnknownReceived` (eşleşmedi);
     ayrıca `RxOverflow`, `LinkError`. NACK da sıradan bir `MessageReceived`'dır; olumlu / olumsuz kararını testteki koşul
     verir. Cevap gelmezse bekleme süre dolunca testi düşürür.
- Gecikme: en fazla `poll_interval` + GET süresi (`poll_interval=0.005` ile ~10 ms).
- **Manual adaptör** (poller yok): cevap `comm.receive(ch)` çağrılınca okunur; `wait_*` sadece bekler, kendisi okumaz.
- **Birden fazla adaptör:** istek bir adaptörden gidip cevap diğerinden gelse de akış aynıdır; bekleme mesaja ve
  history'ye bakar.
- Olaylar ve sırası bugünküyle aynıdır; sadece ikinci akışı `Rx-<ch>` yerine adaptörün poller'ı yürütür.

### Kilitler ve thread'ler

**Aynen kalan**

| Yapı | Yer | Neden |
|---|---|---|
| Mesaj `RLock` (`locked_update`) | `message/base.py` | dispatch adaptör thread'inden, TX ve test thread'i aynı mesaja erişir; bugünkü model ile aynı |
| History `Condition` | `message/history.py` | `wait_*` |
| Olay yolu kilidi, subscriber thread'leri | `events/bus.py` | değişmez |
| TX: `wake`, `_guard`, `_stop`, `Tx-<ch>` | `runtime/tx.py` | TX değişmez |
| HttpCom POST kilidi (interface başına), `_guard` | `adapter/httpcom/adapter.py` | `send` içerideki adaptörden geçer |
| Fake `_items_lock` | `adapter/httpcom/fake.py` | `get`'i RX thread'i yerine poller çağırır |
| Timer kilidi | `runtime/timer.py` | değişmez |
| Saat kilidi | `runtime/clock.py` | adım 3'te adaptör başına saat, kilit yine gerekli |
| Monitor recorder kilidi | `services/monitor/recorder.py` | değişmez |

**Değişen**

| Yapı | Yer | Ne olur |
|---|---|---|
| `Rx-<ch>` thread'leri, `_guard` | `runtime/rx.py` | adım 5'te silindi |
| `RxWatchdog`, `_stop` | `runtime/rx.py` | kalır; sadece zaman aşımı |

**Yeni**

| Yapı | Yer | Görev |
|---|---|---|
| `HttpComRead-<kanal>` thread'leri, `_stop` | `HttpComAdapter` | okuma thread'i `sink`'i çağırır; 1. adımdaki kuyruk (`_RxQueue`) adım 5'te silindi |
| Kanal başına kilit | `RxSink` | bir kanalı aynı anda tek thread işler (manual'da birden fazla test thread'i `comm.receive(ch)` çağırabilir): sıra ve akış ayırıcının kalan baytları bozulmaz |

Kilit sırası: TX mesaj → interface; RX kanal → mesaj. TX kanal kilidini almaz, döngü yoktur. Paralellik bugünkü gibi:
HttpCom'da interface başına bir poller (bugün kanal başına bir RX thread'i; bir kanal bir interface).

### Verilen kararlar

| Konu | Karar |
|---|---|
| Gelen paketin işlenmesi | doğrudan adaptörün okuma thread'inde; frame'de dispatch thread'i ve kuyruk yok |
| Adaptör yapısı | tek HttpCom adaptörü: okuma `HttpComAdapter`'ın içinde (ayrı sınıf ya da sarmalama yok) |
| HttpCom'da tanımlı olmayan kanal | okunmaz; RX mesajı varsa watchdog bir kez hata loglar; `comm.receive` `AdapterError` verir |
| Okuma şekli | adaptör başına tek bayrak `manual` (varsayılan `False` = periyodik okuma); kanal başına ya da çalışırken değiştirme yok |
| Manual'da bekleme | `wait_*` sadece bekler; okumayı kullanıcı `comm.receive(ch)` ile yönetir |
| INI ve config | ertelendi |

### Karar bekleyenler

| Konu | Seçenekler | Öneri |
|---|---|---|
| `check` varsayılanı | `apply` / `verify` / `none` | INI: `verify`, REST config: `apply` |
| `close()` sonrası config geri alma | `restore=False` / `True` | `False` |

**Açık (HttpCom'dan):** REST config anahtarları ve config okunabiliyor mu; INI içeriği (hangi ayarlar INI'de, hangileri REST'te).

## Tasarım 8: Test altyapısı katmanları (adım 1 ve 2 uygulandı)

**Durum:** şimdilik sadece not. Bugünkü yapı güçlü bir haberleşme çekirdeği (`Comm`, mesajlar, adaptör, olaylar) ve
üstünde ince bir test katmanı (`CommTestCase` / pytest fixture'ları, `expect_*`, `CommLogger`, `ErrorLog`, Monitor).
Bir test altyapısında bunun yanında aşağıdaki katmanlar gerekebilir. `Comm` genişletilmez; yanına katman eklenir.

### Eksik olabilecek katmanlar

| Katman | Görev | Bugün |
|---|---|---|
| 1. Test istasyonu (bench) | Hangi proje, hangi adaptörler (HttpCom, Moxa, Ethernet) ve adresleri, hangi cihazlar; testler aynı kalır, istasyon değişir | `Bench` / `benches/sim.py` (adım 1) |
| 2. Cihazlar (instrument) | Güç kaynağı, röle kartı, ölçü aletleri: `psu.set(28.0)`, `psu.current()` | yok |
| 3. DUT yaşam döngüsü | Testten önce enerji, açılışı bekleme (ör. ilk heartbeat), testler arası reset, ön koşul kontrolü | her testin kendi `setUp`'ı |
| 4. Adımlar, sonuç, rapor | `step("...")`, adım bazında PASS / FAIL, gereksinim ID'leri (test attribute blokları), test başına log ve CSV klasörü, JUnit XML / HTML rapor | attribute blokları korunuyor ama kullanılmıyor; log tek dosya |
| 5. Simülasyon (rest-bus) | Testte olmayan düğümlerin periyodik mesajlarını otomatik göndermek | `examples/simulation.py` örneği |

### Adaptör ile cihaz ayrımı

- **Adaptör (`Adapter`):** mesajların aktığı bir hattın sözleşmesi: `send` / `receive`, kanal, okuma (`open(sink)`).
- **Cihaz (`Instrument`):** mesaj akışı yok; ayar yazılır, değer ölçülür (güç kaynağı, röle, multimetre). SCPI ile seri
  ya da Ethernet üzerinden konuşması kendi iç detayıdır. Adaptöre sığdırmak, eski `listen` gibi kavramları karıştırır.

### Önerilen yapı

```
Test (CommTestCase / pytest)
  └─ Bench: proje + adaptörler + cihazlar + DUT tanımı   ← yeni
       ├─ Comm (bugünkü çekirdek, değişmez)
       ├─ Instruments: psu, röle ...                      ← yeni
       └─ Report: adımlar, sonuç, test başına artefakt    ← yeni
```

### Öncelik önerisi

Önce bench iskeleti (rapor ve cihazlar ona bağlanır), sonra trace ve rapor, sonra cihazlar ve DUT. Ayrıntı: aşağıda
"Uygulama sırası".

### pytest ile bütünsel mimari (tasarım, uygulanmadı)

Mimari belge: `docs/bench_architecture.html`.

**Yerleşim ve sahiplik**

```
asl_testing/                  çekirdek: Comm, mesaj, adaptör (pytest'i bilmez)
asl_testing/bench/bench.py          Bench: projeler, adaptörler, cihazlar, DUT; open / close (pytest'i bilmez)
asl_testing/testing/trace.py          Trace: testin zaman çizelgesi (eylem, kontrol, hata, adım); pytest'i bilmez
asl_testing/pytest_plugin.py  fixture'lar, --bench seçeneği, marker'lar, rapor (pytest'e bağlı tek yer)
benches/                      istasyonlar: sim.py (FakeHttpComAdapter), lab1.py (gerçek HttpCom + PSU) ...
tests/                        testler: yalnızca fixture kullanır
```

Kural: çekirdek, bench ve trace pytest'i bilmez (script, Monitor, unittest de kullanabilir); pytest'e bağlı tek
dosya eklentidir. `CommTestCase` aynı bench'i kullanan ince bir katman olarak kalır.

**Bench:** istasyonun ne olduğunu ve nasıl kurulduğunu tarif eder; ne yapılacağını test belirler.

| Bench'te | Bugün |
|---|---|
| `projects` | `tests/settings.PROJECTS` |
| `adapters()` (tanım ve ayarlar) | `Bench` / `benches/sim.py` (adım 1) |
| Comm'un kurulması, açılış / kapanış sırası | `tests/base.open_comm()` |
| Registry temizliği (test başına) | `open_comm()` |
| Ortak servisler (`CommLogger`, `ErrorLog`), cihazlar, DUT | testte elle / yok |

Bench'te olmayanlar: gönderme / alma / bekleme (Comm), HttpCom istekleri ve okuma (adaptör), adımlar ve kontroller (test).

**Bench seçimi:** `pytest --bench=sim` (varsayılan) / `pytest --bench=lab1 -m hardware`. Bench'ler Python sınıfı,
isimle kaydedilir (INI / config ertelendi; ileride TOML olabilir).

**Ömür (scope)**

| Scope | Ne olur |
|---|---|
| session | `bench.open()`: adaptörler (HttpCom flush, okuma thread'leri), cihaz bağlantıları; koşu sonunda `close()` |
| module (isteğe bağlı) | `dut_powered`: enerji, hazır olmayı bekleme (ör. ilk heartbeat) |
| function (autouse) | registry temizliği, periyodik gönderimlerin durması, `unknown` temizliği; test sonunda sağlık kontrolü: test sırasında `LinkError` / `RxOverflow` olduysa uyarı ya da hata (sessiz geçmez) |

Bugün her testte yeni adaptör ve Comm açılıyor; session'a taşınır, izolasyonu function reset'i sağlar.

**Fixture ve marker'lar**

- Fixture: `bench`, `comm`, cihazlar (`psu` ...), `dut`, `trace` / `step`, `artifacts` (test başına klasör).
- Marker: `hardware` (var), `requirement("SRS-123")` (`@spec` koyar). `needs("psu")` marker'ı yok: test cihazı
  fixture parametresiyle ister (`def test_x(comm, psu)`), bench'te yoksa fixture testi sebebiyle atlar.

**Otomatik adımlar (trace)**

Test kodu `with step` yazmak zorunda değildir. Altyapının çağrıları zaman çizelgesine kendiliğinden yazılır:

| Tür | Kaynak | Örnek kayıt |
|---|---|---|
| Eylem | `comm.send / start / stop / start_all / stop_all / receive`, cihaz metotları (`psu.set`) | `send request (CONTROL) mode=3` / `psu.set 28.0 V` |
| Kontrol | `expect_*`, `send_and_expect`: PASS / FAIL, beklenen ve gelen | `FAIL status.mode == 3 (1.0 s): gelen 1, 1, 2` |
| Bekleme | `wait_*`: sonuç ve süre | `wait_value status: 0.042 s` |
| Hata | olay yolundan: `LinkError`, `RxOverflow`, `RxTimeout` | `LinkError CONTROL send: HttpCom 503` |
| Adım (isteğe bağlı) | `with step("Mod 3'e geç")` | altındaki kayıtları gruplar, başlık verir |

- `with step` yalnızca gruplama ve başlıktır; yazılmazsa kayıtlar testin altında sırayla durur.
- Gürültü olmasın diye periyodik gönderimin her karesi ve gelen her paket yazılmaz (onlar CSV'de); yalnızca
  `start` / `stop` ve bekleme / kontrol sonuçları yazılır.
- Kaynak: Comm ve `Instrument` tabanı çağrıları `trace`'e bildirir (bench bağlar); hatalar olay yolundan gelir.
  Testin kendi yazdığı alan atamaları (`msg.speed = 3`) görünmez, ama gönderimdeki değerler eylem kaydında yer alır.
- Test başarısız olursa pytest çıktısına son kayıtlar eklenir; rapora tam çizelge yazılır.

**Rapor**

- JUnit XML (pytest `--junitxml`): gereksinim ID'leri `record_property` ile.
- `results/<koşu>/<test>/`: o testin logu, CSV kaydı, `trace.json` (adımlar).
- `trace` kendi küçük API'miz; ileride Allure gibi bir araç test kodu değişmeden arkasına bağlanabilir.

**Uygulama sırası**

1. `Bench`, `benches/sim.py`; fixture'lar session'a, function reset'i ve sağlık kontrolü. **Uygulandı**, aşağıya bakın.
2. `--bench`, `@spec` / `requirement`, `trace` (otomatik eylem / kontrol / hata, isteğe bağlı `step`), test başına
   klasör, `report.json`. **Uygulandı**, aşağıya bakın.
3. Cihazlar (`Instrument`) ve `dut`: ilk somut cihazla.
4. Birden fazla adaptör (tasarım 7 adım 3): `adapters()` üzerinden.

### Adım 1: `Bench` (uygulandı)

- `asl_testing/bench/bench.py`: `Bench` taban sınıfı (pytest'i bilmez). Alt sınıf `name`, `projects` ve `adapters()`
  verir; adaptör ayarları constructor parametreleri. `Bench.find("sim")` adla bulur.
- `open()`: adaptörü ve `Comm`'u kurar, açar; `LinkError` / `RxOverflow`'u kendi abonesiyle toplar. Şimdilik tek
  adaptör: birden fazlası `NotImplementedError` (tasarım 7 adım 3 ile gelecek). `close()`, `with` da var.
- `reset()` (test başına, açık Comm üzerinde): periyodik gönderimler durur, projelerin registry'si temizlenir,
  testin aboneleri silinir (bench'inkiler kalır), bilinmeyen paketler ve RX zaman aşımı işaretleri sıfırlanır,
  sonra bench'in `on_reset()`'i (sim: `FakeHttpComAdapter.reset()`). `problems()`: son reset'ten beri link sorunları.
- `benches/sim.py`: `SimBench` (örnek proje + `FakeHttpComAdapter`). `tests/settings.make_bench()` bunu verir.
- Testler: bench koşu başına bir kez açılır (`tests/base.shared_bench()`, pytest'te session fixture `bench`).
  `CommTestCase.setUp` ve `comm` fixture'ı `bench.reset()` çağırır; test sonunda periyodikler durur, link sorunu
  varsa uyarı (testi düşürmez).
- Paylaşılan Comm'u kapatan ya da özel adaptör isteyen test `self.own_comm(adapter)` kullanır; adaptörün bir
  metodunu değiştiren test `self.replace(obj, ad, değer)` (test sonunda geri alınır). Thread sayan testler
  `running_threads(prefix)` ile paylaşılan bench'in thread'lerini saymaz.
- Eklenenler: `EventBus.subscribers()`, `RxWatchdog.reset()`, `FakeHttpComAdapter.reset()`.

### Adım 2: pytest eklentisi, `@spec`, trace, `report.json` (uygulandı)

- `asl_testing/pytest_plugin.py` (pytest'i bilen tek modül), `pytest.ini`'de açılır:
  `addopts = -p asl_testing.pytest_plugin --bench=sim`, `asl_benches = benches.sim benches.lab1`,
  `asl_results = results`. `pytest --bench=lab1` istasyonu değiştirir; `--no-asl-report` rapor yazmaz.
- Bench'ler projede (`benches/`), kütüphanede değil. Modülü import edilince adıyla kaydolur; eklenti
  `asl_benches`'i import eder, `Bench.find(ad)` bulur. Paylaşılan bench `asl_testing.bench.shared_bench()`:
  pytest eklentisi ve `CommTestCase` aynısını kullanır. unittest'te seçim `ASL_BENCH` / `ASL_BENCHES`, yoksa
  `tests/settings.BENCH`. `tests/settings.make_bench()` kalktı.
- Fixture'lar eklentide: `bench` (session), `comm` (reset + test sonu durdurma ve uyarı), `adapter`.
- `@spec(id, title, description, verifies, preconditions, author, notes, extra)` (`asl_testing/testing/spec.py`):
  testin üzerinde durur, pytest'i bilmez. Eklenti `requirement(*verifies)` marker'ını ve id'leri keyword olarak
  ekler (`-m requirement`, `-k SRS-123`). Bilinmeyen alan `TypeError`. Alanlar eski attribute bloğuna göre
  netleşecek.
- `asl_testing/testing/trace.py`: bench açılışta bağlar. `Comm.action_listeners` (yeni) gönderim, periyodik başlat /
  durdur ve bekleme sonuçlarını, olay yolu `LinkError`, `RxOverflow`, `RxTimeout`, `RxRestored`,
  `InvalidReceived`'ı verir. `CommTestCase.expect_*` ve `send` birer kontrol (pass / fail + sebep) yazar.
  `with step("..."):` isteğe bağlı başlık. Aynı anda tek test kaydedilir. Periyodik gönderimlerin her paketi
  yazılmaz (sadece başlat / durdur).
- Test sonunda `EventBus.flush()` (yeni): kuyruktaki olaylar trace'e ulaşır, sonra kayıt kapanır.
- `asl_testing/report/run_report.py`: `results/<koşu>/report.json` (run özeti, test başına outcome, süre, spec, hata mesajı,
  trace, klasör; `requirements`: gereksinim → testler ve sonuçları) ve test başına `log.txt`, `trace.json`.
  Rapor her testten sonra yeniden yazılır (yarıda kalan koşu da kayıtlı). JUnit isteğe bağlı: `--junitxml`.
- `benches/lab1.py`: iskelet; `RealHttpComAdapter` ve lab `HttpClient`'ı gelince dolacak.
- Henüz yok: düz unittest koşusunda rapor (trace ve rapor pytest altında), test başına trafik CSV'si.

### Netleşmesi gerekenler

- Eski altyapıda test başına ne yapılıyordu (rapor, adım logu, güç kontrolü)?
- Test attribute bloklarının alanları.
- Mimari, kod değişikliğinden önce modellerle desteklenmiş bir HTML belge olarak çıkarılacak.

## Tasarım 9: Bilinen hata, DUT yaşam döngüsü, kural katmanı, `@spec` alanları (tasarım, uygulanmadı)

Branch `v2.2-adapter-bench-dev`. Kaynak: Tasarım 8 ve kullanıcının standart taslağına yazdığı inceleme notları (ön
koşul yerine DUT durum makinesi, `phase` marker, altyapı doğrulamaları ve bunların açılıp kapatılması, `@spec`'te
test yöntemi, suite, sürüm ve değişiklik geçmişi).

### 9.1 Bilinen hata: `bench.reset()` CommLogger'ı düşürüyor (düzeltildi)

**Durum:** `reset()` bench'in kendi abonelikleri dışındaki bütün aboneleri siler. Koşu başında (session fixture'ı,
`setUpClass`, conftest) kurulan `CommLogger`, `ErrorLog` ya da Monitor ilk testten sonra sessizce durur.

**Kök neden:** `reset()` "testin aboneleri" ile "testten önce kurulmuş servisleri" ayıramıyor; tek ayrım
`_own` kümesi.

**Plan:**
1. `reset()` silmeyi "son reset'ten sonra eklenenler" ile sınırlar: reset sonunda o anki aboneler taban
   (`_baseline`) olur; bir sonraki reset sadece tabanda olmayanları siler. Test başlamadan kurulan her şey
   (session / class fixture'ı, `setUpClass`) kalır; test içinde açılan abonelik test sonunda gider.
   Sıra pytest'te doğal olarak doğru: daha geniş scope'lu fixture'lar `comm` fixture'ının reset'inden önce kurulur.
2. Açık kayıt da olsun: `bench.keep(sub)` (var) ve `bench.service(CommLogger(...))`: servisin aboneliğini
   tutar, `close()`'da kapatır. Test içinde koşu boyu sürecek servis kurmak isteyen bunu kullanır.
3. Eklentiye koşu boyu trafik kaydı: `results/<koşu>/traffic.csv` (bench seviyesinde tek `CommLogger`,
   `--no-asl-traffic` ile kapatılır). Test başına CSV ayrımı sonra: test başı ve sonunda `bus.flush()` ile
   dosyayı değiştirmek.
4. Test: session fixture'ında kurulan logger'ın 3 test boyunca satır yazdığını, test içinde açılan aboneliğin
   sonraki testte olmadığını doğrulayan iki test.

Davranış değişikliği yok: bugün testin kendi aboneleri zaten siliniyor; değişen sadece testten önce kurulmuş
olanların kalması.

**Uygulandı (planla farkı):** taban "son reset" değil, testin penceresi: `reset()` o anki aboneleri kaydeder,
`bench.end_test()` (pytest `comm` fixture'ı ve `CommTestCase` test sonunda çağırır) bu arada eklenenleri siler.
Böylece iki test arasında kurulan module / class fixture'ı da kalır. `end_test` çağrılmadıysa bir sonraki
`reset()` önce onu yapar. `bench.service(svc)`: `svc.subscriptions`'ı tutar, `close()`'da Comm'dan sonra kapatır
(`CommLogger` ve `ErrorLog`'a `subscriptions` eklendi). Eklenti: `results/<koşu>/traffic.csv`
(`--no-asl-traffic`). Testler: `tests/test_bench.py` (3 yeni), `tests/test_bench_session_service.py`.

### 9.2 DUT yaşam döngüsü (uygulandı)

**Fikir:** Ön koşul her testte ayrı ayrı kurulmaz. Cihazın güncel durumu tek bir nesnede, `Dut`'ta tutulur.
Testler ve fixture'lar ondan ister: `dut.ensure(State.OPERATIONAL)`. DUT kendi mesajlarını dinleyerek durumunu
günceller. Testin içinde ayrıca bir bekleme döngüsü yazılmaz.

```
           power_on            ilk heartbeat         PBIT bitti (pass)
   OFF ──────────────▶ BOOTING ─────────────▶ PBIT ─────────────────▶ OPERATIONAL ◀──┐
    ▲                     │ boot_timeout          │ PBIT fail                  │  IBIT  │
    │ power_off           ▼                       ▼                            ▼        │
    └──────────────── NO_RESPONSE            FAULT ◀── CBIT fail ──────── IBIT_RUNNING ─┘
                     heartbeat kesildi (her durumdan) ──▶ LOST
```

**Katmanlar**
- `asl_testing/bench/dut.py` (pytest'i bilmez): `Dut` taban sınıfı, `State` enum'u, durum makinesi, `BootRecord`,
  `BitResult`, olay `DutStateChanged` (olay yolunda; trace ve kurallar görür).
- Projede `projects/<proje>/dut.py`: hangi mesajın heartbeat, hangisinin durum / BIT mesajı olduğu, durumun
  mesajdan nasıl okunduğu, güç nasıl verildiği (bench'teki PSU ya da komut).
- Bench: `dut()` ile DUT'u kurar (cihazlarla aynı yer). Abonelikleri bench'in kendi aboneliği, reset silmez.

```python
class MyDut(Dut):
    heartbeat = Heartbeat(eos_heartbeat, period=0.1, lost_after=3)     # 3 periyot gelmezse LOST
    boot_timeout = 5.0

    def read_state(self, status) -> State:            # durum mesajından State
        return {0: State.BOOTING, 1: State.PBIT, 2: State.OPERATIONAL, 7: State.FAULT}[status.mode]

    def read_bit(self, status) -> dict:               # {"pbit": BitResult(...), "cbit": ..., "ibit": ...}
        return {"pbit": BitResult(done=status.pbit_done, passed=not status.pbit_fail, code=status.pbit_code)}

    def power(self, on: bool) -> None:                # bench'teki PSU, yoksa komut
        self.bench.psu.output(on)

    def request_ibit(self) -> None:
        self.comm.send(ibit_cmd(...))
```

**Arayüz**

| Üye | Ne yapar |
|---|---|
| `dut.state`, `dut.mode` | Son okunan durum (her paketle güncellenir) |
| `dut.alive` | Heartbeat süresi içinde geliyor mu |
| `dut.bit["pbit"]` | `BitResult(done, passed, code, time)` |
| `dut.boot` | `BootRecord`: power on zamanı, ilk heartbeat, PBIT bitişi, OPERATIONAL'a geçiş (süreler raporda) |
| `dut.history` | Durum geçişleri (zaman, eski, yeni, sebep) |
| `dut.power_on()` / `power_off()` / `power_cycle()` | Güç; `power_on` `BootRecord`'u başlatır |
| `dut.wait_state(state, timeout)` | O duruma geçişi bekler; gelmezse geçiş geçmişiyle birlikte hata |
| `dut.ensure(state)` | Hangi durumdaysa oradan istenen duruma getirir (OFF → power_on + bekle; FAULT / LOST → power_cycle) |
| `dut.request_ibit()`, `dut.wait_bit("ibit")` | IBIT iste / sonucunu bekle |

**pytest'te fazlar**

```python
@pytest.mark.phase("powerup")          # DUT kapalı başlar, testin kendisi açar ve açılışı doğrular
def test_pbit_completes(dut): ...

@pytest.mark.phase("operational")      # fixture dut.ensure(OPERATIONAL) yapar
def test_mode_command(comm, dut): ...

@pytest.mark.phase("malfunction")      # hata enjeksiyonu; sonrasında DUT power_cycle ile toparlanır
def test_link_loss(comm, dut): ...
```
- Sıra `pytest.ini`'deki `asl_phases = powerup operational malfunction` ile; eklenti testleri faz sırasına dizer
  (faz içinde dosya sırası korunur). `--phase=powerup` sadece o fazı koşar.
- Faz başında `dut` fixture'ı fazın giriş durumunu kurar: powerup → `power_off`, operational → `ensure(OPERATIONAL)`,
  malfunction → `ensure(OPERATIONAL)` ve test sonunda `power_cycle`.
- Kapı (gate): powerup fazında bir test FAIL olursa operational testleri "DUT açılmadı" sebebiyle ERROR olur,
  boşuna zaman aşımı beklenmez.
- `ensure` başarısız olursa test FAIL değil ERROR: sorun test edilen davranışta değil, ön koşulda.
- unittest: `self.dut` ve sınıf özelliği `phase = "operational"` aynı işi yapar.

**Uygulama sırası:** `Dut` + durum makinesi + `wait_state` / `ensure` (sim'de sahte DUT düğümüyle), sonra
`phase` sıralama ve kapı, sonra PSU (`Instrument`) gelince `power()`.

**Uygulandı (kararlar):**
- `asl_testing/bench/dut.py`: `State`, `Dut`, `BitResult`, `BootRecord`, `Transition`, `Phase` / `PHASES`,
  `DutNotReady`. Olay `DutStateChanged(old, new, reason, host_time, boot)` `events/types.py`'de; durumlar ad
  olarak (olay katmanı `dut`'u bilmez). Trace bunu `state` kaydı olarak yazar (OPERATIONAL'da açılış süreleri).
- Proje yazar: `messages()` (ad → RX mesajı; registry her reset'te temizlendiği için reset sonrası yeniden
  kurulur, durum kalır), `read_state(name, values)`, `read_bit(name, values)`, `request_ibit()`; sınıf
  özellikleri `heartbeat` (mesaj adı, boşsa her DUT mesajı), `heartbeat_period`, `lost_after`, `boot_timeout`.
  `read_state` `None` dönerse durum heartbeat ve BIT sonuçlarından türetilir.
- Paketler sınıf + kanal + imza ile eşlenir (nesne kimliğiyle değil): test aynı mesajı kendisi kursa da DUT
  görmeye devam eder.
- Heartbeat kontrolü DUT'un tek thread'i (`Dut-heartbeat`): BOOTING'de `boot_timeout` boyunca heartbeat yoksa
  NO_RESPONSE, heartbeat `lost_after * heartbeat_period` kesilirse LOST.
- `ensure(state)`: OFF → `power_on`; FAULT / LOST / NO_RESPONSE → `power_cycle`; açılıyorsa bekler. Olmazsa
  `DutNotReady` (son geçişlerle). `run_ibit()` = `request_ibit` + `wait_bit("ibit")`.
- Güç: `Dut.power(on)` → `bench.power(on)`; `Bench.power` varsayılanı `NotImplementedError` (PSU gelince
  bench onu çağırır). `Bench.create_dut()` (varsayılan `None`), `bench.dut`; açılışta `attach()`, `reset()`'te
  `on_reset()`, `close()`'da durur.
- Fazlar: `enter_phase` / `leave_phase` `dut.py`'de (pytest'i bilmez). Eklenti: `phase` marker'ı ya da unittest
  sınıfının `phase` özelliği, `asl_phases` sırası (fazsız testler önce, faz içinde dosya sırası), `--phase`,
  `dut` fixture'ı (DUT yoksa SKIP), kapı: powerup testi FAIL olursa sonraki fazların `dut` testleri hemen ERROR.
  `CommTestCase.phase` aynı işi yapar (kapı yok).
- Örnek proje: `dut_status` / `dut_cmd` mesajları, `projects/example_project/dut.py` (`ExampleDut`),
  `sim_device.py` (`SimDevice`: açılış, PBIT, IBIT, `fail_pbit`, `silent`; varsayılan kapalı, DUT'suz testlerde
  trafik yok). `SimBench` bunları bağlar.
- Testler: `tests/test_dut.py`, `tests/test_pytest_phases.py`.
- Bilinen sınır: IBIT sonucu sayaçsız; önceki IBIT'in sonucunu taşıyan bir paket yeni istekten hemen sonra
  gelirse eski sonuç okunabilir. Gerçek cihazda IBIT sayacı / kimliği varsa `read_bit` onu kullanmalı.

### 9.3 Kural (rule) kontrol katmanı (uygulandı)

**Fikir:** Test bir şey yaparken arka planda sürekli geçerli olması gereken koşullar. CANoe'daki
constraint / condition'a karşılık gelir: heartbeat periyodu tutuyor mu, sayaç birer artıyor mu, CRC / length
hatası var mı, bilinmeyen paket var mı, değer aralıkta mı. Test gövdesinde bunlar için kod yazılmaz.
İhlal olursa test o an kesilmez; ihlaller test sonunda toplanıp sonuca yansır.

**Yapı**
- `asl_testing/testing/rules.py` (pytest'i bilmez): `Rule` taban sınıfı, `RuleEngine`, hazır kurallar, `Violation`.
- `RuleEngine` bench'in tek bir abonesi olarak olay yolunu dinler ve olayları etkin kurallara dağıtır.
  Kendi thread'inde çalıştığı için testi yavaşlatmaz. İhlalleri trace'e `violation` kaydı olarak yazar.
- Test sonunda: `bus.flush()`, her kuralın `finish()`'i (ör. süre boyunca hiç paket gelmediyse), sonra sonuç.

```python
class Rule:
    name: str
    severity = "fail"                 # fail: test FAIL | error: test ERROR (ortam) | warn: sadece raporda
    events = (MessageReceived,)       # dinlediği olaylar
    def on_event(self, event) -> Optional[str]: ...   # ihlal varsa sebep
    def finish(self) -> list[str]: ...                 # test sonu değerlendirmesi
```

**Hazır kurallar**

| Kural | Kontrol |
|---|---|
| `Periodic(msg, period, tolerance)` | Paketler arası süre periyot ± tolerans; `Periodic.from_definitions(proje)` mesaj tanımındaki RX `Timing`'lerinden hepsini kurar |
| `Received(msg, within)` / `NotReceived(msg, during)` | Belirli sürede geldi / gelmedi |
| `Sent(msg)` / `NotSent(msg)` | Gönderildi / gönderilmedi |
| `Counter(msg, field, step=1, wrap=...)` | Sayaç atlamadan artıyor |
| `Range(msg, field, lo, hi)` | Değer aralıkta (float için tolerans) |
| `InList(msg, field, values)` / `NotInList(...)` | Değer izinli listede / yasak listede değil |
| `Integrity(channel=None)` | CRC, length, boy hatası yok (`InvalidReceived`) |
| `NoUnknown(channel=None)` | Tanımsız paket yok |
| `LinkOk()` | `LinkError` / `RxOverflow` yok (severity `error`: ortam sorunu) |
| `Forbid(msg, condition)` / `Invariant(msg, condition)` | Bu koşul hiç olmasın / her pakette sağlansın |
| `Custom(name, fn)` | Proje kuralı |
| `when(cond_msg, condition).then(rule)` | Koşullu kural: sadece koşul doğruyken etkin (ör. OPERATIONAL'dayken periyot) |

**Kuralların nereden geldiği (esneklik)**
1. Bench varsayılanları: `Bench.rules()` → ör. `[Integrity(), NoUnknown(), LinkOk()]`. Her testte etkin.
2. Proje / modül: `rules.py` içindeki listeler; `pytestmark = pytest.mark.rules(HEARTBEAT_RULES)`.
3. Test: `@pytest.mark.rules(Counter(status, "counter"))` ya da gövdede `rules.add(...)` (fixture).
4. DUT durumuna bağlı: `when(dut.state == OPERATIONAL)`. Durum değişimi de bir olay olduğu için kurallar görür.

**Kapatma ve izin (hata enjeksiyonu testleri için)**
```python
@pytest.mark.allow("integrity")                     # bu test CRC'yi bilerek bozuyor: kural uyarıya düşer
def test_bad_crc_is_dropped(comm, rules):
    with rules.suspended("counter"):                # sadece bu blokta kapalı
        ...
    rules.expect_violation("integrity", count=1)    # beklenen ihlal: olmazsa FAIL
```
`allow` kuralı kaldırmaz, `warn`'a düşürür; ihlal yine raporda görünür. Hangi testte hangi kuralın kapatıldığı
raporda listelenir (gözden geçirme için).

**Sonuç ve rapor**
- `severity="fail"` ihlal: test FAIL (test gövdesi geçse bile). Eklenti bunu `pytest_runtest_call` sonunda yapar,
  bu yüzden ERROR değil FAIL sayılır.
- `severity="error"`: test ERROR (ortam: link koptu).
- `report.json` test başına `rules`: etkin kurallar, kapatılanlar, ihlaller (zaman, kural, sebep, mesaj).
- unittest: `self.rules` aynı motor; `tearDown`'dan önce değerlendirilir.

**Uygulama sırası:** motor + `Integrity` / `NoUnknown` / `LinkOk` (bench varsayılanı), sonra `Periodic` /
`Counter` / `Range`, sonra `when`, `allow`, `expect_violation`.

**Uygulandı (kararlar):**
- `asl_testing/testing/rules.py`: `Rule` (`name`, `severity`, `events`, `start()`, `on_event()`, `finish()`),
  `MessageRule` (mesaj nesnesi ya da sınıfı), `Violation`, `RuleResult` (`failures`, `errors`, `as_dict()`),
  `RuleEngine` (`begin`, `add`, `allow`, `suspended`, `expect_violation`, `violations`, `finish`, `on_event`,
  `on_violation` dinleyicileri, `last`). Hazır kurallar tablodaki gibi; `NotReceived(msg, during=None)`.
- Kural adı varsayılan sınıf adı küçük harf (`counter`); `name=` ile değişir. `Periodic.from_definitions` adları
  `periodic.<mesaj>`. Bilinmeyen ad `KeyError` (yazım hatası kaybolmasın).
- `when(lambda: ...).then(rule)`: koşul çağrılabilir (olay anında değerlendirilir); koşul her açıldığında kural
  baştan başlar. Mesaj değerine bağlı koşul `lambda: status.mode == 2` (mesaj nesnesi son değeri tutar).
- `suspended` girişte ve çıkışta `bus.flush()` yapar; çıkışta kural `start()` ile baştan başlar (sayaç, periyot).
  Adaptörün okuyup henüz yayınlamadığı paket bloktan sonra işlenebilir (asenkron).
- `allow` / `expect_violation` ihlalden sonra da çağrılabilir: önem derecesi `finish()`'te yeniden hesaplanır.
  Beklenen ihlalin önemi `expected`.
- Bench: `default_rules()` (varsayılan `Integrity`, `NoUnknown`, `LinkOk`), `bench.rules` motoru açılışta kurulur,
  olay yolunda bench'in tek abonesi; `reset()` → `rules.begin()`. `LinkOk` geldiği için `problems()` ve
  `warn_problems()` kaldırıldı (link sorunu artık uyarı değil ERROR).
- pytest: `rules` fixture'ı, `@pytest.mark.rules(...)`, `@pytest.mark.allow(...)` (`comm` fixture'ı reset'ten
  sonra uygular). `pytest_runtest_call` sarmalayıcısı `finish()` yapar: `fail` ihlali → FAIL (gövde geçse bile),
  `error` ihlali → `comm` teardown'unda ERROR. `report.json` test başına `rules`; trace'te `violation` kaydı.
- unittest: `self.rules`; `CommTestCase` test sonunda `finish()`: `fail` → `self.fail`, `error` → hata.
- Bilerek hata üreten 8 mevcut teste `self.rules.allow(...)` eklendi.
- Testler: `tests/test_rules.py`, `tests/test_pytest_rules.py`.

### 9.4 `@spec` alanları (standart taslağındaki Tablo 7-2 ve inceleme notlarına göre) (uygulandı)

```python
@spec(
    id="TC-DEV-104",
    title="Mod komutu sonrası durum",
    description="This test case verifies that; mod komutu alındığında cihaz 200 ms içinde "
                "görüş alanını NARROW olarak bildirir.",
    requirements=["SRS-101", "SRS-104"],
    level=Level.HSI,                                   # LLR / SWI / HSI / SYS
    technique=[Technique.EP, Technique.TIMING],        # EP, BVA, DOMAIN, DECISION_TABLE, STATE_TRANSITION,
                                                       # SCENARIO, COMBINATORIAL, FUNCTIONAL, FAULT_INJECTION,
                                                       # TIMING, ERROR_GUESSING, METAMORPHIC, RANDOM
    kinds=[Kind.NORMAL],                               # NORMAL (6.4.2.1) / ROBUSTNESS (6.4.2.2)
    preconditions=["DUT is OPERATIONAL", "PBIT passed"],
    postconditions=["DUT is OPERATIONAL"],
    priority=Priority.HIGH,
    suite="DEV.Modes",                           # rapor ve dokümantasyonda gruplama
    version="1.2",
    history=[
        Change("1.0", "2026-10-02", "İlk sürüm"),
        Change("1.1", "2026-11-15", "Süre 300 → 200 ms", requirement="SRS-104 rev B"),
        Change("1.2", "2026-12-01", "ikinci mod dönüşü eklendi", requirement="SRS-101 rev C"),
    ],
)
def test_mode_command(comm, dut): ...
```

- `description` spec'in içinde (inceleme notu 7.1). Kontroller (biçim, en az 8 kelime, gereksinim kimliği
  kalıbı, boş olmayan ön koşul) kütüphanede değil projede: `spec` doğrulayıcı alır (`spec.validators`),
  her proje kendi kurallarını koyar.
- `phase` spec'te değil marker'da (9.2): bir testin hangi fazda koştuğu koşum sırası, test tanımı değil.
- `preconditions` metin olarak rapora gider; uygulanması `dut.ensure` / fixture'larda.
- **Sürüm ve etki analizi:** `history`'deki `requirement="SRS-104 rev B"` testin hangi gereksinim revizyonuna
  göre yazıldığını tutar. Eklenti isteğe bağlı bir gereksinim dışa aktarımı (`--asl-requirements export.csv`:
  kimlik, revizyon) alırsa, revizyonu değişmiş gereksinimlere bağlı testleri raporda "etki analizi gerekli"
  diye listeler.
- `report.json`'da gereksinim tablosu `level`, `kinds` ve `technique` ile genişler: gereksinim başına normal /
  sağlamlık kapsamı görünür.
- Bugünkü `Spec`'ten farkı: `verifies` → `requirements`, yeni alanlar `level`, `technique`, `kinds`,
  `postconditions`, `priority`, `suite`, `version`, `history`. `extra` kalır.

**Uygulandı:** `asl_testing/testing/spec.py`: `Level`, `Technique`, `Kind`, `Priority` (str enum; metin de kabul:
`level="HSI"`), `Change(version, date, text, requirement)`, `parse_revision("SRS-104 rev B")`,
`Spec.revisions()`. `preconditions` / `postconditions` metin listesi. Boş alanlar `as_dict()`'te yazılmaz.
`spec.validators`: projenin kontrolleri (`Spec -> hata metni | None`), hatalar tek `ValueError`'da. `verifies`
kaldırıldı (geriye uyum yok, tek kullanım testlerdeydi). `report.json`: `requirements` girdilerinde `level`,
`kinds`, `technique`; yeni `coverage` (gereksinim → NORMAL / ROBUSTNESS sayısı), `suites`, `--asl-requirements
export.csv` (sütunlar `id, revision`, `report.read_revisions`) verilirse `impact`.

### 9.5 Önerilen uygulama sırası

1. 9.1 hata düzeltmesi (küçük, bağımsız).
2. 9.4 `@spec` alanları (rapor ve izlenebilirlik hemen fayda verir).
3. 9.3 kural motoru ve bench varsayılan kuralları.
4. 9.2 `Dut` ve fazlar (sahte DUT düğümüyle sim'de; PSU gelince güç).

## Tasarım 10: Sade yön: kurallar, reset kapsamı, güç (uygulandı)

Uygulandı (2026-12-08, bench-dev): 10.1 `rule()` (rules.py `FunctionRule`), `marks.py` (`use_rules`, `allow`,
`precondition`; pytest `comm` fixture'ı ve `CommTestCase.setUp` uygular; comm istemeyen pytest testi dekoratör
varsa comm'u alır), 10.3 / 10.6 `power.py`, `manual.py` (`Bench.create_power`, `create_manual`; eski
`Bench.power(on)` metodu kalktı, `bench.power` nesne; sim: `SwitchPower(device.power)`, `Manual.auto()`),
10.5 `bench.keep_message` / `keep_sending` / `stop_sending` (reset sadece testin mesaj ve periyodiklerini
kaldırır; testin `stop_all`'u bench'inkini durdurursa reset yeniden başlatır), 10.7 `@precondition`
(başarısız: `PreconditionFailed`, ERROR; trace'e kontrol), 10.8 `node.py` (`Node`, `@on`, `bench.node(ad)`,
`Bench.nodes()`, `on_open()` kancası), `rx_history.between(start, end)`. Örnekler `examples/usage/`, demo bench
`benches/demo.py`. 10.2 `reset = "class"` sonradan uygulandı (`Bench.begin_test`; unittest `setUpClass`, pytest sınıf
fixture'ı `_asl_class_reset`). Comm değişmedi.

Kullanıcı kararı (2026-12-08): olabildiğince sade. İlkeler:
- **Comm değişmez.** Tasarım 9 ve 10 `comm.py`'ye dokunmaz; yeni her şey yanında (bench, rules, dut, power).
  Comm'daki tek eklenti tasarım 8'deki `action_listeners` kancası (trace için).
- **Eski testler bench olmadan da koşar:** `Comm(adapter, projects)` + `open()` bugünkü gibi çalışır; bench,
  kurallar, DUT isteğe bağlıdır.
- Kural tanımlayabilmek birinci öncelik. Güç kaynağı varsa onunla, yoksa elle (manual step popup'ı).

### 10.1 Kural tanımlama ve bağlama (pytest ve unittest aynı)

Tanımlama: hazır kural (`Range(comut, "speed", 0, 100)`), kural fonksiyonu (`@rule`), `Rule` alt sınıfı.
```python
@rule(comut)                                     # comut'un her RX paketinde
def mode_is_valid(values):
    if values.mode not in (1, 2):
        return f"mode {values.mode}"             # ihlal sebebi; None: sorun yok
```
Bağlama: `@use_rules(...)` (sınıf ya da test), `@allow(ad)`, blokta `rules.suspended(ad)`, koşu boyunca
`Bench.default_rules()`. Sınıf / koşu seviyesinde mesaj **sınıfıyla** verilir (nesneler her testte yeniden
kurulur). `@pytest.mark.rules` / `allow` uyumluluk için kalır.
```python
@use_rules(mode_is_valid)
class TestMotor(CommTestCase):                   # pytest sınıfında da aynı
    @allow("integrity")
    def test_bad_crc(self):
        self.rules.expect_violation("integrity", count=1)
```
Hüküm test sonunda (bugünkü gibi). Kural kapsamı testtir; sınıf kapsamında reset (10.2) olsa da her test kendi
kural sonucunu alır.

### 10.2 Reset kapsamı: test (varsayılan) ya da sınıf

Reset zaten setUp'ta yapılıyor (`CommTestCase.setUp`, pytest `comm` fixture'ının kurulumu). Değişen: kapsam
seçilebilir.
- Varsayılan `reset = "test"`: her test temiz başlar (bugünkü).
- `reset = "class"`: sınıfın ilk testinden önce bir kez (unittest `setUpClass`, pytest sınıf kapsamı). Sınıftaki
  testler aynı mesaj nesnelerini ve history'yi paylaşır. Açılışı bir kez yapıp birkaç testle incelemek için:
```python
class TestPowerUp(CommTestCase):
    reset = "class"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.status = dut_status(DEVICE, HOST, 0x50, history=500)
        cls.start = cls.status.rx_history.mark()
        power_on()                                       # 10.3
        cls.op = cls.comm.wait_for(cls.status, lambda s: s.mode == OPERATIONAL, timeout=10, after=cls.start)

    def test_reaches_operational_in_time(self):
        first = self.status.rx_history.since(self.start)[0]
        self.assertLess(self.op.timestamp - first.timestamp, 2.0)

    def test_heartbeat_during_boot(self):
        recs = [r for r in self.status.rx_history.since(self.start) if r.seq <= self.op.seq]
        self.assertTrue(all(b.timestamp - a.timestamp <= 0.12 for a, b in zip(recs, recs[1:])))
```
Küçük ek: `rx_history.between(start, end)` (yukarıdaki liste filtresinin kısası).

### 10.3 Güç: PSU varsa PSU, yoksa elle (popup)

Tek arayüz, iki gerçekleme; bench hangisini kullanacağını verir:
```python
class Power:                                     # asl_testing/bench/power.py
    def on(self): ...
    def off(self): ...

class PsuPower(Power):                           # güç kaynağı gelince: psu.output(True/False)
class ManualPower(Power):                        # bugünkü manual step popup'ı: "Gücü ver, Tamam'a bas"
    def __init__(self, ask): self.ask = ask      # ask(text): mevcut popup fonksiyonu (dışarıdan verilir)
```
- Bench: `power()` → bir `Power` döndürür; varsayılan `ManualPower(ask)`, PSU tanımlı bench'te `PsuPower`.
- Testte: `bench.power.on()` / `off()` (ya da fixture `power`). Test aynı kalır; PSU gelince yalnız bench değişir.
- Mevcut popup kodu repoda yok (eski altyapıda); `ask` olarak verilir, import edilmez.

### 10.4 DUT: isteğe bağlı

`Dut` (tasarım 9.2, kodda var) kullanmak zorunlu değil. Yaptığı: DUT'un durum mesajını dinleyip
`dut.state`'i (OFF / BOOTING / OPERATIONAL / FAULT / LOST) güncel tutmak, `dut.ensure(OPERATIONAL)` ile
gerekirse güç verip beklemek. Güç `bench.power` (10.3) üzerinden. Kullanmayan test hiçbir şey görmez.

### 10.5 Reset sadece testin yaptığını geri alır (abone, periyodik, mesaj)

9.1'deki pencere kuralı üç şeye genişler: reset, son `reset()` ile `end_test()` arasında **test**in açtığı
aboneleri, başlattığı periyodikleri ve kurduğu mesajları geri alır. Testten önce kurulanlar (bench, düğüm,
`setUpClass`, session fixture) kalır. Sonuç: haberleşme koşu boyunca açık; bench ya da düğümün periyodik mesajı
testler arasında da basılmaya devam eder; Dut mesajlarını her testte yeniden kurmak gerekmez.
```python
class SimBench(Bench):
    def on_open(self):                                  # koşu boyunca: testler arasında da gönderilir
        self.keepalive = keepalive_msg(SRC, DEST, 0x70, direction=Direction.TX, tx=Timing(0.1))
        self.comm.start(self.keepalive)
```
Testin kendi `comm.start(msg)`'i test sonunda durur (bugünkü gibi).

### 10.6 Güç ve elle adımlar: `bench.power`, `bench.manual`

- `bench.manual`: operatöre adım ve soru. `step(metin)` (popup, Tamam), `verify(soru) -> bool` (Evet / Hayır;
  trace'e kontrol olarak yazılır, Hayır → FAIL). Popup kütüphanede yok; proje verir:
  `Manual(ask=popup_ok, confirm=popup_yes_no)`. Verilmezse konsol (`input`, pytest'te `-s` gerekir).
- `bench.power`: `on()`, `off()`, `cycle(off_time=1.0)`. PSU tanımlı bench'te PSU; değilse elle:
  `ManualPower(bench.manual)` → `manual.step("Gücü verin")`.
```python
class Lab1(Bench):                                  # güç kaynağı var
    def power(self): return PsuPower(Psu("TCPIP::10.0.0.5"))
class Lab2(Bench):                                  # yok: popup
    def manual(self): return Manual(ask=popup_ok, confirm=popup_yes_no)
# test (iki bench'te de aynı)
bench.power.cycle()
assert bench.manual.verify("Ekranda açılış logosu görünüyor mu?")
```

### 10.7 Ön koşul (pytest ve unittest)

Bugün: pytest'te fixture, unittest'te `setUp`; ön koşul hata verirse test ERROR (FAIL değil). `@spec(preconditions=...)`
yalnız metin. Sade ek: `@precondition(fn, ...)` dekoratörü, iki yapıda da test gövdesinden önce çalışır, trace'e
yazılır, başarısızsa ERROR "ön koşul sağlanmadı: ...".
```python
def dut_operational(bench):
    bench.dut.ensure(State.OPERATIONAL)

@precondition(dut_operational)
def test_mode(comm): ...                            # unittest metodunda da aynı
```

### 10.8 Düğüm (`Node`) ve testten kontrolü

Ertelenme sebebi karmaşıklık değil, sadelik isteğiydi (taban ~50 satır). 10.5 ile daha da küçülür (mesajlar ve
periyodikler reset'te kalır). Testten kontrol: düğüm sıradan bir Python nesnesi; test `bench.node("motor")` ile
alır, özniteliğini / metodunu çağırır. Senaryo test sonunda varsayılana döner (`node.reset()`).
```python
class MotorNode(Node):
    scenario = "normal"                             # "normal" | "no_answer" | "bad_crc"
    @on(MessageReceived, request)
    def answer(self, values):
        if self.scenario == "no_answer":
            return
        self.send(self.status, corrupt=self.scenario == "bad_crc")

def test_timeout_when_motor_silent(comm, bench):
    bench.node("motor").scenario = "no_answer"      # bu test için fail senaryosu
    ...
```

### 10.9 Dut ne için

Durumu test kendisi de kontrol edebilir; Dut'un katkısı: "çalışır duruma getir" tek yerde (`ensure`: kapalıysa
güç ver, FAULT ise güç çevrimi, bekle), arka planda LOST / FAULT fark etme, açılış süreleri. Bunlar gerekmiyorsa
kullanılmaz; zorunlu değil.

### Ertelendi / çıkarıldı
- `comm.events` (olay kuyruğu, `ev.on`): ertelendi; doğrulama için `wait_for` + history yeterli.
- Alan bazında sayaç kontrolü (`check_rx`): ertelendi; `Counter` kuralı elle eklenir.
- `when="now"` / `fail_fast`, `RuleViolated` olayı: ertelendi.
- Faz başına tek giriş / çıkış, Dut mesajlarının faz boyunca korunması, faz kuralları: çıkarıldı; yerine
  sınıf kapsamlı reset (10.2).
- Düğüm başına trace: çıkarıldı; trace tek, kayıtta kaynak (`source`) alanı.

## Tasarım 11: Birden fazla adaptör, HttpCom olmadan seri (Moxa USB) ve UDP Ethernet

Hedef (kullanıcı, 2026-12-08): HttpCom devrede değilken DUT ile doğrudan konuşmak. Seri hatlar USB'ye takılan
Moxa adaptörü üzerinden, Ethernet hatları doğrudan PC'nin ağ kartından UDP ile. Aynı bench'te ikisi birlikte,
gerektiğinde HttpCom ile karışık. İlkeler: **Comm değişmez**, testler değişmez, mesaj / kanal tanımları değişmez;
sadece bench'te adaptör seçimi değişir.

Kullanıcı cevapları (2026-12-08) ve kararlar:
- Moxa USB ile takılıyor (UPort tipi): sürücüsü Windows'ta her portu bir **COM portu** olarak gösterir (Aygıt
  Yöneticisi → Bağlantı noktaları: "COM5" gibi). Bu yüzden tek yol: COM portunu pyserial ile açan `SerialAdapter`.
  TCP / Moxa ağ modları (Real COM / TCP Server ağa bağlı NPort içindir) kapsam dışı.
- Ethernet: karşı uçlar PC, **UDP**. Sadece `UdpAdapter`; TCP kapsam dışı.
- Paket sınırı projeye bağlı (bazı projelerde başlangıç baytları var): splitter **proje bazında ayarlanır** (11.3).
  Uzunluk alanı tüm paketi sayıyor (kullanıcı, 2026-12-09): `length_adds` varsayılanı 0.
- Elle okuma (`manual`): hat adaptörlerinde **yok**, karar verildi. Seri ve UDP veriyi kendiliğinden getirir; bekletmek
  tampon taşmasına yol açar. `manual` yalnız HttpCom'da kalır; `bench.receive` eklenmez.
- Filtre: **genel filtre adaptör tabanında** (kullanıcı önerisi, 2026-12-09; 11.5). Filtrenin tanımı ve hesabı tek yerde,
  uygulaması adaptöre bırakılır: HttpCom donanıma yazar, donanımı olmayan adaptör yazılımda uygular.
- Birden fazla Moxa / port: her port bir COM portu ve bir kanal; istenen sayıda (11.2).

### 11.1 Ana fikir: adaptör seti (`AdapterSet`)

Comm bugün tek bir `Adapter` görür. Birden fazla adaptör, `Adapter` sözleşmesini uygulayan bir **birleşik
adaptör** ile verilir; Comm onu tek adaptör sanır:
```
Comm ──► AdapterSet ──► kanal → adaptör tablosu
                         ├─ SerialAdapter   (Moxa USB → COM5, COM6: CONTROL, SER2)
                         ├─ UdpAdapter      (DIAG)
                         └─ HttpComAdapter  (BUS_A)   # isteğe bağlı, karışık istasyon
```
- `send(ch, wire)`, `receive(ch)`, `reads(ch)`: kanalın adaptörüne gider.
- `open(sink)`: her adaptörü kendi sink sarmalayıcısıyla açar (11.4 saat); biri açılamazsa açılanlar kapatılır,
  hata yükselir. `close()`: hepsini ters sırada kapatır.
- `get_config` / `set_config` / filtreler: hedefin (kanal ya da mesaj) adaptörüne gider.
- `manual`: set için `False`; karışık sette HttpCom adaptörü manual ise kendi kanallarında `comm.receive` bugünkü gibi
  `AdapterSet.receive(ch)` üzerinden çalışır (set, `manual` kontrolünü kanalın adaptörüne sorar: `manual_for(ch)`,
  Comm'daki tek satırlık `adapter.manual` kontrolü için set `manual` özelliğini "en az bir manual adaptör var" olarak verir).
- Bir kanal tam olarak bir adaptörde olmalı: aynı kanal iki adaptörde ya da hiçbirinde değilse `AdapterSet(...)`
  kurulurken `ValueError` (kanal adıyla).

**Kanal hangi adaptörü kullanacağını nereden bilir?** Kanal bilmez, bilmesi de gerekmez: kanal projeye aittir
(interface no, protokol, framing), hangi adaptöre bağlı olduğu istasyona aittir. Eşleme bench'te, her adaptörün
kurucusunda verilen kanal listesidir; `AdapterSet` bu listelerden `kanal → adaptör` tablosunu kurar. Aynı proje
başka bir bench'te başka eşlemeyle koşar (aynı `CONTROL` kanalı lab1'de HttpCom'da, lab2'de Moxa'da):
```python
class Lab3Bench(Bench):                              # karışık: HttpCom + Moxa aynı anda
    def adapters(self):
        return {
            "httpcom": RealHttpComAdapter(client, channels=[MyChannels.DIAG, MyChannels.BUS_A]),
            "moxa":    SerialAdapter({MyChannels.CONTROL: SerialPort("COM5", baudrate=115200)}),
        }
# AdapterSet tablosu: DIAG → httpcom, BUS_A → httpcom, CONTROL → moxa
```
Kurulumda denetim: bir kanal iki adaptörde → `ValueError`; projede RX mesajı olan bir kanal hiçbir adaptörde yok →
açılışta uyarı (bugünkü "kanal okunmuyor" uyarısı). `bench.adapter.adapter_of(ch)` hangi adaptörde olduğunu söyler.

Bench'te:
```python
class Lab2Bench(Bench):                              # HttpCom yok: Moxa (USB) + UDP
    name = "lab2"
    projects = [ProjectBase]
    def adapters(self):
        return {
            "moxa": SerialAdapter({MyChannels.CONTROL: SerialPort("COM5", baudrate=115200),
                                   MyChannels.SER2:    SerialPort("COM6", baudrate=460800, parity="E")}),
            "udp":  UdpAdapter({MyChannels.DIAG: Udp(local=("0.0.0.0", 5001), remote=("192.168.1.50", 5000))}),
        }
```
`Bench.open()` birden fazla adaptör görünce `AdapterSet`'i kendisi kurar (kanallar her adaptörün kendi
tablosundan). `bench.adapter` → `AdapterSet`, `bench.adapters_by_name["moxa"]` → tek adaptör. Bugünkü
"birden fazla adaptör: NotImplementedError" kalkar. Tek adaptörlü bench'ler aynen kalır. COM port ve IP
bilgisi bench'te (istasyona özel), kodda sabit değil; artık istasyon dosyasında (11.12).

### 11.2 Hat adaptörleri (`adapter/link/`)

Ortak taban `LinkAdapter`: kanal başına bir **bağlantı** (COM portu / UDP soketi) ve bir okuma thread'i.
| Sınıf | Hat | Bağlantı |
|---|---|---|
| `SerialAdapter` | USB Moxa (COM portu) ya da PC'nin seri portu; RS-422 / RS-232 farkı Moxa'nın port ayarı | `SerialPort(port, baudrate, bytesize=8, parity="N", stopbits=1)` (pyserial) |
| `UdpAdapter` | Doğrudan Ethernet, UDP | `Udp(local=(ip, port), remote=(ip, port))` |

`LinkAdapter` tabanının yaptıkları (alt sınıf sadece `connect`, `read`, `write`, `disconnect` yazar, ~30 satır):
- `open(sink)`: bağlantıları açar, tamponu temizler (seri: `reset_input_buffer()`, UDP: bekleyenleri okuyup atar),
  kanal başına `Link-<kanal>` thread'i başlatır. Thread okur ve hemen
  `sink.deliver(ch, Polled([Received(data, time.time())]))` çağırır (HttpCom'daki gibi okuma ve işleme aynı thread).
  Okuma hatası → `sink.fail(ch, error)` → `LinkError` (LinkOk kuralı testi ERROR yapar).
- `send(ch, wire)`: bağlantıya yazar, gönderim anını (host saati) döner; yazamazsa `AdapterError`.
- Okuma zaman aşımlı (50 ms) yapılır ki `close()` thread'i bekletmesin. `close()`: thread'leri durdurur, portları kapatır.
- USB çıkarılırsa / port kaybolursa: okuma hatası `LinkError`; adaptör 1 s arayla portu yeniden açmayı dener
  (her başarısız deneme loglanır, tekrar açılınca `RxRestored` benzeri bilgi logu).
- `reads(ch)`: kanal tablosunda mı. Config: bağlantı ayarı (baud, IP) kurucuda; `get_config` mevcut ayarı döner,
  `set_config(ch, baudrate=...)` seri portu yeniden ayarlar (pyserial bunu açıkken destekler).
- pyserial isteğe bağlı import: seri kanalı olmayan bench'te kurulu olması gerekmez.

**Birden fazla Moxa / port.** Her Moxa portu Windows'ta ayrı bir COM portudur (2 portlu bir Moxa → COM5, COM6; ikinci
bir Moxa → COM7, COM8). Kural: **bir port = bir kanal**. Tek `SerialAdapter` istenen sayıda port alır, her port kendi
thread'inde okunur; hangi Moxa'dan geldiği önemli değildir:
```python
"moxa": SerialAdapter({MyChannels.CONTROL: SerialPort("COM5", baudrate=115200),    # 1. Moxa, port 1
                       MyChannels.SER2:    SerialPort("COM6", baudrate=460800),    # 1. Moxa, port 2
                       MyChannels.SER3:    SerialPort("COM7", baudrate=115200)})   # 2. Moxa, port 1
```
COM numarası Windows'ta değişebileceği için (USB başka yuvaya takılınca) port adı yerine Moxa'nın seri numarası +
port sırasıyla da seçilebilir: `SerialPort.find(serial="TA1234", index=1)` (pyserial `list_ports`). Aynı port iki
kanala verilirse kurulumda `ValueError`.

**UDP'de kanallar.** Varsayılan: her kanal kendi yerel portu (`Udp(local=("0.0.0.0", 5001), ...)`), tek soket bir
kanal. İkinci yol (gerekirse): birden fazla kanal aynı yerel portu paylaşır, adaptör gelen datagramı **gönderenin
adresine** (`remote`) göre kanala ayırır; adresi hiçbir kanala uymayan datagram bilinmeyen paket olur.

### 11.3 Bayt akışından paket çıkarma (proje bazında splitter)

HttpCom ve UDP tam paket verir; seri hat **bayt akışı** verir: bir okumada yarım paket ya da birden fazla paket
gelebilir. Bugünkü `Splitter.split(data)` durumsuz. Eklenecek `framing.StreamSplitter`: kalan baytları tutar,
tam paketleri döner. Proje yalnızca **ayar** verir, kod yazmaz:
```python
# projects/<proje>/framing.py
CONTROL_SPLIT = LengthSplitter(
    sync=b"\xA5\x5A",         # başlangıç baytları; yoksa b"" (o projede verilmez)
    length_at=16,              # uzunluk alanının paketteki yeri (bayt)
    length_size=2,             # uzunluk alanının boyu
    endian="little",
    length_adds=20,            # paket boyu = alan değeri + length_adds (alan neyi sayıyorsa ona göre)
    max_length=4096)           # bundan büyük çıkarsa bozuk sayılır, senkron aranır

class MyChannels(ChannelSet):
    CONTROL = Rs422Channel(0, Framing(splitter=CONTROL_SPLIT))
```
- `sync` varsa: tampon `sync`'ten başlamıyorsa sonraki `sync`'e atlanır; atlanan baytlar bilinmeyen paket olur
  (`UnknownReceived`, NoUnknown kuralı görür). `sync` yoksa: uzunluk tutarsız (0 ya da `max_length` üstü) çıkarsa tampon
  atılır ve sonraki okumadan başlanır (senkron arayacak işaret olmadığı için).
- Uzunluk alanı yoksa: `FixedSplitter(size)` (her paket aynı boy). Hiçbiri uymuyorsa proje `StreamSplitter`'dan
  türetip `length(head)` yazar (kaçış yolu).
- Mesajın `messageLength` alanı zaten başlıkta; `LengthSplitter.from_message(ProjectBase)` alan yerini ve boyunu mesaj
  sınıfından alır (projede tekrar yazmaya gerek kalmaz).
- Bir kanalı tek thread okuduğu için kilit gerekmez; açılışta ve port yeniden açılınca `reset()`.
- `RxSink` / `frames_of` değişmez: splitter zaten her `Received` için çağrılıyor. Aynı kanal HttpCom'lu bench'te de
  çalışır (HttpCom tam paket verir, splitter tek paketi aynen döner).

### 11.4 Zaman

`RxSink` tek bir saat tutar ve paket zamanlarıyla ilerletir. Hat adaptörleri zaman damgası olarak host saatini
(`time.time()`) verir; saf Moxa + UDP bench'inde her şey host saatinde, çevirme yok. Karışık sette HttpCom kendi
saatini verir; `AdapterSet` HttpCom'un sink'ini sarar ve zamanı host saatine çevirir (ilk paketteki
`host_time - timestamp` ofseti, sonra yavaş düzeltme). Comm'daki tek saat ve RX zaman aşımı denetimi değişmez.

### 11.5 Genel filtre, uygulaması adaptörde

Kullanıcı önerisi (2026-12-09): filtre genel olsun, adaptöre bırakılsın; HttpCom'da zaten var, olmayan adaptörlere
mekanizma eklensin. Değerlendirme: doğru yer burası. Filtrenin **ne olduğu** (hangi mesaj, hangi baytlar) her
adaptörde aynıdır; **nasıl uygulandığı** adaptöre özeldir. Bugün filtre durumu ve hesabı HttpCom adaptörünün içinde;
tabana taşınır:
- `adapter/filters.py` (bugünkü `adapter/httpcom/filters.py` buraya taşınır): `signature_filter(msg, offset)` ve
  `matches(groups, wire)` (OR'lanan gruplar, grup içi AND'lenen `(bayt yeri, değer)`), adaptörden bağımsız.
- `Adapter` tabanı filtre API'sinin hepsini bir kez yazar: `add_filter`, `remove_filter`, `set_filter`, `clear_filter`,
  `get_filter`. Kanal başına filtreyi kendisi tutar ve her değişiklikte tek bir kancayı çağırır:
  `apply_filter(channel, kind, groups)`.
- Varsayılan `apply_filter` **yazılımsal**: filtreyi saklar; taban, adaptörün okuduğu paketi sink'e vermeden önce
  `matches` ile süzer (eşleşmeyen atılır ve sayılır: `adapter.filtered(ch)`). Donanımı olmayan her adaptör (seri, UDP,
  ileride CAN) bunu hiç kod yazmadan alır.
- `HttpComAdapter.apply_filter` **donanıma** yazar (bugünkü `write_filter` isteği); yazılımsal süzme kapalıdır, paket
  zaten gelmez. `get_filter` HttpCom'dan okur (gerçek durum).
- Filtre desteği hiç istenmeyen bir adaptör `apply_filter`'da `AdapterError("not supported")` verir (bugünkü varsayılan
  davranışın yerini alır).
- Sonuç: test ve bench her adaptörde aynı çağrıyı yapar (`bench.adapter.add_filter(status)`); `AdapterSet` çağrıyı
  kanalın adaptörüne yönlendirir. Varsayılan: filtre yok (öneri: normalde kullanmayın, beklenmeyen paket NoUnknown ile
  görünsün).
- Bu değişiklik HttpCom tarafında davranış değiştirmez (aynı istekler, aynı testler); kod HttpCom adaptöründen tabana taşınır.

### 11.6 Ne değişir, ne değişmez

| Parça | Değişiklik |
|---|---|
| `Comm`, `TxScheduler`, `RxSink`, `Dispatcher`, `RxWatchdog`, mesajlar, testler | Yok |
| `adapter/set.py` (yeni) | `AdapterSet` (~120 satır) |
| `adapter/base.py`, `adapter/filters.py` | genel filtre (API + yazılımsal süzme, ~60; HttpCom'dan taşınır) |
| `adapter/httpcom/adapter.py` | filtre API'si tabana geçer, sadece `apply_filter` (donanıma yazma) kalır |
| `adapter/link/` (yeni) | `LinkAdapter` (~140), `SerialAdapter` (~60, çoklu port, `SerialPort.find`), `UdpAdapter` (~60, paylaşılan port) |
| `channel/framing.py` | `StreamSplitter`, `LengthSplitter`, `FixedSplitter` (~80) |
| `bench.py` | birden fazla adaptörde `AdapterSet` kurar (~10) |
| `projects/<proje>/` | seri kanallara splitter ayarı (proje verir) |
| `benches/lab2.py` (yeni) | Moxa + UDP istasyonu örneği |

### 11.7 Test edilebilirlik

- Donanımsız: seri için pyserial'in `loop://` adresi, UDP için 127.0.0.1 üzerinde iki soket.
- Splitter: yarım paket, iki paket bir arada, sync kayması, bozuk uzunluk, sync'siz proje.
- `AdapterSet`: iki `FakeHttpComAdapter` ile yönlendirme, açılış hatasında geri alma, config / filtre yönlendirme.
- Port kaybı: okuma hatası veren sahte bağlantı ile `LinkError` ve yeniden açma.
- Gerçek donanım kabul testi (yerelde): Moxa'nın iki portu kabloyla birbirine bağlanır (TX→RX), aynı bench'te iki
  kanal; biri gönderir diğeri alır.

### 11.8 Thread'ler

Kanal başına okuma thread'i (`Link-CONTROL`, `Link-DIAG`), kanal başına `Tx-<kanal>` (bugünkü), `RxWatchdog`, abone
thread'leri. Adaptör başına ek thread yok.

### 11.9 Uygulama sırası (öneri)

1. `StreamSplitter` / `LengthSplitter` / `FixedSplitter` + testleri; genel filtreyi tabana taşı (HttpCom testleri aynen geçmeli).
2. `LinkAdapter` + `UdpAdapter` + yerel UDP testleri.
3. `AdapterSet` + bench'te otomatik kurulum; iki fake ile testler.
4. `SerialAdapter` (Moxa USB, COM portu) + `loop://` testleri.
5. Yazılımsal filtre, karışık sette saat çevirme, `benches/lab2.py`.

### 11.11 Uygulandı (2026-12-09, bench-dev 1f50d86..f5877ab)

Kullanıcı onayıyla 11.9 sırasıyla kodlandı (270 test, örnekler 65 pytest / 26 unittest):
- `channel/framing.py`: `StreamSplitter` (durumlu, `reset`, `pending`), `LengthSplitter(length_at, length_size=2,
  endian, length_adds=0, sync=b"", max_length)`, `LengthSplitter.from_message(cls, field="messageLength", offset)`,
  `FixedSplitter(size, sync)`. Tasarımdan fark: akış splitter'ı ayrı bir alanda, **`Framing(stream=...)`**; onu bayt
  akışı okuyan adaptör (hat adaptörü) yazılımsal filtreden önce uygular. `Framing.splitter` (okuma başına, durumsuz,
  frame'de) aynen kalır; böylece bir akış iki kez bölünmez. HttpCom tam paket verdiği için `stream`'i kullanmaz.
  Atlanan / bozuk baytlar ayrı bir paket olarak verilir (frame'de bilinmeyen paket).
- `adapter/filters.py` (HttpCom'dan taşındı): `signature_filter`, `matches`, `passes`, `KINDS` (NONE / INCLUSIVE /
  EXCLUSIVE). `Adapter` tabanı filtre API'sinin tamamını yazar, kanal başına filtreyi tutar, `apply_filter(channel,
  kind, groups)` kancasını çağırır. Tasarımdan fark: varsayılan `apply_filter` **"not supported"** verir; filtreyi
  kendisi uygulayan adaptör onu yazar (HttpCom: donanıma `write_filter`, `get_filter` donanımdan okur; LinkAdapter:
  sadece saklar, okuma thread'i `passes` ile süzer, `filtered(ch)` atılanları sayar).
- `adapter/link/`: `LinkAdapter` (port tablosu `{kanal: ayar}`, `port_key`, `connect/read/write/disconnect/drain/route`
  kancaları, port başına `Link-<kanal>` thread'i, okuma 50 ms, kayıp port `sink.fail` + 1 s arayla yeniden açma,
  `send` host zamanı, `receive` → AdapterError, `host_clock = True`); `UdpAdapter` + `Udp(local, remote)` (ortak yerel
  port: gönderen adresine göre kanal, `bound(ch)`); `SerialAdapter` + `SerialPort(port, baudrate, bytesize, parity,
  stopbits)`, `SerialPort.find(serial, index)` (her açılışta aranır), `get_config/set_config` hat ayarları. pyserial
  isteğe bağlı.
- `adapter/set.py`: `AdapterSet` (`routes`, `adapter_of`, `name_of`, açılışta geri alma, ters sırada kapama,
  config / filtre yönlendirme, `manual` = herhangi biri, `manual_for(ch)`; kendi saati olan adaptörün zamanı host
  zamanına çevrilir: en küçük `host - adaptör` ofseti, büyüyen ofseti yavaşça izler). `Adapter.host_clock`,
  `Adapter.manual_for(ch)` tabana eklendi; RX zaman aşımı denetimi `manual_for` kullanır (Comm değişmedi).
- `Bench.open()`: birden fazla adaptörde `AdapterSet` kurar. `benches/lab2.py` (Moxa COM5/COM6 + UDP).
  Örnek projede CONTROL ve SER2'ye `Framing(stream=LengthSplitter(length_at=12, ...))` eklendi.
- Örnekler: `examples/usage` bölüm 11 (pytest) / 6 (unittest), `MixedBench` (HttpCom + UDP, 127.0.0.1).

### 11.12 İstasyon dosyası, son hali (kullanıcı, 2026-12-09; UYGULANDI, bench-dev db68625)

Önceki iki biçimin (e541b21 `[interfaces]` → sürücü, 1d3afce `[adapters]` + `[interfaces]`) yerini alır. Kullanıcı
kararları: kanal yalnızca mantıksal ad; istasyon dosyasında her arayüz tek satır; HttpCom INI'si ve config'i de bu
dosyada; istasyonu hazırlamak test koşusunun değil ayrı bir aracın işi; klasik Bench yolu da kalır.

**Kanal: yalnızca mantıksal ad.** `Channel("rs422.p1")` → link `rs422`, port `p1`; `channel.key = "rs422.p1"`.
Kanal adaptörü bilmez. Eski yazım `Rs422Channel(0)` aynen çalışır (`key = "rs422.0"`). HttpCom arayüz numarası
port adının rakamlarıdır (`p1` → 1); istasyon satırındaki `interface = N` bunu değiştirir.

**İstasyon dosyası** `stations/<ad>.toml`:
```toml
project  = "dev.project:DevProject"            # mesaj tabanı (modül:Sınıf); proje kökü sys.path'e eklenir
channels = "dev.channels:DevChannels"          # isteğe bağlı (yoksa mesajların kanalları)
bench    = "dev.benches:DevBench"              # isteğe bağlı: istasyonu genişleten Bench (güç, operatör)

[httpcom]                                      # via = "httpcom" satırlarının servisi
url = "http://127.0.0.1:8080"                  # çalışıyorsa burada cevap verir
ini = "C:/HttpCom/config/httpcom.ini"
ini_format = "dev.station_tools:DevIni"        # INI biçimi (IniFormat; yoksa SimpleIni örnek biçimi)
start = "C:/HttpCom/HttpCom.exe"
stop = "taskkill /IM HttpCom.exe /F"
client = "dev.station_tools:make_client"       # function(ayarlar) -> HttpClient (adaptör ve araç)

[interfaces]                                   # kanalın adı = { via, o hattın bütün ayarları }
"rs422.p1"    = { via = "httpcom", com = "COM3", baudrate = 115200, config = { buffersize = 500 } }
"rs485.p1"    = { via = "serial", com = "COM6", baudrate = 9600 }
"ethernet.p1" = { via = "httpcom", ip = "192.168.1.50", port = 5000, local_port = 5001 }
"ethernet.p2" = { via = "udp", ip = "192.168.1.51", port = 5000, local_port = 5002 }

[psu]
address = "TCPIP::10.0.0.5"
```
- `via` kayıt tablosundan (`station/via.py`, `@via(ad, keys, links, check, place, status, apply)`; türler
  `station/vias/` altında dosya başına, kendiliğinden yüklenir; kütüphane dışı `via = "modül:Sınıf"`): `httpcom`, `serial`, `udp`,
  `sim`. Her tür aldığı anahtarları, taşıdığı link'leri, kendi denetimini ve "yer"ini (COM portu, yerel UDP portu,
  HttpCom protokol + no) söyler; aynı yer iki satırda hatadır. Bench her via için bir adaptör kurar
  (`bench.adapters_by_name["serial"]`); birden fazlaysa AdapterSet.
- HttpCom satırında `config` dışındaki ayarlar INI'ye gider; `config = {...}` hattın protokolünün config sınıfıyla
  (EthernetConfig, Rs422Config) denetlenir ve adaptör açılırken yazılır. `httpcom_config.py` kaldırıldı, içeriği
  `stations/lab1.toml`'da.
- Yer: proje kökü `pyproject.toml` ya da `pytest.ini` olan klasör; istasyonlar `<kök>/stations` (`--stations-dir`,
  `ASL_STATIONS`, `[tool.asl] stations`). `--station` ad ya da yol alır. `stations/local.toml` (repoya girmez) üstüne
  yazılır. `pyproject.toml [tool.asl]`: `project`, `channels`, `bench` her dosyanın varsayılanı (dosyadaki geçer),
  `station` hiçbir şey seçilmediğinde kullanılan istasyon.
- Seçim: pytest `--station=lab2`; unittest `ASL_STATION=lab2`; Bench sınıfındaki `station = "lab2"` yalnızca
  varsayılan. pytest seçimi ortam değişkenine yazmaz (`use_station`).
- Denetim açılıştan önce, hepsi tek `StationError`'da: satırı olmayan kanal, kanalı olmayan satır, bilinmeyen via /
  anahtar / config anahtarı, link'i taşımayan via, aynı yer iki satırda.
- Hazırlık kontrolü: açılışta yalnızca hızlı kısım (`ready()`: HttpCom cevap veriyor, INI güncel). Hazır değilse
  test başlamaz: "run: asl station apply lab2". `--no-station-check` / `ASL_STATION_CHECK=0` / `check_station = False`
  kapatır.

**Araç: `asl station status|check|apply <istasyon>`** (`python -m asl_testing.station`; Python'dan `check()`,
`apply()`; çıkış kodu 0 hazır, 1 fark var, 2 dosya hatası). `check` hiçbir şey değiştirmez. `apply` sırayla: servis
çalışmıyorsa başlatır ve `url` cevap verene kadar bekler; INI farklıysa yazar ve servisi yeniden başlatır;
`config` değerlerini okur, farklı anahtarları gönderir (yalnızca dosyada yazılı anahtarlar); seri ve UDP portlarını
açıp kapatır; sonra yeniden kontrol eder. Zaten doğru olanı yapmaz (iki kez çalıştırmak güvenli).

**INI biçimi kullanıcıda.** Gerçek INI biçimi paylaşılamadığı için asl_testing yalnızca tarafsız bir liste üretir
(`IniLine`: ad, HttpCom protokolü, arayüz no, link, satırın ayarları). `IniFormat` (üç metot: `sections`, `read`,
`write`) bunu dosyaya çevirir; projede yazılır ve `[httpcom] ini_format` ile verilir. `SimpleIni` uydurma bir örnek
(`[rs422.1]` bölümleri). Yalnızca istasyon satırlarının bölümleri karşılaştırılır ve yazılır, diğerleri kalır.
Servis de değiştirilebilir (`[httpcom] service = "modül:Sınıf"`, `Service`: running / start / stop).

**Klasik yol** kalır: `create_adapters()` yazan Bench alt sınıfı (`benches/lab2.py`; pytest `--bench=lab2`,
unittest `use_bench(Lab2Bench)`). İki yol birleşebilir: TOML'dan kurulan bench bir sınıfla genişletilir
(`bench = "modül:Sınıf"`, sınıf `create_adapters` yazmaz, `create_power` vb. yazar). Eski `adapters()` adı çalışır.

**Örnek proje** `examples/station_project/`: `dev/` (kanallar, mesajlar, DevBench, ClassicLab2Bench, DevIni,
make_client), `stations/` (lab1 HttpCom, lab2 Moxa + UDP, lab3 karışık, sim, local.toml.example), `tests/` (pytest,
unittest, INI ve config örneği), README.

### 11.10 Kalan sorular

- 1553 HttpCom olmadan bu tasarımın dışında (ayrı kart / sürücü gerekir).
- UDP'de port paylaşımı (bir portta birden fazla kanal) gerçekten gerekirse ikinci yol açılır; varsayılan kanal başına port.

## Tasarım 12: Güç kaynağı, modelden bağımsız (kullanıcı, 2026-12-09; UYGULANDI)

İstek: laboratuvardaki güç kaynaklarından biri CPX400DP (iki çıkış, 60 V / 20 A, LAN). Başka modeller de var, bu
yüzden katman modele bağlı olmamalı: ortak bir arayüz, modelin istasyon dosyasında `type` ile seçilmesi, her modelin
tek dosya olması. Gerilim ve akım değerleri istasyon dosyasında tanımlanmalı, testte değiştirilebilmeli ve test
bitince geri gelmeli.

- `asl_testing/psu/`:
  - `base.py`: `Psu` arayüzü ve `@psu_type` kaydı. Arayüz şunları sağlar: `set_voltage`, `set_current`, `set_ovp`,
    `output(on, n=None)`, `is_on`, `measure` (Reading), `settings` (Setting), `identify`, `close`. Taban çıkış
    numarasını ve aralığı komut gitmeden denetler, ayarı geri okuyup doğrular. Ayrıca `make_psu([power])`,
    `check_power` ve `switched`.
  - `transport.py`: `TcpTransport` (LAN), `SerialTransport` (USB ya da RS-232), `VisaTransport` ve `@transport`
    kaydı. Bağlantı türü bir ayardır (`transport = "tcp"`), modelden ayrıdır.
  - `cpx400dp.py`: komutlar kılavuzdan alındı. Kullanılan komutlar: `V<N>`, `I<N>`, `OVP<N>`, `OP<N>`, `OPALL`,
    `V<N>?`, `I<N>?`, `V<N>O?`, `I<N>O?`, `*IDN?`, `TRIPRST`. TCP portu 9221. **Gerçek cihazda denenmedi.**
  - `sim.py`: `SimPsu` (`type = "sim"`) ve `CpxEmulator`. Emülatör CPX400DP komut setini bellekte ya da TCP
    üzerinden cevaplar; sürücü testleri onunla yapılır.
- İstasyon dosyası (`[psu]` bölümünün yerini alır):
  ```toml
  [power]
  type = "cpx400dp"
  host = "10.0.0.5"            # transport = "serial", com = "COM8" ile USB / RS-232
  switch = [1, 2]              # bench.power.on() / off() bu çıkışları açar / kapatır
  off_time = 2.0
  [power.output.1]
  voltage = 28.0
  current = 1.5
  ovp = 32.0
  ```
  Bölüm, istasyon denetiminde hiçbir şey açılmadan kontrol edilir. Denetlenenler: model, bağlantının gerekli
  anahtarları, çıkış numarası ve aralık.
- `PsuPower(psu, outputs, defaults, off_time)`:
  - Açılışta `[power.output.N]` değerlerini yazar.
  - `bench.power.set(voltage=, current=, ovp=, output=)` değerleri değiştirir. `output` verilmezse anahtarlanan
    bütün çıkışlar değişir.
  - `bench.power.measure()` ölçüm yapar, `bench.power.psu` cihazın kendisini verir.
  - Test penceresine uyar: `begin_test` başlangıç değerlerini tutar, `end_test` testin değiştirdiğini geri alır,
    `reset` dosyadaki değerlere döner. `reset = "class"` kullanıldığında `setUpClass` içinde verilen değerler
    sınıfın testleri boyunca kalır.
  - Çıkışlar sırayla açılır, ters sırayla kapanır.
- `Bench.create_power()` varsayılanı: `[power]` varsa `PsuPower`, yoksa `ManualPower`. Klasik yolda bench
  `PsuPower(Cpx400dp(transport=TcpTransport(...)), ...)` yazar.
- `asl station status` güç kaynağının cevap verip vermediğini ve değerleri gösterir. `apply` değerleri yazar,
  çıkışları açıp kapatmaz.
- Yeni model eklemek için `psu/<model>.py` dosyasına `@psu_type("ad")` ile tek bir sınıf yazılır ve
  `psu/__init__.py` içinde import edilir.

### 12.1 Operatör popup'ı istasyon dosyasında, seri güç kaynağı, tam örnek proje (2026-12-09)

- `[manual]` bölümü: `ask` ve `confirm` değerleri `"modül:fonksiyon"` biçiminde verilir; `auto = true` ise her
  soruya Tamam / Evet denir. `Bench.create_manual()` varsayılanı bu bölümü kullanır, bölüm yoksa konsol açılır.
  Güç kaynağı olmayan istasyonda `ManualPower` gücü bu popup'larla operatöre açtırır.
- Seri güç kaynağı: `SerialTransport` artık `xonxoff` ayarını alır. CPX400DP'nin RS-232 hattı 9600 baud
  (cihazda sabit), 8N1 ve XON/XOFF kullanır, düz 1:1 kablo gerekir. USB sanal COM'da baud ayarı önemsizdir.
- `examples/bench_project/`:
  - İstasyonlar: beş laboratuvar istasyonu (`httpcom_popup`, `httpcom_psu`, `link_popup`, `link_psu`, `full`)
    ve `sim`.
  - Projeye özgü tanımlar `dev/` altında: her hat için bir TX ve bir RX mesajı (başlık + CRC), `DevDut`,
    `SensorNode` (cevap veren düğüm), `ClockNode` (periyodik düğüm), `SimDut`.
  - Bench üç yoldan kurulur: `DevBench` (istasyon dosyasını genişletir), `build_bench.py` (Python'dan kurar,
    terminal karşılıkları yorumda) ve `hand_benches.py` (toml'suz, elle).

### Ek (2026-12-13): diğer modeller ve kütüphane dışı model

Laboratuvardaki diğer kaynaklar eklendi, her biri tek dosya: `psu/scpi.py` (`ScpiPsu`, ortak SCPI komutları, tek
çıkış; `type = "scpi"` olarak tek başına da kullanılır), `psu/genesys.py` (GEN<V>-<A>; LAN SCPI 8003, seri
Genesys protokolü ADR + "OK", satır sonu CR), `psu/n5700.py` (N5765A; LAN 5025, USB / GPIB VISA ile).
`type` artık dosya adıyla kendiliğinden bulunur (`asl_testing/psu/<ad>.py`, `__init__.py`'ye dokunmadan) ya da
`"modül:Sınıf"` ile kütüphane dışından gelir. Sınırı ayara bağlı model `rated(settings)`, CR satır sonu
`terminator_for(kind)` yazar. Emülatörler `sim.LineEmulator` tabanından, modelin kendi dosyasında. Hiçbiri gerçek
cihazda denenmedi. AF-R400D: yayımlanmış programlama arayüzü bulunamadı, sürücü yazılmadı.

## Tasarım 13: Variant'tan bağımsız arayüz: Signals (kullanıcı, 2026-12-09; UYGULANDI)

Katmanın adı **Signals** (kullanıcı kararı): testte `bench.signals`, altyapıda `asl_testing/signals/`.

İstek: bir projenin iki variant'ı var. Ortak gereksinimler için **aynı test** iki variant'ta da koşmalı.

- Variant A: dış arayüz RS422, 1 TX + 1 RX mesaj, her biri ~256 bayt, içinde çok sayıda alan (iç içe yapılar, diziler).
- Variant B: aynı arayüz MIL-1553 üzerinden, yönü başına ~6 mesaja bölünmüş; içerik büyük oranda A ile aynı.
- Testte geçmişe bakılacak: "mode ilk ne zaman 1 oldu", "geçmişte 2 görünene kadar bekle". Bunlar tek alan değil, bir
  sürü alan.

Sorular ve kısa cevaplar:

| Soru | Cevap |
|---|---|
| Altyapı değişecek mi? | Evet, ama yalnızca **eklenir**: yeni paket `asl_testing/signals/` ve Bench'e birkaç kanca. Comm, mesaj, kanal, adaptör, runtime **değişmez**; eski testler olduğu gibi koşar. |
| Bu arayüz nerede olacak? | Genel mekanizma altyapıda (`asl_testing/signals/`). Projeye ait olan her şey projede: ortak model (`dev/signals/model.py`), variant başına mesajlar ve eşleme (`dev/signals/variant_a.py`, `variant_b.py`). |
| Alan alan mı eşleyeceğim? | Hayır. Aynı adlı alanlar (iç içe yapılar ve diziler dahil) **otomatik** eşlenir. Yalnızca farklı olanlar yazılır: adı farklı (`rename`), birimi farklı (`convert`), bir variant'ta yok (`absent`), modelde karşılığı yok (`ignore`). |
| Test nasıl yazılır? | Mesaja değil modele: `bench.signals.status.wait(mode=2)`, `bench.signals.status.history.first(mode=1)`, `bench.signals.command.set(...)`. Aynı test iki variant'ta koşar; variant'ı istasyon dosyası seçer. |

### 13.1 Fikir: mesaj değil, ortak bir model

Test, telden gelen mesajları değil **mantıksal arayüzü** görür. Mantıksal arayüz birkaç gruptan oluşur (ör. `status`
RX, `command` TX). Her grup tek bir ctypes yapısıdır (iç içe yapı ve dizi olabilir) ve A'nın 256 baytlık gövdesiyle
aynıdır: A için model = gövde, B için model = 6 mesajın birleşimi.

```
             variant A (rs422.p1)                         variant B (mil1553.1)
  status_a = [başlık | Status gövdesi | crc]   status_b1 .. status_b6 = [Status'un parçaları]
                         │ tek kopya                          │ derlenmiş kopya planı
                         ▼                                    ▼
                bench.signals.status  ── son değer, geçmiş (kayıt = o anki tam model), wait/first/changes
                bench.signals.command ── set / send / start / stop ──► command_a  |  command_b1 .. b6
```

Model bir ctypes yapısı olduğu için:

- iç içe erişim doğal: `s.nav.speed`, `s.temps[3]`;
- kayıt = modelin bayt görüntüsü (~256 bayt); geçmiş mevcut `MessageHistory` ile tutulur (`mark`, `since`, `between`,
  `wait_for` aynen);
- A'da gövde ile model aynı düzende olduğundan eşleme tek `memmove`'dur.

### 13.2 Projede: model, variant'lar, eşleme

```python
# dev/signals/model.py — variant'tan bağımsız; A'nın gövdesi
from ctypes import c_int16, c_int32, c_uint8, c_uint16, c_uint32
from asl_testing.signals import Group                    # _pack_=1 + proje endian'ı olan yapı tabanı
from dev.settings import ENDIAN

class Body(Group, endian=ENDIAN): pass

class Nav(Body):
    _fields_ = [("lat", c_int32), ("lon", c_int32), ("alt", c_int16), ("speed", c_uint16)]

class Status(Body):                                    # ~250 bayt, onlarca alan
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("ibit", c_uint8), ("spare", c_uint8),
                ("faults", c_uint32), ("nav", Nav), ("temps", c_int16 * 8),
                ("voltages", c_uint16 * 16), ("counters", c_uint32 * 32), ...]

class Command(Body):
    _fields_ = [("command", c_uint8), ("mode_req", c_uint8), ("nav_ref", Nav), ...]
```

```python
# dev/signals/variant_a.py — rs422, model = gövde
class status_a(DevProject):
    _id, _source, _destination = 0x0102, DUT, HOST
    _fields_ = [("body", Status), ("crc", Crc16)]

class command_a(DevProject):
    _id, _source, _destination = 0x0101, HOST, DUT
    _direction = Direction.TX
    _fields_ = [("body", Command), ("crc", Crc16)]

VARIANT_A = Variant("A",
    status=From(status_a, at="body"),                  # tek memmove
    command=To(command_a, at="body"))
```

```python
# dev/signals/variant_b.py — 1553, yön başına 6 mesaj; adı aynı alanlar otomatik
class status_b1(Dev1553):                              # alt adres 1
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("ibit", c_uint8), ("spare", c_uint8),
                ("faults", c_uint32), ("nav", Nav)]
class status_b2(Dev1553):
    _fields_ = [("temp", c_int16 * 8), ("volt_lo", c_uint16 * 8)]
class status_b3(Dev1553):
    _fields_ = [("volt_hi", c_uint16 * 8), ...]
...                                                    # status_b4..b6, command_b1..b6

VARIANT_B = Variant("B",
    status=From(status_b1, status_b2, status_b3, status_b4, status_b5, status_b6,
                rename={"temp": "temps",               # B adı -> model yolu
                        "volt_lo": "voltages[0:8]", "volt_hi": "voltages[8:16]"},
                convert={"nav.speed": (lambda raw: raw * 2, lambda v: v // 2)},   # B'de 2 birim/LSB
                absent=["counters[16:32]"],            # B'de yok; okununca hata
                sync=Key("cycleCounter")),             # 13.4
    command=To(command_b1, command_b2, command_b3, command_b4, command_b5, command_b6,
               send="changed"))
```

```python
# dev/signals/__init__.py
DevSignals = Interface(inputs={"status": Status}, outputs={"command": Command},
                     variants=[VARIANT_A, VARIANT_B])
```

```toml
# pyproject.toml
[tool.asl]
signals = "dev.signals:DevSignals"
```

Eşleme kuralları:

- **Otomatik**: kaynak mesajın üst düzey alanı modelde aynı adla varsa, bütün alt ağaç (yapı, dizi) eşlenir. Tip ve
  bayt düzeni aynıysa bayt kopyası, değilse yaprak yaprak değer kopyası yapılır. Endian farkı (1553 kelimeleri gibi)
  bu yüzden sorun değildir.
- **rename**: `"kaynak_adı": "model.yolu"`. Yol noktalı ve dilimli olabilir: `nav.lat`, `voltages[0:8]`. Düz bir
  B alanı modelde iç içe bir alana gidebilir.
- **convert**: `"model.yolu": (okurken, yazarken)`. Yalnızca birim / ölçek / kodlama farkı olan alanlar için; bu
  alanlar hızlı kopyadan çıkar.
- **absent**: modelin bu variant'ta olmayan kısmı. Okunursa `NotInVariant`; bu alanı kullanan test `@variant` ile
  işaretlenir (13.6).
- **ignore**: mesajın modelde karşılığı olmayan alanı (spare, başlık, crc). Başlık, sayaç, uzunluk ve CRC gibi özel
  alanlar zaten mesajın kendisine aittir, otomatik atlanır.
- **Denetim**: bench açılırken ve projede tek satırlık testte (`check_signals(DevSignals)`), donanım olmadan. Modelin her
  yaprağı ya tam bir kaynaktan gelmeli ya da `absent` olmalı; mesajın her alanı ya eşlenmeli ya da `ignore` olmalı.
  Eksik, fazla ya da iki kez eşlenen alanlar tek hata mesajında listelenir. 256 baytlık arayüzde eşlemeyi göz kararı
  yazmak gerekmez; denetim neyin kaldığını söyler.

### 13.3 Testte: `bench.signals`

```python
def test_mode_reaches_operational(bench):
    sig = bench.signals
    sig.command.set(command=2)                          # A: command_a, B: ilgili 1553 mesaj(lar)ı gider
    rec = sig.status.wait(mode=2, timeout=5)            # bundan sonra mode == 2 gelen ilk kayıt
    assert rec, "mode 2 olmadı"
    first1 = sig.status.history.first(mode=1)           # test başından beri mode == 1 olan ilk kayıt
    assert first1 and first1.timestamp < rec.timestamp
    s = rec.value                                      # o anki tam model (bütün alanlar aynı anda)
    assert s.pbit == 1 and s.nav.speed == 0 and max(s.temps) < 85

def test_history(bench):
    st = bench.signals.status
    st.wait(mode=2, since="test", timeout=5)           # geçmişte zaten geldiyse hemen döner
    for t, old, new in st.history.changes("mode"):     # test boyunca mode geçişleri
        print(t, old, "->", new)
    hot = st.history.where(lambda s: max(s.temps) > 80)

@variant("B")
def test_b_only_bus_counters(bench):                   # A'da koşmaz: SKIP "variant A"
    ...
```

`bench.signals.<giriş>` (InView):

| Öğe | Amaç |
|---|---|
| `value` | Son tam model (kopya); hiç gelmediyse `None`. |
| `wait(pred=None, timeout=1.0, since="now", **alanlar)` | Koşulu sağlayan ilk kaydı bekler, `Record` ya da `None`. `since`: `"now"` (çağrıdan sonra), `"test"` (test başından, geçmiş dahil), ya da `mark()` değeri. Alanlar eşitlik (`mode=2`), daha fazlası için `pred` (`lambda s: s.nav.speed > 10`). |
| `history` | `MessageHistory` (`mark`, `since`, `between`, `last`, `wait_for`) ve ek olarak `first(...)`, `where(...)`, `changes("yol")`. `first` / `where` / `changes` varsayılan olarak test penceresine bakar (`since="test"`). |
| `mark()` | Konum; `history.since(m)` ile birlikte. |
| `on_update(fn)` | Her yeni kayıtta çağrılır (düğüm, kural, DUT için); test bitince kalkar. |

`Record` mevcut kayıttır; ekleri: `value` (= `snapshot()`), `source(yol)`, `time(yol)`, `age(yol)`, `complete` (13.4).

`bench.signals.<çıkış>` (OutView):

| Öğe | Amaç |
|---|---|
| `set(**alanlar)` | Modeli değiştirir, etkilenen mesajlara yazar ve gönderir (`send=False` ile yalnızca yazar). İç içe: `set(nav_ref={"lat": 1})` ya da `set(**{"nav_ref.lat": 1})`. |
| `send()` | Bütün parçaları (A'da tek mesaj) eşleme sırasıyla gönderir. |
| `start(period)` / `stop()` | Parçaları periyodik gönderir (`keep_sending` gibi); test bitince durur. |
| `value` | Şu anki model. |

Reset ve test penceresi mevcut kurallara uyar: `end_test` çıkış modelini testin başındaki değerine döndürür ve testte
başlatılan periyodikleri durdurur; `reset` modeli proje varsayılanlarına döndürür; giriş geçmişi `"test"` penceresi
her testte yeniden başlar (kayıtlar silinmez).

Ham mesajlar kullanılabilir kalır: `status_a`, `status_b3` normal mesajlardır; `comm`, `rx_history`, kurallar
eskisi gibi çalışır. Variant'a özgü bir ayrıntı test ediliyorsa (ör. B'nin 1553 durum kelimesi) mesaj doğrudan
kullanılır ve test `@variant("B")` ile işaretlenir.

### 13.4 Bölünmüş mesajlar: senkronizasyon (`sync`)

Örnek: `status` modeli B'de iki (ya da altı) mesajın alanlarından oluşur. `status_b1` `mode` ve `pbit` alanlarını,
`status_b2` ise `nav` ve `temps` alanlarını taşır. Parçalar farklı anlarda gelir. Bir kayıtta `mode` bu çevrimden,
`nav` ise bir önceki çevrimden olabilir. Hangi davranışın isteneceği bloğa göre değişir, bu yüzden giriş başına
`sync` seçilir. Senkronizasyonu tek bir yer yapar: bench'in RX tarafında, parçaları modele yazan kod. Test hangi
yöntemin seçildiğini bilmek zorunda değildir; sonuç her zaman kayıt ve `value` olarak gelir.

| `sync` | Ne zaman kayıt oluşur | Ne zaman kullanılır |
|---|---|---|
| `"latest"` (varsayılan) | Her parça geldiğinde. O parçanın alanları hemen güncellenir, diğer alanlar son değerinde kalır. | Alanlar birbirinden bağımsızsa; "mode ilk ne zaman 1" gibi tek alana bakılıyorsa (zaman o alanın parçasının zamanıdır). |
| `Window(0.05)` | Bütün parçalar ilk parçadan sonraki 0,05 s içinde gelince tek kayıt. Süre dolar ve parça eksik kalırsa kayıt `complete=False` olur (ya da `incomplete="drop"` ile atılır) ve log'a uyarı düşer. | Parçalar aynı çevrimde arka arkaya geliyorsa ve ortak bir sayaç yoksa. |
| `Key("cycleCounter")` | Bu alanı aynı değerde olan parçalar tamamlanınca tek kayıt. Daha yeni bir anahtar gelince eski eksik grup `complete=False` olur ya da atılır. | DUT her parçaya ortak bir çevrim sayacı koyuyorsa. En güvenilir yöntem budur. |
| `Last(status_b6)` | Çevrimi kapatan parça gelince, o çevrimde gelen parçalarla tek kayıt. | 1553'te BC çevriminin sırası belliyse. |

```python
status=From(status_b1, status_b2, ..., sync=Key("cycleCounter"))    # ya da Window(0.05), Last(status_b6)
```

`Key` alanı her parçada bulunmalıdır (bench açılırken denetlenir); modelde karşılığı yoksa eşlemede kendiliğinden
`ignore` sayılır.

Her kayıtta alan bazında köken bilgisi tutulur (parça başına bir zaman, en fazla parça sayısı kadar):

- `rec.source("nav.speed")` → `"status_b2"`: alanı hangi parça getirdi;
- `rec.time("nav.speed")` → o parçanın zamanı; `rec.age("nav.speed")` → kaydın zamanından ne kadar eski;
- `rec.complete` → kayıttaki bütün parçalar aynı gruptan mı (`latest`'te her parça en az bir kez geldiyse `True`).

Bu bilgi testin senkronizasyonu kendisinin denetlemesine de yarar:
`assert rec.age("nav") < 0.02`, `assert rec.source("mode") == "status_b1"`.

`sync` değeri `"latest"` dışında bir şeyse kayıtlar yalnızca tamamlanmış grup olarak oluşur. Bu durumda `value`,
`wait` ve `history` tutarlı görüntüleri görür. Parça parça güncellenen anlık görüntü gerekirse `partial` kullanılır:
`bench.signals.status.partial.mode`.

TX tarafında senkronizasyon:

- Bölünmüş komut atomik değildir. `set` birden fazla parçaya dokunuyorsa parçalar eşleme sırasıyla gider.
- `To(..., key="cycleCounter")` verilirse her `set` / `send` çağrısında sayaç bir artar ve aynı değer bütün
  parçalara yazılır. Böylece DUT parçaları birleştirebilir.
- `To(..., last=command_b6)` tetik parçasını sona koyar.
- `send="changed"` yalnızca değişen parçaları, `send="all"` hepsini gönderir. Anahtar varken `"all"` önerilir.

A'da tek mesaj olduğundan `sync` anlamsızdır, her kayıt zaten tutarlıdır.

### 13.5 Variant seçimi

- İstasyon dosyasında üst düzey anahtar: `variant = "B"`. Variant istasyondaki donanımın özelliğidir (hangi DUT bağlı,
  hangi hat var), bu yüzden istasyonla gelir. Klasik yolda `Bench` alt sınıfında `variant = "A"`. `[tool.asl] variant`
  varsayılandır.
- Bench açılışta: variant'ın mesajlarını kaydeder (diğer variant'ınkiler kaydedilmez, bilinmeyen paket / imza
  çakışması olmaz), eşlemeyi derler ve denetler, variant'ın kullandığı kanalların istasyonda satırı olduğunu denetler
  (A `rs422.p1`, B `mil1553.1` ister).
- Simülasyon için iki istasyon: `stations/sim_a.toml`, `stations/sim_b.toml`. Aynı test iki kez:
  `pytest --station=sim_a` ve `pytest --station=sim_b`.
- `bench.variant` adı verir; report.json her koşunun variant'ını yazar.

### 13.6 Variant'a özgü testler

`@variant("B")` (pytest ve unittest için aynı dekoratör, `marks.py`): bench başka variant'taysa test SKIP olur
("variant A"). Sınıfa da konabilir. Bir alan bir variant'ta `absent` ise, o alanı okuyan test işaretlenmemişse
`NotInVariant` hatası alır; sessizce geçmez.

### 13.7 DUT, düğümler, kurallar, simülasyon

- `DevDut.read_state` `bench.signals.status.value.mode` okur; `dut.ensure(...)` iki variant'ta da aynıdır.
- Düğüm ve kural `bench.signals.status.on_update(fn)` ile modele abone olabilir; ham mesaja abone olmak da devam eder.
- Simüle DUT tek yazılır: modeli doldurur, `variant.encode("status", model)` o variant'ın mesajlarını üretir (A'da
  bir, B'de altı) ve adaptöre verir. Eşleme iki yönde de aynı tablodur.

### 13.8 Performans ve büyüklük

- Eşleme bench açılışında bir kez **derlenir**: ardışık alanlar birleştirilmiş `(kaynak_ofset, hedef_ofset, boy)`
  listesi. A'da tek 256 baytlık `memmove`; B'de parça başına birkaç kopya. Yalnızca `convert` alanları Python'da tek
  tek işlenir.
- RX thread'inde parça başına iş: kilit + kopya + kaydın eklenmesi (mikrosaniyeler). Model nesnesi kayıtta tutulmaz,
  yalnızca baytlar; `value` / `snapshot()` okununca oluşur (mevcut `Record` yaklaşımı).
- `wait` koşulu yalnızca yeni kayıtlarda, her kayıtta bir kez çalışır (mevcut `MessageHistory.wait_for`).
- Bellek: 256 bayt × kapasite. Varsayılan kapasite 2000 kayıt ≈ 0,5 MB. B'de `latest` ile 6 parça × 50 Hz = 300
  kayıt/s (~6 s geçmiş), `Key` / `Window` / `Last` ile 50 kayıt/s (~40 s). Kapasite giriş başına `From(..., history=N)` ile ayarlanır;
  dolunca mevcut "dropped" uyarısı verilir.
- `changes` / `where` / `first` geçmişi taramaktır, en fazla kapasite kadar; test sonunda yapılan sorgular için
  yeterli. Sürekli izleme gerekiyorsa `on_update` ya da kural kullanılır.

### 13.9 Neden bu yol (değerlendirilen seçenekler)

- **Alan başına sinyal (CANoe sinyal veritabanı gibi)**: her alanın kendi değeri ve geçmişi. 256 baytta yüzlerce
  geçmiş, RX'te alan başına iş, ve en önemlisi alanlar arası tutarlılık kaybolur ("mode 2 olduğunda pbit neydi?"
  sorusu zorlaşır). Reddedildi; alan bazlı sorgular (`changes("mode")`) grup geçmişinin üstünde verilir.
- **Teste `if variant == "A"`**: her testte çift kod. Reddedildi; yalnızca gerçekten farklı olan testler `@variant`.
- **B'yi adaptörde sahte bir A mesajına çevirmek**: Comm yoluna proje mantığı girer, TX'te ters bölme adaptöre düşer,
  CRC / başlık uydurulur. Reddedildi; model mesaj değildir (başlık, CRC, kanal yok).
- **Model ayrı bir şema (dataclass, YAML)**: ctypes ile çift tanım ve yavaş kopya. Reddedildi; model A'nın gövde
  yapısıdır, iki variant da onu import eder.

### 13.10 Altyapıda değişecekler (onaydan sonra)

| Yer | Değişiklik |
|---|---|
| `asl_testing/signals/` (yeni) | `Group`, `Interface`, `Variant`, `From`, `To` (eşleme ve derleme, `check_signals`), `Window` / `Key` / `Last` (senkronizasyon), `InView` / `OutView`, `NotInVariant`. |
| `bench.py` | `signals` niteliği; açılışta variant'ı seçip yalnızca onun mesajlarını kaydetme; `begin_test` / `end_test` / `reset` kancaları. |
| `station/file.py` | Üst düzey `variant` anahtarı ve denetimi. |
| `marks.py`, `pytest_plugin.py` | `@variant(...)`; pytest ve unittest'te SKIP. |
| `report.py` | Koşunun variant'ı. |
| Değişmeyen | Comm, `message/`, `channel/`, `adapter/`, `runtime/`, `rules.py`, mevcut testler ve örnekler. |

Örnek (`examples/bench_project`): `dev/signals/` (model, variant_a, variant_b), `stations/sim_a.toml` ve `sim_b.toml`
(B'de `mil1553.1` sim satırı), tek yazılmış simüle DUT, iki istasyonda da koşan `tests/test_variants.py` (pytest) ve
unittest karşılığı, bir `@variant("B")` testi. Bu örnek koşabilmesi için yukarıdaki kodu gerektirir.

### 13.11 Uygulandı (2026-12-09, kullanıcı onayı)

- `asl_testing/signals/`: `model.py` (`Group`, yollar, düzen), `mapping.py` (`Variant`, `From`, `To`, `Window`,
  `Key`, `Last`, `Interface`, `Plan`, `check_signals`), `view.py` (`Signals`, `InView`, `OutView`,
  `SignalRecord`, `SignalHistory`, `Encoder`, `Decoder`).
- Tasarımdan farklar ve ekler:
  - Simüle cihaz için `variant.encode(...)` yerine `bench.signals.encoder("status").encode(model, key=n)` ve
    ters yönü `bench.signals.decoder("command").feed(mesaj)`.
  - `signals.<grup>.message(cls)`: bench'in ham mesaj nesnesi. Testte aynı mesajı yeniden yaratmak Signals'ın
    nesnesinin yerine geçer; ham erişim bununla yapılır.
  - `history.values("yol")`; pytest'te `signals` fixture'ı.
  - `Key` senkronizasyonunda, bench reset edildiğinde yarım kalmış gruplar unutulur. Daha yeni bir grup tamamlanınca
    eski eksik gruplar `complete=False` olarak kaydedilir (`incomplete="drop"` ile atılır).
  - `Window` süresinin dolduğu bir sonraki parça geldiğinde anlaşılır.
- Bench: `signals` / `variant` sınıf nitelikleri; istasyon dosyasında ve `[tool.asl]` içinde `signals` /
  `variant` anahtarları; açılışta variant'ın mesaj tabanları eklenir, diğer variant'ların hatları düşer;
  `reset` / `begin_test` / `end_test` / `close` kancaları; report.json'da `run.variant`.
- `@variant` (`marks.py`): `unittest.SkipTest`, pytest'te de SKIP.
- Örnek proje: `examples/signals_project` (A RS422, B MIL-1553 6 + 4 mesaj, sim_a / sim_b / lab_a / lab_b,
  pytest ve unittest, Türkçe README). Testler: `tests/test_signals.py`, `tests/test_station_project.py`.

## Tasarım 14: `@spec`, adım, `check()` ve raporlar test standardına göre (kullanıcı, 2026-12-10; UYGULANDI)

Kaynak: kullanıcının gönderdiği yazılım test geliştirme standardı (Tablo 7-2 `@spec` alanları, 7.3 `check()`,
9 izlenebilirlik, 19 raporlar). Altyapıdaki karşılıkları; eski testler aynen koşar (zorunluluklar yalnızca
strict modda).

- `@spec`: `id` artık yazılmaz; kimlik dosya + fonksiyondan türetilir: `test_dev_modes.py::test_tc004_x` →
  `DEV_MODES-TC004` (`spec.tc_id`, `report_id`). `id=` verilirse o kullanılır; `tcNNN` yoksa pytest node id.
  `kinds` varsayılanı `NORMAL`, `priority` varsayılanı `MEDIUM`. `technique` tek değer de alır.
- `asl_testing/testing/strict.py`: `strict.enable()` ya da pytest ini `asl_strict = true` / `--asl-strict`. Açıkken:
  description `"This test case verifies that;"` / `"Bu test durumu;"` ile başlar ve 8+ kelime; requirements boş
  değil, `^[A-Z]{2,6}-\d{1,6}$`, tekrar yok; level, technique, preconditions zorunlu (dosya import edilirken
  ValueError). `step` gereksinim ister ve en az bir check içerir; `check` yalnızca step içinde. pytest toplama
  denetimi (hepsi tek listede, koşum başlamadan): @spec yok, ad `test_tcNNN_<amaç>` değil, kimlik tekrarı,
  dışa aktarımda olmayan gereksinim (`--asl-requirements`). Standarttaki "test sınıfı yasak" kuralı alınmadı:
  altyapı unittest sınıflarını ve `reset="class"`ı destekliyor.
- `step(title="", requirements=())`: adımın gereksinimleri testin `@spec` gereksinimlerinin alt kümesi
  (değilse `StepError`, her modda). Boş: testinkiler.
- `asl_testing/testing/checks.py`: `check(*, what, expected, actual, logic=Logic.IS_EQUAL, tolerance=None, fatal=False)`.
  Logic: IS_EQUAL, IS_NOT_EQUAL, IS_BETWEEN, IS_NOT_BETWEEN, IS_IN_LIST, IS_NOT_IN_LIST, IS_GREATER, IS_LESS,
  IS_GREATER_OR_EQUAL, IS_LESS_OR_EQUAL, IS_APPROX_EQUAL (tolerance yalnızca bununla). Sıkı tip: bool/int/float/
  str/her Enum ayrı; uyuşmazlık `CheckError` (script hatası, test durur). Soft: başarısız check testi durdurmaz;
  gövde bitince test FAIL, mesaj `"<tc_id>: N checks FAILED"` + satır başına `[adım] what: expected=X (LOGIC)
  actual=Y`. `fatal=True` hemen durdurur. Kayıt trace'te (`kind="check"`, logic, expected, actual,
  timestamp_utc). pytest: eklenti gövdeden sonra (kural kararıyla birlikte); unittest: `CheckedTestCase`
  tabanı (tests/base.py `CommTestCase` ondan türer). Eski `expect_*` yardımcıları ve `trace.check` aynen kalır.
- Raporlar (results/<koşum>/): `report.json` testte `tc_id`, `steps` (title, requirements, checks, passed);
  run altında `baseline` (git commit + kirli mi, python/pytest/asl_testing sürümü, platform, bench, istasyon,
  variant, gereksinim dışa aktarım dosyası + sha256, `Bench.baseline()`: proje SUT kimliği vb.), `skipped`
  (gerekçe), `not_covered`. Yeni: `results.jsonl` (test başına bir satır, standarttaki alanlar),
  `trace_matrix.csv` (Gereksinim, Test durumları, Normal, Sağlamlık, Durum: COVERED / NORMAL_ONLY /
  ROBUSTNESS_ONLY / NOT_COVERED; NOT_COVERED dışa aktarımdaki testsiz kimlikler), `test.log` (koşum logu,
  `[EXPECTED] ... PASSED/FAILED [SRS-..]`). `--junitxml`: her testte tc_id, description, requirements, level,
  technique, steps özellikleri. Terminal özeti: sonuç sayıları, kapsam durumları, atlananlar ve gerekçeleri.
- Dışa aktarım CSV'si: `id` sütunu zorunlu, `revision` isteğe bağlı.
- Alınmayanlar: SUT baseline uyuşmazlığında koşumu iptal etme (proje `Bench.baseline()` / oturum fixture'ı ile
  yapabilir), çıplak `assert` yasağı (denetlenmiyor), test sınıfı yasağı.
- Çıktı klasörleri (kullanıcı, 2026-12-10): bir testin her şeyi tek klasörde:
  `results/<koşum>/<tc_id ya da test adı>_<HHMMSS>/` → `log.txt`, `trace.json`, `traffic.csv` (yalnızca o testin
  paketleri; bench'in CommLogger'ı `test_file` ile), `result.json` (report.json'daki girişi, trace hariç).
  Sınıfın testleri `results/<koşum>/<Sınıf>_<HHMMSS>/` altında (sınıfın ilk testinin saati). Parametreli test:
  `DEV_MODES-TC002_OFF_1__204512`. Aynı ad tekrar: `_2`. Koşumun toplu dosyaları (report.json, results.jsonl,
  trace_matrix.csv, test.log, traffic.csv) koşum klasöründe kalır. Raporlar pytest ile üretilir (unittest
  sınıfları da pytest ile koşulunca); düz `python -m unittest` rapor klasörü üretmez.
- checks sarmalları (kullanıcı, 2026-12-10): `expect` (anlık, yumuşak), `require` (ön koşul: `PreconditionFailed`,
  test ERROR; pytest raporunda outcome "error"), `verify(what, msg, field, expected, logic, within, since)`
  (süre içinde bekler; since: None = çağrıdan sonra, `THIS_CASE` = test durumunun başından, mesaj = son
  gönderiminden (`TxState.host_time`), float = host zamanı, int = geçmiş işareti; actual = eşleşen ya da son
  görülen değer, hiç yoksa "no new <mesaj> packet (last before: X)"), `measure(what, value, low, high, unit)`.
  result.json: spec alanları düz (tc_id, title, description, requirements, level, technique, kinds, priority,
  preconditions ...) + verdict + steps.
- Açık noktalar kapanışı (2026-12-10): `asl_testing.testing.testcase.BenchTestCase` (unittest tabanı kütüphanede);
  HttpCom `config_check` (apply / verify / none), test sonunda config ve filtre geri alma (`Adapter.begin_test /
  end_test`, bench çağırır), INIT (503) `ready_timeout`, filtre kilidi; Monitor `capacity`. `comm.unsubscribe`
  eklenmedi (Comm değişmez).

## Tasarım 15: Hata enjeksiyonu (kullanıcı, 2026-12-10; UYGULANDI)

- `msg.inject(Fault...)` / `msg.inject(None)`; alan adıyla çakışmasın diye öznitelik değil metot (`_fault`).
- `asl_testing/message/fault.py`: `Fault(name, change, times=1, needs=())`; türler bad_checksum, bad_length(delta |
  value), resize, flip(bit), corrupt(offset, value), extra(data), raw(data); `+` ile birleşir; `times=None` sürekli.
- TX sırası: `_pack()` (callout, uzunluk/sayaç/CRC) → `apply_fault` → envelope → adaptör. Nesne değişmez; sayaç
  ilerler. `MessageSent.fault` = adı; traffic.csv yön `TX-FAULT`, yeni `note` sütunu.
- CRC/uzunluk konumu değişken boylu mesajda gövdenin sonuna göre hesaplanır (`_span`).
- Fazla bayt (K2, kullanıcı kararı): paket kabul edilir; `MessageReceived.extra`, traffic.csv `note`, varsayılan
  kural `ExtraBytes` (warn). İki yönlü mesaj (B14): ayrı tampon yok, TX ve RX iki nesne ya da iki sınıf.

## Tasarım 16: Ayarlar tek yerde, tek komut, gömülü HttpCom (kullanıcı, 2026-12-13; UYGULANDI)

Kullanıcı: seçenek / komut sayısı fazla. Sayım: 12 pytest seçeneği, 8 ortam değişkeni, 4 pytest ini ayarı, 5
komut; günlük işte üçü gerekiyordu. Kararlar (hepsi onaylandı):

1. Tek seçici: `--station` / `ASL_STATION`; ad istasyon dosyası ya da `[tool.asl] benches`'teki bench adı
   (`--bench`, `ASL_BENCH`, `ASL_BENCHES`, `asl_benches` kalktı).
2. Koşu ayarları dosyada: `station_check`, `strict`, `requirements`, `hardware`, `[report]` → `[tool.asl]`,
   istasyon dosyası ezer (`asl_testing/station/settings.py` `run_settings`).
3. Rapor: `[tool.asl.report] folder / files`; `--asl-results`, `--no-asl-*` ve ini ayarları kalktı.
4. Eski ortam değişkenleri kalktı; tanımlıysa koşu durur (sessizce başka istasyon seçilmesin).
5. Tek komut `asl` (station, ui, unittest, report, monitor; `asl_testing/cli.py`).
6. Göreli yollar proje köküne göre; `{asl}` öneki; HttpCom servisi kütüphaneye gömülü
   (`asl_testing/adapter/httpcom/service/`, `defaults.toml` varsayılanları, istasyon ezer); `asl station status`
   gerçek yolları ve kaynağını yazar. Servis dosyalarını ve gerçek INI / istemciyi local AI koyar (eksikler L0).

7. `station_apply = true` (kullanıcı, aynı gün): bench açılışı kontrol yerine idempotent apply yapar;
   `asl-ui.bat` / `.sh` arayüzden önce `asl station apply --auto` çalıştırır.

Kaldırılan seçenekler gizli olarak tanımlı kalır, yalnızca "yerine şunu kullan" hatası vermek için.


## Tasarım 17: Paket kökü klasörlere ayrıldı (kullanıcı, 2026-12-15; UYGULANDI)

Kullanıcı: kökte çok `.py` var, Bench / rapor / ayar parçaları dağınık; sistem modüler olmalı, neyin ne olduğu
klasörden anlaşılmalı. Kökte 24 dosya vardı, 5 kaldı (giriş noktaları). İçerik değişmedi; yalnızca yer ve importlar.

| Klasör | İçindekiler (eski kök dosyası) |
|---|---|
| kök | `__init__.py`, `comm.py` (değişmedi), `cli.py`, `pytest_plugin.py`, `_compat.py` (eski yollar) |
| `bench/` | `bench.py`, `run.py`, `scope.py`, `power.py`, `manual.py`, `node.py`, `dut.py` |
| `testing/` | `testcase.py`, `checks.py`, `marks.py`, `preconditions.py`, `rules.py`, `spec.py`, `strict.py`, `trace.py` |
| `report/` | `run_report.py` (report.py), `html.py` (html_report.py), `template.html`, `live.py`, `bench_info.py`, `unittest_runner.py` (unittest_report.py) |
| `station/settings.py` | settings.py |

Katman sırası: message / channel / events / runtime / adapter → comm → station, psu → bench → signals →
testing → report → pytest_plugin, cli.

Uyumluluk: `from asl_testing import ...` değişmedi. `asl_testing.dut`, `asl_testing.rules`, `asl_testing.settings`
gibi eski yollar `_compat.py` ile aynı modül nesnesine gider (patch, isinstance, logger aynı); `asl_testing.bench` ve
`asl_testing.report` paket oldu, eski adlarını yeniden verir. Yalnızca `python -m asl_testing.unittest_report`
çalışmaz: `asl unittest` ya da `python -m asl_testing.report.unittest_runner`. Logger adları yeni yolu alır
(`asl_testing.bench.bench` gibi). Doğrulama: `tests/test_package_layout.py`; taşımadan önceki testler değiştirilmeden
yeni pakette 460/460 geçti.

Kural: yeni modül köke konmaz, ait olduğu klasöre (yoksa adı içeriğini anlatan yeni klasöre) konur.
