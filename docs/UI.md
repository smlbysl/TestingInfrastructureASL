# asl-ui: yapılandırma ve izleme arayüzü

`asl-ui`, bir asl_testing projesini tarayıcıdan izlemek ve koşturmak için küçük bir sunucudur. İlk sürümün
kapsamı **yapılandırma + izleme**: istasyonları görmek ve kontrol etmek, testleri listelemek, koşu başlatıp
durdurmak, adımları, doğrulamaları, kuralları ve trafiği canlı izlemek, geçmiş raporları açmak.
Arayüz Türkçe ve İngilizce (menü çubuğunun sağındaki TR | EN).

## Çalıştırma

```bash
pip install -e .                 # asl-ui komutu gelir
asl-ui --root yol/proje --open   # varsayılan http://127.0.0.1:8765
python -m asl_testing.ui --root yol/proje   # aynısı
```

| Seçenek | Anlamı |
|---|---|
| `--root` | Proje kökü. Verilmezse bulunduğun klasörden yukarı doğru `pyproject.toml` / `pytest.ini` aranır. |
| `--results` | Sonuç klasörü. Verilmezse `asl_results` (pytest ayarı), o da yoksa `results`. |
| `--host`, `--port` | Dinlenecek adres. Varsayılan yalnızca bu bilgisayar (127.0.0.1). |
| `--token` | Erişim anahtarı. Sayfa `http://adres:port/?token=...` ile açılır. |
| `--open` | Tarayıcıyı açar. |

## Dosya yapısı gerekiyor mu?

Hayır, sabit bir klasör yapısı yok. Arayüz projeyi testlerin kullandığı ayarlardan bulur:

- `pyproject.toml` içindeki `[tool.asl]`: `project`, `channels`, `bench = "modül:Sınıf"`, `station`, `stations`.
- `stations/<ad>.toml` (klasör `stations` anahtarıyla değiştirilebilir); `local.toml` her istasyonun üstüne yazılır.
- pytest ayarı (`testpaths`, `asl_results` vb.).

Bench ayrı bir dosya değildir: projede istediğin yerde duran bir Python sınıfıdır, `[tool.asl] bench` ya da
istasyon dosyasındaki `bench` ile gösterilir. Örnek: `examples/station_project`.

## Canlı mod ve demo

Sayfa sunucudan açılırsa **Canlı** moddadır (menü çubuğunda rozet). Dosya olarak ya da önizleme olarak
açılırsa sahte verili **Demo** moddadır.

Canlı modda:

- Testler `pytest --collect-only` ile toplanır (proje kodu her zaman ayrı süreçte koşar, sunucu içe aktarmaz).
- Koşu `python -m pytest ...` alt sürecidir. Aynı anda tek koşu olur. VS Code'dan ya da komut satırından
  başlatılan koşu da `live.jsonl` üzerinden görülür; o sürerken arayüz yalnızca izler (tek sahip kuralı).
- İstasyon `status` / `check` / `apply` komutları `python -m asl_testing.station` ile çalışır; koşu sürerken
  `apply` reddedilir.
- Arayüzde kod ya da kural düzenlenmez; kaynak salt okunur gösterilir, dosya:satır VS Code'da açılır.

## live.jsonl

pytest eklentisi her koşunun sonuç klasörüne `live.jsonl` yazar (satır başına bir JSON, her satırdan sonra
flush). Kapatmak için `--no-asl-live`.

| `event` | Alanlar |
|---|---|
| `run_start` | station, bench, total, pid, argv |
| `test_start` | id, tc_id, title, requirements |
| `record` | id, record (trace kaydı: step, check, send, wait, violation, ...) |
| `test_end` | id, outcome, duration_s, message |
| `run_end` | summary |

## Sunucuda kullanım

Varsayılan yalnızca yerel dinler. Başka makineden erişim için `--host 0.0.0.0 --token <gizli>` kullan.
POST istekleri `X-ASL: 1` başlığı ister (başka sitelerin istek atmasını önler). `vscode://` bağlantıları
yalnızca arayüz ile proje aynı bilgisayardaysa çalışır.

## Geliştirme

Ön yüz `ui/web` (React + Vite + Tailwind). Derlenmiş hali `asl_testing/ui/static` içinde pakete girer.

```bash
cd ui/web
npm install
npm run dev     # 5173, /api isteklerini 127.0.0.1:8765'e yönlendirir (asl-ui ayrıca açık olmalı)
npm run build   # asl_testing/ui/static'e yazar
```

Yeni metin eklerken Türkçe metni `t("...")` içine yaz, İngilizcesini `src/i18n_en.ts`'e ekle.

## İlk sürümde olmayanlar

- Etkileşimli Bench (arayüzden mesaj gönderme, güç/kanal/düğüm açıp kapama): menüde görünür, canlı modda kapalı.
- Measurement grafiği için gerçek sinyal verisi.
- Mesaj kayıt defteri (Trace'te mesaj ayrıntısı).
- İstasyon dosyalarını arayüzden düzenleme.
