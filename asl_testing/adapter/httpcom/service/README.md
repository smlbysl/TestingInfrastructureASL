# Gömülü HttpCom servisi

Bu klasör HttpCom servisinin asl_testing ile birlikte gelen kopyası içindir. Servis dosyaları (program, INI,
DLL'ler) buraya konur; `pip install -e <repo>` ile herkes aynı servisi alır, istasyon dosyasında yol yazmak
gerekmez.

| Dosya | Ne |
|---|---|
| `defaults.toml` | `[httpcom]` varsayılanları: url, ini, start, stop, ini_format, client. İstasyon dosyası bunları ezer. |
| servis dosyaları | Henüz yok: kullanıcı verecek, local AI buraya koyacak. |

Yol yazımı (defaults.toml ve istasyon dosyasında):

- `{asl}/adapter/httpcom/service/HttpCom.exe`: paketin kurulu olduğu yere göre (herkeste çalışır)
- `tools/httpcom/HttpCom.exe`: proje köküne göre (pyproject.toml klasörü)
- `C:/HttpCom/HttpCom.exe`: mutlak yol

`asl station status <istasyon>` kullanılan gerçek yolları ve her değerin nereden geldiğini (gömülü / istasyon) yazar.

Çalışma biçimi: HttpCom hem düz exe hem Windows servisi olarak çalışabilir. **Varsayılan exe**: `start` programı
arka planda başlatır (yönetici gerekmez; test koşusu bitse de çalışmaya devam eder), `stop` süreci kapatır
(`taskkill /IM <program>.exe /F`). Servis olarak kurulu çalıştırmak isteyen istasyon dosyasında ezer:
`start = "sc start <ad>"`, `stop = "sc stop <ad>"` (yönetici yetkisi gerekir).

Repoya koyma: dosyalar git'e (GitLab) normal dosya olarak pushlanır. Git LFS kullanılırsa `pip install -e` ile
kuran her makinede `git lfs install` yapılmış olmalı, yoksa yalnızca LFS işaretçi dosyaları gelir ve program
çalışmaz. Bu klasördeki her dosya `pyproject.toml` package-data'sına dahildir (`adapter/httpcom/service/*`,
`adapter/httpcom/service/**/*`); editable olmayan kurulumda da (`pip install <repo>`) gelir.

Local AI adımları:
1. Servis dosyalarını bu klasöre koy, GitLab'a pushla (LFS kullanılacaksa yukarıdaki nota bak).
2. `defaults.toml`'daki satırları aç, gerçek program / INI adlarını yaz.
3. INI biçimini `asl_testing/adapter/httpcom/ini.py` (IniFormat), HTTP istemcisini
   `asl_testing/adapter/httpcom/client.py` (make_client) olarak yaz; defaults.toml'da adlarını ver.
4. `asl station status lab1` ve `pytest real_httpcom` ile doğrula; temiz bir venv'de `pip install <repo>`
   (editable değil) sonrası dosyaların `site-packages/asl_testing/adapter/httpcom/service/` altında olduğunu kontrol et.
