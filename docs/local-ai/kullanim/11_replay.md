# Kayıttan oynatma (ReplayAdapter)

Kaydedilmiş bir koşunun (`traffic.csv`) RX paketlerini testlere geri verir; cihaz olmadan arıza analizi.

```toml
# stations/replay_fault.toml
[interfaces]
"rs422.p0"    = { via = "replay" }
"ethernet.p1" = { via = "replay", recorded = "ethernet.p9" }   # kayıtta kanalın adı başkaydı
[replay]
file  = "records/2026-12-18_08-00-18_lab1/traffic.csv"         # göreli: istasyon klasörüne göre
speed = 1.0                                                     # 2.0 iki kat hızlı, 0 hepsi birden
```

- Her test başında (`begin_test`) o testin kayıttaki `TEST_BEGIN`..`TEST_END` arası RX paketleri, kayıttaki
  aralıklarla oynatılır. Test sırası önemli değil, tek test koşulabilir.
- Test tam adıyla bulunur; bulunamazsa son parçasıyla (fonksiyon adı, kayıtta tekse). Kaydı olmayan test bir şey
  oynatmaz (uyarı). Test sonunda kalanlar atılır.
- Testin gönderdiği yalnızca log'a yazılır (`REPLAY TX ...`).
- RX-INVALID / RX-UNKNOWN satırları da oynatılır; TX ve TX-FAULT satırları oynatılmaz.
- Testler arasında bir şey oynatılmaz: ön koşul ve `@after_event` test başlamadan yapıldığı için cihazın hazır olmasını
  bekleyen testler replay'de ERROR olur.

`ReplayAdapter(lines, *, file, speed=1.0, manual=False, poll_interval=0.002, log=None)` → `find(name)` (kayıttaki test
adı), `begin_test(name)`, `end_test(name)`, `send`, `receive`, `flush`. `read_recording(path)` → `{test: [(TEST_BEGIN'den saniye,
kayıttaki kanal adı, bayt)]}`.

Koşu: `ASL_STATION=stations/replay_fault.toml python -m pytest test_cases/test_x.py::test_y`.
