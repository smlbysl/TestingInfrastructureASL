# Node ve DUT

## Node

`Node(bench, name)` → masadaki benzetilmiş birim (CANoe simülasyon node'u gibi). İstasyonda `[nodes] ad = "modül:Sınıf"`;
gerçek masada `[nodes]` yoktur. Bench açılırken kurulur, koşu boyunca yaşar.

```python
class DeviceNode(Node):
    scenario = "normal"                          # test değiştirir, test sonunda geri döner

    def messages(self):                          # bir kez kurulur; self.answer, self.status olur
        return {"answer": comut(DEST, SRC, 0x20, direction=Direction.TX),
                "status": comut(DEST, SRC, 0x50, direction=Direction.TX)}

    def on_open(self):
        self.every(0.05, self.play_status)       # koşu boyunca periyodik

    def on_reset(self):                          # her kapsam sonunda
        self.ibit_until = 0.0

    @on(comut(SRC, DEST, 0x21, direction=Direction.TX), MessageSent)   # testin gönderdiği her istek
    def answer_request(self, values):
        if self.scenario != "no_answer":
            self.answer.comut[0] = values.comut[0] + 1
            self.play(self.answer)               # sim: cihazdan gelmiş gibi
```

| İmza | Amaç |
|---|---|
| `messages() -> dict` | Node'un mesajları (öznitelik olur) |
| `on_open()`, `on_reset()` | Açılış / kapsam sonu kancaları |
| `send(msg)`, `start(msg)`, `stop(msg)` | Mesajın kendi kanalından gönderim |
| `play(msg)` | Sim'de msg cihazdan gelmiş gibi (`inject` olan adaptör) |
| `every(period, fn)` | Bench kapanana kadar periyodik çağrı |
| `comm`, `bench`, `name` | Erişim |
| `attach()`, `close()`, `values()`, `put_back(saved)` | Altyapı kullanır |

`@on(what, event=MessageReceived)` → `what` mesaj nesnesi / sınıfı (`method(self, values)`, values paketin kopyası)
ya da olay tipi (`@on(LinkError)` → `method(self, event)`). `MessageSent` ile gönderimler dinlenir;
enjekte edilen hata yüzünden gerçek birimin reddedeceği paket (`msg.inject(Fault.bad_checksum())`) handler'a gelmez.
`what` sinyal adı da olabilir: `@on("status")`, `@on("status.mode")`; `heartbeat` da öyle ([15_variant.md](15_variant.md)).

Testte: `bench.node("device").scenario = "no_answer"`. İstasyonda olmayan node `LookupError`.

## DUT

`Dut(bench, name="dut")` → test edilen cihaz; yalnızca dinleyen bir node. İstasyonda `[dut] class = "modül:Sınıf"`;
yoksa `bench.dut` `None`.

```python
class MyDut(Dut):
    heartbeat = STATUS            # cihaz yaşıyor mu
    lost_after = 0.3              # bu kadar heartbeat yok: LOST
    boot_timeout = 2.0            # açılış → ready
    ready = "OPERATIONAL"         # ensure() varsayılanı
    recover_from = ("LOST", "NO_RESPONSE", "FAULT")
    transitions = {"OFF": {"BOOTING"}, "BOOTING": {"PBIT", "LOST"}, "PBIT": {"OPERATIONAL", "FAULT", "LOST"},
                   "OPERATIONAL": {"IBIT", "FAULT", "LOST"}, "IBIT": {"OPERATIONAL", "FAULT", "LOST"}}
    max_time = {"BOOTING": 1.0}

    @on(STATUS)
    def read_status(self, values):
        self.state = {0: "BOOTING", 1: "PBIT", 2: "OPERATIONAL", 3: "IBIT", 7: "FAULT"}.get(values.comut[0], "UNKNOWN")

    def go_IBIT(self):                                  # bench.dut.request("IBIT")
        self.send(IBIT_CMD)

    def on_enter_FAULT(self, before): ...               # isteğe bağlı kancalar
```

| İmza | Amaç |
|---|---|
| `state` | Şimdiki durum (ilk paketten önce `None`) |
| `ensure(state=None, timeout=None)` | Duruma getirir: OFF ise güç açar, `recover_from` ise `restart()`; olmazsa `DutNotReady` (ERROR) |
| `wait_state(state, timeout=None) -> bool` | Durumu bekler |
| `request(state, timeout=None, reached=True)` | `go_<STATE>()` çağırır, duruma ulaşmalı (`reached=False`: ulaşmamalı) |
| `power_on()`, `power_off()`, `restart()` | Güç (`restart` varsayılan: kapat-aç; proje ezebilir) |
| `history`, `time_in(state)` | `[(zaman, önce, sonra)]`, bir durumda geçen süre |
| `boots`, `last_boot` | `Boot(power_on, first_beat, ready)` → `to_first_beat`, `to_ready` |
| `rules()`, `attach()` | Altyapı kullanır |

Altyapının koyduğu durumlar: `OFF`, `LOST`, `NO_RESPONSE`. Diğer adlar projenindir.
DUT durumu kapsam sonunda geri alınmaz.

Durum yöneticisi kuralları: tabloda olmayan geçiş `dut/transition`, `max_time` aşımı `dut/time` (fail);
`bench.rules.allow("dut")`, `expect_violation("dut/transition", count=1)` çalışır. Olaylar: `DutStateChanged`,
`DutStateTooLong`. Kural sınıfları `DutTransition`, `DutTime`.

```python
def test_negative(bench):
    bench.dut.ensure()
    bench.node("device").scenario = "ignore_ibit"
    bench.dut.request("IBIT", timeout=0.3, reached=False)
```
