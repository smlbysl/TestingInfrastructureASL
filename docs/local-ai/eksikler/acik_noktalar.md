# Açık noktalar: local AI işleri ve kalan açıklar

Kod: `v2.2-adapter-bench-dev` + arayüz dalı + ayar sadeleştirmesi (2026-12-13, 471 test geçiyor). Arayüz
(GUI, `asl ui`) işi bu listede yok.

**Sıra (kullanıcı, 2026-12-13):** L0 (servisi göm) → L5 → L4 → L1/L2 (istemci) → L3 → L11; sonra örnek proje
`examples/httpcom_project` lab1 ile uçtan uca (README "Doldurulacaklar").

Altyapıda kodla kapatılabilen açıklar kapatıldı: unittest tabanı (`BenchTestCase`), config kontrolü ve test
sonunda geri alma, INIT (503) bekleme, filtre kilidi, hata enjeksiyonu (`Fault`), `Condition` ile bekleme,
fazla bayt kuralı (`ExtraBytes`), `comm.unsubscribe`, Monitor kapasitesi, eski dokümanlar.
Kalanların çoğu gerçek HttpCom'u, istasyonu ya da kullanıcının bilgisini istiyor. Bunlar **local AI'ın işi**:
her madde ne bulunacağını, nereye kodlanacağını ve nasıl doğrulanacağını söyler. Yürütme sırası ve kuralları:
`asl-infra-dev` skill'i, "Local AI işleri" bölümü.

## L. Local AI işleri (HttpCom, istasyon, donanım)

Genel kurallar: tahmin etme (HttpCom'un kaynağından, API dokümanından ya da gerçek cevaptan bul); çekirdeğe
yalnızca maddenin söylediği yere dokun; kabul testlerini değiştirme, yalnızca ayar dosyalarını doldur; her
maddenin sonunda `python -m pytest -q` (repo testleri) de geçmeli.

### L0. HttpCom servisini kütüphaneye göm (kullanıcı kararı, 2026-12-13)
- **Bul:** kullanıcının vereceği servis dosyaları (program, INI, gerekli DLL'ler), program adı, cevap verdiği
  url, durdurma komutu.
- **Kodla:** dosyaları `asl_testing/adapter/httpcom/service/` içine koy ve GitLab'a pushla; `service/defaults.toml`'da
  `url`, `ini`, `start`, `stop` satırlarını aç (`{asl}/adapter/httpcom/service/...`). Varsayılan **exe modu**
  (`start` = exe, arka planda; `stop` = `taskkill /IM <exe> /F`; yönetici gerekmez); Windows servisi modu yalnızca
  istasyonda ezme (`sc start/stop <ad>`). INI biçimi ve istemci yazılınca (L4,
  L2) `ini_format = "asl_testing.adapter.httpcom.ini:HttpComIni"`, `client =
  "asl_testing.adapter.httpcom.client:make_client"` satırlarını da aç. Git LFS kullanılırsa pip kuran her makinede
  `git lfs install` gerekir (yoksa işaretçi dosyalar gelir); kullanıcıya sor. Ayrıntı: `kullanim/03` "Gömülü servis".
- **Doğrula:** istasyon dosyasında `[httpcom]` yolu yazmadan `asl station status lab1` gömülü yolları
  `(embedded)` diye gösterir; `asl station apply lab1` servisi başlatır; başka bir bilgisayarda yeni venv +
  `pip install -e <repo>` ile aynısı; editable olmayan `pip install <repo>` sonrası dosyalar
  `site-packages/asl_testing/adapter/httpcom/service/` altında (package data).

### L1. HttpClient (script nesnesi wrapper'ı) doğrulaması
- **Bul:** wrapper'ın gerçek metot adları ve imzaları (`post`, `get_messages`, `delete_message`, `get_config`,
  `post_configure_post_message`, `get_filter`, `post_configure_filter_message`), `set_protocol_type`'ın aldığı
  değerler (`ethernet` / `serials` / `mil1553` mi), dönüş `(status, header, json)` biçimi, listede olmayan
  diğer metotlar.
- **Kodla:** `asl_testing/adapter/httpcom/real.py` (yalnızca çağrı adları ve cevap çevirisi). Yeni wrapper
  metotları için adaptöre metot ekle (`real_httpcom/README.md` bölüm 6).
- **Doğrula:** `real_httpcom/settings.py`'yi doldur, `python -m pytest -q -s real_httpcom` (9 test: gönderim,
  loopback, olmayan arayüz, ulaşılamayan HttpCom, açılışta tampon silme, config, filtre, yük, eşzamanlılık).
  Ölçümleri (ilk cevap, GET süreleri) rapora yaz.

### L2. HTTP yolları ve scriptsiz istemci
- **Bul:** mesaj, tampon silme, config ve filtre isteklerinin HTTP yolu, yöntemi ve gövdesi; hata cevabı
  biçimi (`statusInfo`).
- **Kodla:** kütüphanede `asl_testing/adapter/httpcom/client.py` `RestClient` + `make_client` (yol A; başlangıç
  `examples/httpcom_project/dev/httpcom.py`) ya da `HttpComAdapter` alt sınıfı (yol B), bkz. `kullanim/03`. Config / filtre yolları `RestClient(config_path=, filter_path=)`.
- **Doğrula:** önce sahte HTTP sunucusuyla birim testi (`tests/test_real_adapter.py` deseni); sonra L1'deki
  kabul testleri, `make_wrapper()` yeni istemciyi döndürerek.

### L3. Config anahtarları
- **Bul:** her protokolün gerçek config anahtarları, tipleri ve varsayılanları (`get_config` cevabı).
- **Kodla:** `asl_testing/adapter/httpcom/protocols.py` `EthernetConfig`, `Rs422Config`, `Mil1553Config`
  (alan adı = HttpCom anahtarı). Yer tutucu alanları sil.
- **Doğrula:** `asl station status <ist>` config satırları OK; bench `config_check = "apply"` ile hatasız açılır
  (yazar ve geri okur); `real_httpcom` config testi.

### L4. INI biçimi
- **Bul:** HttpCom INI dosyasının bölüm ve anahtar adları; istasyon satırı anahtarlarının (`com`, `baudrate`,
  `ip`, `port`, `local_port` ...) INI karşılıkları; dosya biçimi (ini / xml / sabit sıra).
- **Kodla:** kütüphanede `asl_testing/adapter/httpcom/ini.py` `HttpComIni(IniFormat)` (`sections`, gerekiyorsa
  `read` / `write`), gömülü `defaults.toml`'da `ini_format`. Örnek projelerdeki uydurma `DevIni` / `LabIni`
  (`examples/httpcom_project/dev/httpcom.py` yer tutucu) bununla değişir.
- **Doğrula:** gerçek INI'nin kopyasıyla birim testi (`examples/station_project/tests/test_station_tool.py`
  deseni: `sections` beklenen bölümleri verir, `write` sonrası `read` aynı); istasyonda `asl station apply` →
  `asl station check` fark yok; dosyanın diğer bölümleri değişmedi (diff).

### L5. Servis başlatma ve hazır olma
- **Bul:** HttpCom'u başlatma / durdurma komutu, cevap verdiği `url`, INIT modundan çıkma süresi.
- **Kodla:** gömülü `service/defaults.toml`'da `start`, `stop`, `url`, `ready_timeout` (istasyon ezebilir);
  özel durumda `Service` alt sınıfı (`[httpcom] service = "modül:Sınıf"`). Göreli yol proje köküne, `{asl}`
  pakete göre; komut proje kökünde çalışır.
- **Doğrula:** servis kapalıyken `asl station apply` başlatır ve `status` OK; INI değişince yeniden başlatır;
  bench açılışı INIT bekleyişini loglar (`HttpCom in INIT mode (503): waiting`).

### L6. 1553 RX etkinleştirme (Tasarım 4)
- **Bul (HttpCom'dan):** etkinleştirme POST'unun gövdesi ve yolu; HttpCom yeniden başlayınca / config değişince
  tekrar gerekir mi; periyodik RX'te de gerekir mi; anahtar (rt, subnet) mi, word count dahil mi.
- **Kodla:** DESIGN Tasarım 4'teki yapı: `Mil1553Protocol.enable`, `Adapter.enable` (base boş),
  `HttpComAdapter.enable` (kilitli küme), `FakeHttpComAdapter` kaydı, `runtime/rx.py` tetik. Önce cevapları
  DESIGN'a yaz, kullanıcı onayı.
- **Doğrula:** Fake ile birim testi (etkinleştirme bir kez gider, HttpCom yeniden başlayınca tekrar); gerçek
  1553'te periyodik olmayan RX mesajı gelir.

### L7. Zaman birimi ve sıra
- **Bul:** `timestamp` birimi (µs mi), GET listesinin kronolojik olup olmadığı, Ethernet / 1553 cevaplarının
  seri ile aynı biçimde olup olmadığı.
- **Kodla:** farklıysa `HttpComAdapter(time_unit=...)` varsayılanı ya da `protocols.py` çevirisi.
- **Doğrula:** loopback'te `MessageSent.timestamp` ile `Record.timestamp` farkı makul; yük testinde sıra
  bozulması yok.

### L8. Yük, tampon ve kilit ölçümü
- **Bul:** 5 ms okuma aralığında kayıp / taşma; seri ve Ethernet birlikteyken `RealHttpComAdapter`'ın tek
  kilidinin GET aralığını ne kadar uzattığı; cevapsız istekte takılma (wrapper'da timeout yok).
- **Kodla:** gerekirse istasyonda `config = { buffersize = ... }`, `poll_interval`; kilit ya da timeout sorunsa
  yol B adaptörü (`kullanim/03`).
- **Doğrula:** `real_httpcom` yük ve eşzamanlılık testleri; sonuç tablosu rapora.

### L9. Filtre ayrıntıları
- **Bul:** HttpCom kısmi bit maskeli imza baytını destekliyor mu; seri akışta filtre konumu neye göre.
- **Kodla:** `asl_testing/adapter/filters.py` `signature_filter` (gerekirse maske); proje envelope `offset`.
- **Doğrula:** `real_httpcom` filtre testi; maskeli imzalı bir mesajla ek test.

### L10. Yeni HttpCom protokolleri (CAN, CameraLink ve diğerleri)
- **Bul / Kodla / Doğrula:** `kullanim/11_yeni_protokol_ekleme.md` (HttpCom'u taramak dahil, adım adım).

### L11. Donanımda doğrulanmamışlar
| Ne | Doğrulama |
|---|---|
| CPX400DP sürücüsü | `asl station status <ist>` → `OK power: <kimlik>`; `bench.power.set` / `measure` ölçümle |
| Genesys GEN60-40 sürücüsü | LAN: `type = "genesys"`, `host`; `asl station status` kimlik "LAMBDA,GEN60-40,..." döner; `OUTP:STAT?` cevabı ("ON"/"1") ve `OUTP:PROT:CLE` (reset_trips) cihazda denenir. Seri: adres / baud ön panelden, `transport = "serial"`; her set "OK" döner. OVP ↔ gerilim %5 kuralı. Tutmazsa `psu/genesys.py` |
| N5765A sürücüsü | `type = "n5700"`, `host` (5025); `*IDN?` modeli N5765A; `OUTP?` 0/1; USB için `transport = "visa"`. Tutmazsa `psu/n5700.py` sınıf alanları |
| AF-R400D | Arka panelde haberleşme portu var mı bakılır (ön panelde yok). Port ve kılavuz bulunursa `ScpiPsu`'dan ya da `Psu`'dan tek dosya; yoksa `ManualPower` / röle |
| USB Moxa seri | `pip install pyserial`; `tests/test_serial_adapter.py` atlanmadan geçer; `SerialPort.find(seri_no)` |
| UDP gerçek cihaz | `examples/station_project` lab2 / lab3 istasyonuyla loopback |
| Signals variant'ları | `pytest --station=lab_a` / `lab_b`; `lab_b`'deki `card = 0` uydurma INI anahtarı L4'e göre düzeltilir |

## A. Altyapıda kalan açıklar (donanım gerekmez, `asl-infra-dev` ile)

| No | Açık | Öneri |
|---|---|---|
| A1 | Thread güvenliği GIL'e dayanıyor (B13) | Free-threaded Python'da import sırasında hata |
| A2 | Aynı kanalda iki aile aynı imzayla eşleşebilir; imzasız iki RX mesajı yok; uzunluk = imza çakışması | ICD'de ayırt edici alan ya da projenin tanıma fonksiyonu |
| A3 | Düz yazmada `after_send` istek bitini silebilir (B12) | `locked_update` kuralı; isteğe bağlı bit bit `after_send` |
| A5 | HttpCom protokolleri kodda üç yerde sabit (adaptörün `protocols` sözlüğü, `LINK_PROTOCOLS`, `station/vias/httpcom.py` `config_type`) | Protokol kayıt tablosu (`kullanim/11`, isteğe bağlı ilk adım) |
| A6 | Monitor zaman ekseni host saati | Gerekirse HttpCom zamanı |
| A7 | Pure-Python CRC yavaş (46 bayt ~33 µs) | Projede `binascii.crc_hqx` |
| A8 | ICD / ağ tanımından sınıf üretimi yok (Tasarım 6) | YAML + şema + kod üretimi |
| A9 | HttpCom olmadan 1553 yok; UDP'de bir portta birden fazla kanal yok | Gerekirse ayrı sürücü |
| A12 | Adım başlıkları terminale / log.txt'ye yazılmıyor (yalnızca doğrulama satırları); VS Code'dan koşan adımları göremiyor | `step` girişinde / çıkışında `[STEP n] başlık ... PASSED/FAILED` log satırı |

## B. Bilinçli olarak yapılmayanlar (kullanıcı kararı)

SUT baseline uyuşmazlığında koşuyu durdurma, çıplak `assert` yasağı, test sınıfı yasağı; `comm.events`
kuyruğu, alan bazlı otomatik sayaç denetimi, `fail_fast`, düğüm başına trace; iki yönlü mesaj için ayrı tampon
(`Direction.BOTH` yerine TX ve RX iki nesne); fazla bayt reddi (kabul edilir, `ExtraBytes` uyarır).
