# Gerçek UTS adaptörünü yazmak (dal `v2.3-adapter-impl`, yerel AI için)

Amaç: gerçek UTS servisiyle konuşan `RealUtsAdapter`'ı yazmak, istasyon dosyasına bağlamak ve hazır kabul
testlerini geçirmek. Ayrıntılı kurallar (cevap biçimleri, thread, filtre gövdesi, ölçümler) `real_uts/README.md`'de;
bu not o işin bu daldaki yerini ve sırasını verir. Tahmin etme: bilmediğin her şey bölüm 6'daki iş listesine girer.

## 1. Bu dalda yapı (kısaca)

| Parça | Ne | Dosya |
|---|---|---|
| Kanal | Yalnızca ad: `Channel("rs422.p0")`. Neyin taşıdığını bilmez | `asl_testing/channel/channel.py` |
| Satır (`lines`) | Adaptör kanal başına bir satırla kurulur: `{kanal: {ayarlar}}` | `asl_testing/adapter/base.py` |
| `Adapter` tabanı | Okuma thread'i (`Read-<kanal>`), `manual`, `poll_interval`, `flush`, `connect`/`disconnect`, `host_clock` | `asl_testing/adapter/base.py` |
| `UtsAdapter` | UTS'ye özgü: protokol tanımları, `send`/`receive`, config, filtre. Soyut: `post`, `get` | `asl_testing/adapter/uts/adapter.py` |
| `FakeUtsAdapter` | Aynı sözleşmenin bellekteki örneği (cevap biçimleri için bak) | `asl_testing/adapter/uts/fake.py` |
| `AdapterSet` | Birden fazla adaptör, Comm'a tek adaptör gibi | `asl_testing/adapter/set.py` |
| `Station`, `Bench` | `stations/<ad>.toml` → adaptörler → Comm | `asl_testing/station.py`, `asl_testing/bench.py` |

UTS satırı: `protocol` (`"rs422"`, `"ethernet"`, `"mil1553"`), `interface` (UTS interface numarası), isteğe bağlı
`config` (adaptör açılırken `set_config` ile yazılır). Başka anahtar `ValueError` verir.

## 2. Yazılacak: `asl_testing/adapter/uts/real.py` (iskelet hazır)

Dosya hazır; `TO DO` yerleri doldurulur. Karar (kullanıcı): `ApiWrapper` dışarıdan verilmez, adaptör onu **kendi
içinde import edip kurar**. Kurucu yalnızca satırları ve ayarları alır.

```python
class RealUtsAdapter(UtsAdapter):
    def __init__(self, lines, **settings):              # settings: manual, poll_interval, timeout, time_unit, log
        super().__init__(lines, **settings)
        self.wrapper = self.make_wrapper()

    def make_wrapper(self):
        from <kullanıcının modülü> import ApiWrapper    # TO DO
        return ApiWrapper(...)                          # adres ortam değişkeninden, koda yazılmaz

    def post(self, path, interface, body, timeout) -> dict:
        try:
            status, answer = self.wrapper.<post çağrısı>(path, interface, body, timeout=timeout)
        except <zaman aşımı / bağlantı hataları> as error:
            raise AdapterError(f"UTS POST {path}/{interface}: {error}") from error
        return self.answer(status, answer)

    def get(self, path, interface, timeout) -> dict: ...            # aynı kalıp
    def read_config / write_config / read_filter / write_filter      # wrapper destekliyorsa
```

- `host_clock = False` UtsAdapter'da zaten var (UTS zamanı). `AdapterSet` bu zamanları host zamanına çevirir.
- Wrapper'da olup karşılığı olmayan işlemler (interface listesi, sürüm, tampon temizleme ...) public metot olarak
  eklenir; kurallar `real_uts/README.md` bölüm 6.
- `asl_testing/__init__.py`'ye `RealUtsAdapter` dışa aktarımı eklenebilir.

**Yazma, override etme:** `send`, `receive`, `open`, `close`, `flush`, `reads`, `connect`, okuma thread'leri,
`get_config` / `set_config` / `*_filter` (base hazır). Çekirdekte başka değişiklik yok; eksik görürsen raporla.

## 3. İstasyona bağlama

Gerçek UTS'nin via adı `httpcom`; istasyon onu doğrudan `RealUtsAdapter` ile kurar. `[httpcom]` bölümünde yalnızca
adaptörün ayarları durur.

```toml
# stations/lab1.toml
[interfaces]
"rs422.p0"    = { via = "httpcom", protocol = "rs422", interface = 0 }
"ethernet.p1" = { via = "httpcom", protocol = "ethernet", interface = 1, config = { bufferSize = 2000 } }

[httpcom]
poll_interval = 0.005
```

```python
from asl_testing import Bench
with Bench("stations/lab1.toml", MyChannels, [ProjectBase]) as bench:
    bench.comm.send(cmd)
```

Interface numaralarını ve config anahtarlarını yerel UTS'ye göre düzelt (bölüm 6). `make_wrapper()` yazılana kadar
`httpcom` satırı olan bir istasyon `NotImplementedError` verir (bilerek).

## 4. Kabul testleri

1. `real_uts/settings.py`'yi doldur: `make_unreachable_wrapper()` (bağlantı hatası testi bu wrapper'ı adaptöre
   takar), `LINES` (her kanalın
   `protocol` / `interface`'i), `LOOPBACKS`, `CONFIG`, yük limitleri. Testleri (`test_real_uts.py`, `conftest.py`)
   değiştirme.
2. `python -m pytest -q -s real_uts`: hepsi geçmeli. Geçmeyeni sebebiyle incele, yalnızca onu yeniden koş (`-k`).
3. `python -m pytest -q`: mevcut testler de geçmeli (şu an 195).
4. İstasyonla bir kez dene: `stations/lab1.toml` ile `Bench` aç, bir mesaj gönder, bir mesaj al.

## 5. Teslim

- Doldurulmuş `asl_testing/adapter/uts/real.py` ve `real_uts/settings.py`, güncel `stations/lab1.toml`.
- Son `real_uts` çıktısı ve kısa rapor: wrapper metotları → adaptör metotları tablosu, biçim farkları ve nerede
  çevrildikleri, thread-safety notu, ölçümler (`real_uts/README.md` bölüm 7).

## 6. Kullanıcı bilgisi gereken işler (önce bunları çöz)

| İş | Neden gerekli | Nereye yazılır |
|---|---|---|
| `ApiWrapper` modülünün yeri ve public metotları | `post` / `get` / config / filtre buna bağlanır | `real.py`, rapor |
| `ApiWrapper`'ın nasıl kurulduğu, UTS adresinin nereden okunacağı (ortam değişkeni adı) | Adres koda yazılmaz | `RealUtsAdapter.make_wrapper()` |
| Yerel UTS'deki interface numaraları ve türleri (INI) | Satırlardaki `interface` | `LINES`, `stations/lab1.toml` |
| Hangi interface'ler arasında loopback var | Loopback testleri | `LOOPBACKS` |
| Config anahtar adları ve güvenle yazılabilecek bir ayar | `config = {...}` ve config testi | `CONFIG`, istasyon |
| Filtre gövdesinin gerçek biçimi | `read_filter` / `write_filter` dönüşümü | `real.py` |
| Zaman birimi (mikrosaniye mi) | `time_unit` | gerekirse `[httpcom] time_unit = ...` |
| Wrapper thread-safe mi | Okuma thread'leri aynı anda `get` çağırır | `real.py`, rapor |
| Python sürümü (3.10 ise `pip install tomli`) | İstasyon dosyası okuma | kurulum notu |

Cevabı bulamadığın bir iş varsa işi durdurma: raporda "kullanıcıya soruldu" diye işaretle, geri kalanla devam et.
