# asl-ui: yapılandırma ve izleme arayüzü

`asl ui`, bir asl_testing projesini tarayıcıdan izlemek ve koşturmak için küçük bir sunucudur. İlk sürümün
kapsamı **yapılandırma + izleme**: istasyonları görmek ve kontrol etmek, testleri listelemek, koşu başlatıp
durdurmak, adımları, doğrulamaları, kuralları ve trafiği canlı izlemek, geçmiş raporları açmak.
Arayüz Türkçe ve İngilizce (menü çubuğunun sağındaki TR | EN).

## Çalıştırma

Önce projenin sanal ortamına (venv) altyapıyı kur: `pip install -e <asl_testing reposu>`.
Sonra proje kökünde bir kez:

```bash
asl ui init        # ya da: python -m asl_testing.ui init
```

Bu üç dosya yazar (var olan dosyanın üstüne yazmaz):

| Dosya | Ne işe yarar |
|---|---|
| `asl-ui.bat` | Windows'ta **çift tıkla**. Önce `asl station apply --auto` (istasyonda `station_apply = true` ise istasyonu kurar). Projedeki `.venv` / `venv` / `env` (ya da bir üst klasördekini) bulur, arayüzü başlatır, tarayıcıyı açar. Pencereyi kapatınca arayüz durur. |
| `asl-ui.sh` | Linux / macOS / sunucu için aynısı. |
| `.vscode/tasks.json` | VS Code görevi **"ASL: Arayüzü aç / Open interface"**. VS Code'da seçili Python yorumlayıcısını (venv) kullanır. |

**VS Code'da:** `Ctrl+Shift+P` → *Tasks: Run Task* → *ASL: Arayüzü aç*. Sayfa tarayıcıda açılır. VS Code
içinde görmek istersen `Ctrl+Shift+P` → *Simple Browser: Show* → terminalde yazan adres
(`http://127.0.0.1:8765/`). Testleri yine VS Code'un Test panelinden koşabilirsin; arayüz o koşuyu da canlı
gösterir. `tasks.json` yorum satırı içeriyorsa dokunulmaz, görev metni ekrana yazılır, elle eklersin.

**Proje başına tek arayüz:** Arayüz zaten açıksa ikinci başlatma yeni sunucu açmaz, var olan sayfayı açar
(`--new` ile yine de yenisi açılır). 8765 doluysa sıradaki boş port seçilir.

Elle başlatmak için:

```bash
asl ui --root yol/proje --open
python -m asl_testing.ui --root yol/proje   # aynısı
```

| Seçenek | Anlamı |
|---|---|
| `--root` | Proje kökü. Verilmezse bulunduğun klasörden yukarı doğru `pyproject.toml` / `pytest.ini` aranır. |
| `--results` | Sonuç klasörü. Verilmezse `[tool.asl.report] folder`, o da yoksa `results`. |
| `--host`, `--port` | Dinlenecek adres. Varsayılan yalnızca bu bilgisayar (127.0.0.1), port 8765'ten itibaren ilk boş port. |
| `--token` | Erişim anahtarı. Sayfa `http://adres:port/?token=...` ile açılır. |
| `--open` | Tarayıcıyı açar. |
| `--new` | Bu projenin arayüzü açık olsa da yenisini başlatır. |

Arayüzsüz kullanım değişmez: `pytest` ve VS Code Test paneli eskisi gibi çalışır, arayüz açık olmak zorunda değil.

## Dosya yapısı gerekiyor mu?

Hayır, sabit bir klasör yapısı yok. Arayüz projeyi testlerin kullandığı ayarlardan bulur:

- `pyproject.toml` içindeki `[tool.asl]`: `project`, `channels`, `bench = "modül:Sınıf"`, `station`, `stations`.
- `stations/<ad>.toml` (klasör `stations` anahtarıyla değiştirilebilir); `local.toml` her istasyonun üstüne yazılır.
- pytest ayarı (`addopts`, `testpaths`) ve `[tool.asl]` ayarları.

Bench ayrı bir dosya değildir: projede istediğin yerde duran bir Python sınıfıdır, `[tool.asl] bench` ya da
istasyon dosyasındaki `bench` ile gösterilir. Örnek: `examples/station_project`.

## İstasyon dosyasını arayüzden düzenleme

Bench sekmesi → **İstasyon dosyası**. İstasyon seçilir; `stations/<ad>.toml` ya da `local.toml` (bu bilgisayara
özel, her istasyonun üstüne yazılır) düzenlenir.

- **Proje ve Bench:** `project`, `channels`, `bench = "modül:Sınıf"`, `variant`, `signals`. Boş alan
  `[tool.asl]` değerini kullanır. DUT, node ve kurallar Bench sınıfının kodundadır; burada yalnızca sınıf seçilir.
- **Arayüzler:** projenin her kanalı bir satır. `via` (sim / httpcom / serial / udp ya da kütüphane dışı "modül:Sınıf") ve ona uygun ayarlar;
  httpcom için INI ayarları ve `config` (HttpCom arayüz config'i). Satırı olmayan kanal ve kanalı olmayan satır
  işaretlenir.
- **HttpCom**, **Güç kaynağı** (tip: cpx400dp, genesys, n5700, scpi, sim ya da "modül:Sınıf"; bağlantı, `switch`, çıkış değerleri) ve **Operatör (manual)**.
- **Yeni / Kopyala** yeni istasyon dosyası açar, **Varsayılan yap** `pyproject.toml` `[tool.asl] station`'ı yazar.

Kaydetmeden önce koşunun yaptığı kontrolün aynısı ayrı süreçte çalışır (proje kanalları, via ayarları, güç).
Sorun varsa dosya yazılmaz, sorunlar listelenir ("Yine de kaydet" ile yazılabilir). Yazma `tomlkit` ile olur:
dosyadaki yorumlar ve sıra korunur (`pip install tomlkit` ya da `asl-testing[ui]`). Eski hali
`<results>/.station-backup/` içine kopyalanır. **Kaydet + apply** kaydettikten sonra `asl station apply` çalıştırır.
Koşu sürerken kaydetme kilitlidir.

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
flush). Kapatmak için `[tool.asl.report] files` listesinden `"live"` çıkarılır.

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
