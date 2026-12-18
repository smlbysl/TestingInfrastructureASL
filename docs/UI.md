# asl-ui: yapılandırma ve izleme arayüzü

`asl-ui`, bir asl_testing projesini tarayıcıdan izlemek ve koşturmak için küçük bir sunucudur. İlk sürümün
kapsamı **yapılandırma + izleme**: istasyonları görmek ve kontrol etmek, testleri listelemek, koşu başlatıp
durdurmak, adımları, doğrulamaları, kuralları ve trafiği canlı izlemek, geçmiş raporları açmak.
Arayüz Türkçe ve İngilizce (menü çubuğunun sağındaki TR | EN). Bu sürüm v2.3 altyapısına göredir.

## Çalıştırma

Önce projenin sanal ortamına (venv) altyapıyı kur: `pip install -e <asl_testing reposu>`.
Sonra proje kökünde bir kez:

```bash
asl-ui init        # ya da: python -m asl_testing.ui init
```

Bu üç dosya yazar (var olan dosyanın üstüne yazmaz):

| Dosya | Ne işe yarar |
|---|---|
| `asl-ui.bat` | Windows'ta **çift tıkla**. Projedeki `.venv` / `venv` / `env` (ya da bir üst klasördekini) bulur, arayüzü başlatır, tarayıcıyı açar. Pencereyi kapatınca arayüz durur. |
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
asl-ui --root yol/proje --open
python -m asl_testing.ui --root yol/proje   # aynısı
```

| Seçenek | Anlamı |
|---|---|
| `--root` | Proje kökü. Verilmezse bulunduğun klasörden yukarı doğru `pyproject.toml` / `pytest.ini` aranır. |
| `--results` | Koşu klasörlerinin yeri. Verilmezse `[tool.asl] logs`, o da yoksa `logs/runs`. |
| `--host`, `--port` | Dinlenecek adres. Varsayılan yalnızca bu bilgisayar (127.0.0.1), port 8765'ten itibaren ilk boş port. |
| `--token` | Erişim anahtarı. Sayfa `http://adres:port/?token=...` ile açılır. |
| `--open` | Tarayıcıyı açar. |
| `--new` | Bu projenin arayüzü açık olsa da yenisini başlatır. |

Arayüzsüz kullanım değişmez: `pytest` ve VS Code Test paneli eskisi gibi çalışır, arayüz açık olmak zorunda değil.

## Arayüz projeyi nasıl bulur

Sabit klasör yapısı yok. `pyproject.toml` içinde yalnızca arayüzün okuduğu bir `[tool.asl]` bölümü yeter
(altyapı bu bölümü okumaz):

```toml
[tool.asl]
channels = "projects.example_project.channels:MyChannels"      # kanal sınıfı (istasyon kontrolü için)
projects = ["projects.example_project.header:ProjectBase"]     # mesaj sınıfları tabanı
stations = "stations"                                          # istasyon dosyaları klasörü
logs = "logs/runs"                                             # koşu klasörleri
station = "sim"                                                # varsayılan istasyon
```

Arayüzden başlatılan koşu, istasyonu ve log klasörünü ortam değişkeniyle verir. Projenin `conftest.py`'si
bunları okumalı (yoksa kendi varsayılanını kullanır):

```python
STATION = Path(os.environ.get("ASL_STATION") or ROOT / "stations" / "sim.toml")
LOG_DIR = Path(os.environ.get("ASL_LOG_DIR") or ROOT / "logs" / "runs")
bench = Bench(STATION, MyChannels, PROJECTS, log_dir=LOG_DIR)
```

## Koşu ve izleme

- Testler `pytest --collect-only` ile ayrı süreçte toplanır. Her testin `@spec` alanları (sınıftan gelen ve
  kendi yazdığı ayrı), `@precondition`, `@after_event`, `@rules` ve marker'ları da toplanır.
- Koşu `python -m pytest ...` alt sürecidir. Aynı anda tek koşu olur.
- İzleme koşu klasöründeki dosyalardan yapılır: `traffic.csv` (RX/TX satırları ve RUN/SUITE/TEST_BEGIN,
  TEST_END, EVENT sınır satırları), `errors.log`, `spec.csv`. VS Code'dan ya da komut satırından başlatılan
  koşu da aynı dosyalardan canlı görünür; o sürerken arayüz yalnızca izler.
- Arayüzde kod düzenlenmez; kaynak salt okunur gösterilir, dosya:satır VS Code'da açılır.

## İstasyon dosyasını arayüzden düzenleme

Bench sekmesi → **İstasyon dosyası**. `stations/<ad>.toml` v2.3 biçiminde düzenlenir:

- **Arayüzler (`[interfaces]`):** projenin her kanalı bir satır: `via`, `protocol`, via'nın satır ayarları
  (örneğin `interface`, `ip`, `port`) ve `config`. Satırı olmayan kanal ve kanalı olmayan satır işaretlenir.
- **Adaptörler (via bölümleri):** her via için `class = "modül:Sınıf"` ve adaptör ayarları (örneğin httpcom
  için exe, ini). Boş alan adaptörün varsayılanını kullanır.
- **Güç kaynağı (`[power]`):** tip (cpx400dp, genesys, n5700, scpi, sim ya da "modül:Sınıf"), bağlantı ve
  `[power.output.N]` çıkış değerleri.
- **Node'lar (`[nodes]`)** ve **DUT (`[dut] class`)**.
- **Yeni / Kopyala** yeni istasyon açar, **Varsayılan yap** `[tool.asl] station`'ı yazar.

Kaydetmeden önce koşunun yaptığı kontrolün aynısı ayrı süreçte çalışır: istasyon yüklenir, adaptörler,
güç, node ve DUT sınıfları kurulur. Sorun varsa dosya yazılmaz ("Yine de kaydet" ile yazılabilir). Yazma
`tomlkit` ile olur, yorumlar ve sıra korunur (`pip install tomlkit` ya da `asl-testing[ui]`). Eski hali
`stations/.backup/` içine kopyalanır. Koşu sürerken kaydetme kilitlidir. `apply` yoktur: adaptörler istasyonu
bench açılırken kurar.

## Sunucuda kullanım

Varsayılan yalnızca yerel dinler. Başka makineden erişim için `--host 0.0.0.0 --token <gizli>` kullan.
POST istekleri `X-ASL: 1` başlığı ister. `vscode://` bağlantıları yalnızca arayüz ile proje aynı
bilgisayardaysa çalışır.

## Geliştirme

Ön yüz `ui/web` (React + Vite + Tailwind). Derlenmiş hali `asl_testing/ui/static` içinde pakete girer.

```bash
cd ui/web
npm install
npm run dev     # 5173, /api isteklerini 127.0.0.1:8765'e yönlendirir (asl-ui ayrıca açık olmalı)
npm run build   # asl_testing/ui/static'e yazar
```

Yeni metin eklerken Türkçe metni `t("...")` içine yaz, İngilizcesini `src/i18n_en.ts`'e ekle.

## Plan durumu

U1 taşıma ve U2 istasyon düzenleyici yapıldı. Sırada: U3 test koşturma ve test/suite özellik paneli, U4 mesaj
izleme, U5 Measurement, U6 etkileşimli Bench, U7 rapor, U8 test/suite özelliklerini düzenleme.
