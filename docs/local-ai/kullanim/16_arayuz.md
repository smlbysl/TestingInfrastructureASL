# Arayüz: `asl ui`

Bir test projesini tarayıcıdan izlemek ve koşturmak için küçük sunucu (yapılandırma + izleme). Ayrıntı:
`docs/UI.md`. Kod: `asl_testing/ui/` (sunucu), `ui/web/` (React kaynağı), `asl_testing/ui/static/` (derlenmiş).

| Komut | Ne yapar |
|---|---|
| `pip install -e "<repo>[ui]"` | `tomlkit` dahil (istasyon dosyası düzenleme yorumları korur) |
| `asl ui init` | Proje kökünde `asl-ui.bat` (Windows çift tık), `asl-ui.sh`, VS Code görevi "ASL: Arayüzü aç" |
| `asl ui --open` | Proje kökünden açar (8765'ten ilk boş port); açıksa var olanı açar (`--new` yenisi) |
| `asl ui --root <proje> --results <klasör>` | Başka proje / sonuç klasörü (varsayılan `[tool.asl.report] folder`) |
| `asl ui --host 0.0.0.0 --token <gizli>` | Başka bilgisayarlardan erişim |

Ne gösterir: istasyonlar (status / check / apply), testler (`pytest --collect-only` ile, ayrı süreçte), koşu
başlat / durdur (tek koşu; VS Code'dan başlayan koşu da `live.jsonl` ile görünür), adımlar / check'ler / kurallar /
trafik canlı, geçmiş raporlar, istasyon dosyası düzenleyici (kaydetmeden önce denetler, yorumları korur, yedek
alır; "Kaydet + apply").

Arayüzün koşu seçenekleri: istasyon (`--station`), faz (`--phase`), anahtar (`-k`), "strict" kutusu
(`-p asl_testing.ui.strict_run`, yalnızca o koşu). Rapor klasörü projenin ayarından gelir.

`live.jsonl`: `[tool.asl.report] files` içinde `"live"` varsa her koşu yazar (run_start, test_start, record,
test_end, run_end).

Yeni metin: Türkçe `t("...")`, İngilizcesi `ui/web/src/i18n_en.ts`; `npm run build` → `asl_testing/ui/static`.

Kaynak: `docs/UI.md`, `asl_testing/ui/{server,project,runner,runs,station_edit,launcher}.py`, `tests/test_ui_server.py`.
