# DUT, düğümler (node) ve variant'lı projeler

Üçü de isteğe bağlıdır: DUT'suz, düğümsüz, tek variant'lı proje aynı altyapıyla çalışır.

| Proje türü | Ne yazılır |
|---|---|
| Yalnızca mesaj (DUT yok) | Bench'te `create_dut` yazılmaz; `dut` fixture'ı SKIP eder, `bench.dut is None` |
| DUT'lu | `Dut` alt sınıfı + `Bench.create_dut()` |
| Simüle birimli | `Node` alt sınıfları + `Bench.nodes()` |
| Variant'lı | Signals arayüzü (09) + istasyonda `variant = "A"` |
| Donanımsız (sim) | `via = "sim"` + `on_open`'da simüle DUT (`FakeHttpComAdapter.inject`) |

## DUT

Durum makinesi: `OFF → BOOTING → PBIT → OPERATIONAL ⇄ IBIT_RUNNING`; hata: `FAULT`, `NO_RESPONSE`, `LOST`.
Durum DUT'un kendi mesajlarından okunur; test bekleme döngüsü yazmaz.

```python
class DevDut(Dut):
    heartbeat = "status"            # messages() anahtarı
    heartbeat_period = 0.1
    lost_after = 3                  # bu kadar periyot paket yoksa LOST
    boot_timeout = 5.0

    def messages(self):             # her reset'ten sonra yeniden kurulur
        return {"status": ctrl_status()}

    def read_state(self, name, values):
        return {0: State.BOOTING, 1: State.PBIT, 2: State.OPERATIONAL, 3: State.IBIT_RUNNING,
                7: State.FAULT}.get(values.mode)

    def read_bit(self, name, values):
        return {"pbit": BitResult(done=values.pbit != 0, passed=values.pbit == 1),
                "ibit": BitResult(done=values.ibit != 0, passed=values.ibit == 1)}

    def request_ibit(self):
        self.comm.send(ctrl_command(command=1))
```

| İmza | Amaç |
|---|---|
| `dut.ensure(State.OPERATIONAL, timeout=None)` | Gerekirse güç verir / çevirir, bekler; olmazsa `DutNotReady` (ERROR) |
| `dut.wait_state(state, timeout) -> float` | Bekler, geçen süreyi döndürür |
| `dut.power_on()` / `power_off()` / `power_cycle(off_time)` | `bench.power` üzerinden |
| `dut.run_ibit(timeout) -> BitResult` / `wait_bit(name)` | IBIT iste / sonucu bekle |
| `dut.state`, `dut.bit`, `dut.boot.as_dict()`, `dut.history`, `dut.msgs["status"]` | Durum, BIT, açılış süreleri, geçişler, mesajlar |

Fazlar: `powerup` (DUT kapalı başlar; yalnızca grubun ilk testinden önce kapatılır, sonrakiler aynı açılışta, `14`), `operational` (`ensure`), `malfunction` (`ensure` + test sonu güç çevrimi).
pytest: `@pytest.mark.phase("powerup")`; unittest: sınıfta `phase = "powerup"`. Bir `powerup` testi
başarısızsa sonraki fazların testleri hemen ERROR olur (kapı). Durum değişimi `DutStateChanged` olayıdır;
kurallar ona bağlanabilir (08, `when`).

## Düğüm (Node)

Bench'in simüle ettiği birim (CANoe simülasyon düğümü gibi). Koşu boyu yaşar; mesajları ve periyodikleri
testler arasında sürer; test değiştirdiği özniteliği test sonunda geri alınır.

```python
class SensorNode(Node):
    name = "sensor"
    scenario = "normal"                          # test değiştirebilir: "no_answer", "stuck"

    def messages(self):
        return {"reply": bus_reply()}

    def on_open(self):
        pass                                     # periyodik için: self.start(self.tick)

    @on(bus_poll)                                # her geçerli bus_poll paketinde
    def answer(self, values):
        if self.scenario != "no_answer":
            self.reply.value = 100 + values.sensor
            self.send(self.reply)
```

| İmza | Amaç |
|---|---|
| `@on(MesajSınıfı)` / `@on(OlayTipi)` / `@on(msg, MessageSent)` | Handler (kendi abone thread'inde) |
| `self.send(msg)` / `self.start(msg)` / `self.stop(msg)` | Gönder / koşu boyu periyodik |
| `bench.node("sensor").scenario = "no_answer"` | Testte davranış değiştir (sonraki test "normal" başlar) |

## Variant'lı projeler

Aynı DUT'un farklı hatlarla gelen variant'ları (ör. A = RS422 tek mesaj, B = 1553 çok mesaj) için testler
mesajları değil ortak modeli kullanır: `bench.signals`. Adım adım kurulum, seçim ve örnekler: **13**;
Signals API'si: 09.

| Ne | Nasıl |
|---|---|
| Variant seçimi | istasyonda `variant = "B"`; klasik yolda `Bench.variant = "B"`; tek variant varsa kendiliğinden |
| Diğer variant'ın hatları | bench kendiliğinden düşürür (istasyon yalnızca kendi hattını yazar) |
| Variant'a özgü test | `@variant("A")` (diğerinde SKIP; pytest ve unittest) |
| DUT / simüle DUT | `signals` üzerinden yazılırsa iki variant'ta aynı kod |
| Rapor | `report.json` `run.variant` |

```python
@variant("A")
def test_serial_number(signals, dut):
    dut.ensure(State.OPERATIONAL)
    assert signals.status.value.serial
```

Variant yoksa (tek hat, tek mesaj seti) Signals gerekmez; testler doğrudan mesajları kullanır.

Kaynak: `asl_testing/{dut,node,marks}.py`, `examples/bench_project/dev/{dut,nodes,sim_device,benches}.py`,
`examples/signals_project/`, DESIGN 9.2, 10.4–10.9, 13.
