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
