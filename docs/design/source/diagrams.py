"""Tasarım dokümanının diyagramları: SVG üretir (render_diagrams.js PNG'ye çevirir).

    python diagrams.py <çıktı klasörü>
"""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "img")
OUT.mkdir(parents=True, exist_ok=True)

FONT = "Carlito, Calibri, 'Liberation Sans', sans-serif"
MONO = "'DejaVu Sans Mono', Consolas, monospace"
INK, MUTED, LINE = "#1D2433", "#5B6474", "#8A93A3"

# katman renkleri: (dolgu, kenar)
C = {
    "test": ("#EEF0F3", "#8A93A3"),
    "run": ("#F3EEFB", "#7A5BC7"),
    "bench": ("#E9F6EF", "#2E8B57"),
    "comm": ("#EAF1FC", "#2456C7"),
    "svc": ("#FFF6E5", "#C98A12"),
    "proj": ("#FCEDEE", "#B5464F"),
    "ext": ("#F6F7F9", "#5B6474"),
    "white": ("#FFFFFF", "#2456C7"),
}


class Box:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    @property
    def l(self): return (self.x, self.y + self.h / 2)
    @property
    def r(self): return (self.x + self.w, self.y + self.h / 2)
    @property
    def t(self): return (self.x + self.w / 2, self.y)
    @property
    def b(self): return (self.x + self.w / 2, self.y + self.h)

    def at(self, side, f):
        """Kenarda oransal nokta: side t/b/l/r, f 0..1."""
        if side in "tb":
            return (self.x + self.w * f, self.y if side == "t" else self.y + self.h)
        return (self.x if side == "l" else self.x + self.w, self.y + self.h * f)


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def text(self, x, y, s, size=13, color=INK, weight="normal", anchor="middle", mono=False, italic=False):
        fam = MONO if mono else FONT
        st = ' font-style="italic"' if italic else ""
        self.parts.append(f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" fill="{color}" '
                          f'font-weight="{weight}" text-anchor="{anchor}"{st}>{escape(s)}</text>')

    def box(self, x, y, w, h, title, lines=(), kind="comm", title_size=14, line_size=11.5, mono_lines=True,
            align="middle", radius=8, dashed=False, title_color=None):
        fill, edge = C[kind]
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" '
                          f'stroke="{edge}" stroke-width="1.6"{dash}/>')
        n = len(lines)
        total = title_size + n * (line_size + 4)
        ty = y + (h - total) / 2 + title_size - 2 if n else y + h / 2 + title_size / 3
        tx = x + w / 2 if align == "middle" else x + 10
        self.text(tx, ty, title, title_size, title_color or edge if kind != "test" else INK, "bold", align)
        for i, line in enumerate(lines):
            self.text(tx, ty + (i + 1) * (line_size + 4) + 1, line, line_size, INK, anchor=align,
                      mono=mono_lines)
        return Box(x, y, w, h)

    def band(self, x, y, w, h, title, kind):
        fill, edge = C[kind]
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" '
                          f'fill-opacity="0.55" stroke="{edge}" stroke-width="1.4" stroke-dasharray="5 4"/>')
        self.text(x + 12, y + 20, title, 13.5, edge, "bold", "start")
        return Box(x, y, w, h)

    def arrow(self, a, b, label="", color=LINE, dashed=False, via=None, lx=0, ly=-5, size=10.5, both=False,
              label_anchor="middle"):
        pts = [a] + (via or []) + [b]
        d = "M " + " L ".join(f"{p[0]},{p[1]}" for p in pts)
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        start = ' marker-start="url(#ah)"' if both else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5"{dash} '
                          f'marker-end="url(#ah)"{start}/>')
        if label:
            i = len(pts) // 2
            p, q = pts[i - 1], pts[i]
            mx, my = (p[0] + q[0]) / 2 + lx, (p[1] + q[1]) / 2 + ly
            for k, part in enumerate(label.split("\n")):
                self.text(mx, my + k * (size + 3), part, size, MUTED, anchor=label_anchor, mono=True)

    def save(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}"><defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" '
                f'markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
                f'fill="{LINE}"/></marker></defs><rect width="100%" height="100%" fill="#FFFFFF"/>')
        (OUT / f"{name}.svg").write_text(head + "".join(self.parts) + "</svg>", encoding="utf-8")


# ====================================================================== 1. genel bakış
s = Svg(1100, 800)
s.box(20, 15, 790, 52, "Testler", ["tests/ · pytest fonksiyonları ya da CommTestCase sınıfları"], "test", mono_lines=False)
s.band(20, 82, 790, 92, "Test yürütme ve kayıt", "run")
for i, (n, l) in enumerate([("pytest_plugin", "fixture, faz, hüküm"), ("CommTestCase", "unittest tabanı"),
                            ("checks", "expect/verify/measure"), ("rules", "arka plan kuralları"),
                            ("spec · trace", "kimlik, zaman çizelgesi"), ("report", "report.json")]):
    s.box(32 + i * 129, 107, 120, 56, n, [l], "run", 13, 10.5, mono_lines=False)
st = s.band(20, 190, 790, 470, "Test istasyonu", "bench")
bench = s.box(32, 215, 766, 50, "Bench", ["istasyonu kurar ve açar: adaptörler, Comm, cihazlar, DUT, kurallar · test başı reset / sonu end_test"],
              "bench", 13, 10.5, mono_lines=False)
cm = s.band(32, 290, 520, 355, "Haberleşme (Comm özelliği)", "comm")
s.box(44, 315, 496, 40, "Comm", ["send, start/stop, wait_*, receive, subscribe"], "white", 12.5, 10.5, mono_lines=False)
s.box(44, 364, 244, 58, "Çalışma zamanı", ["Tx · Transport · RxSink", "Dispatcher · Watchdog"], "comm", 12, 10)
ev = s.box(296, 364, 244, 58, "Olaylar", ["EventBus · olay tipleri"], "comm", 12, 10)
s.box(44, 431, 244, 58, "Mesaj", ["Base · FieldType · Signature", "Registry · History"], "comm", 12, 10)
s.box(296, 431, 244, 58, "Kanal", ["Channel · Framing"], "comm", 12, 10)
ad = s.box(44, 498, 496, 58, "Adaptör", ["Adapter · UtsAdapter · Protocol · Fake · Real"], "comm", 12, 10)
dut = s.box(566, 290, 232, 165, "Dut", ["DUT'un durumu", "mesajlarını Comm'dan dinler", "", "State · ensure · BIT", "fazlar"],
            "bench", 13, 10.5, mono_lines=False)
ins = s.box(566, 490, 232, 155, "Instrument", ["mesaj akışı yok:", "ayar yaz, değer ölç", "", "PowerSupply (psu)", "röle, ölçü aleti"],
            "bench", 13, 10.5, mono_lines=False)
for x in (cm, dut):
    s.arrow((x.t[0], 265), x.t)
s.arrow(dut.at("l", 0.25), (552, dut.at("l", 0.25)[1]), "dinler", ly=-6)
s.arrow(dut.b, ins.t, "Bench.power(on)", lx=8, label_anchor="start")
uts = s.box(20, 690, 540, 50, "UTS (HTTP servisi) → hat: Ethernet / RS422 / MIL-STD-1553", [], "ext", 13)
psu = s.box(580, 690, 230, 50, "PSU donanımı (SCPI)", [], "ext", 13)
target = s.box(20, 755, 790, 36, "DUT (hedef cihaz)", [], "ext", 13)
s.arrow(ad.b, uts.t, "HTTP POST / GET", lx=8, label_anchor="start", ly=0)
s.arrow(ins.b, psu.t)
s.arrow(uts.b, (uts.b[0], 755))
s.arrow(psu.b, (psu.b[0], 755))
svc = s.box(840, 364, 240, 130, "Servisler", ["olay aboneleri", "", "CommLogger (CSV)", "ErrorLog", "MonitorService"], "svc", 14, 11, mono_lines=False)
s.text(960, 512, "Comm'un EventBus'ına abone olur", 10.5, MUTED, mono=True)
s.box(840, 15, 240, 330, "Proje tanımları", ["projects/<proje>/", "  header, types, settings", "  channels, framing",
                                              "  messages, dut", "  sim_device", "", "benches/", "  sim.py, lab1.py", "",
                                              "uts_config.py", "pytest.ini", "", "(mesaj, kanal, istasyon", " ve DUT tanımı)"], "proj", 14, 11)
s.save("01_genel")

# ====================================================================== 2b. mesaj + kanal
s = Svg(1100, 470)
base = s.box(380, 20, 340, 80, "BaseMessageStructure", ["base.py · init, validate, decode, pack", "kancalar, has_new, snapshot"])
ft = s.box(30, 20, 270, 80, "FieldType", ["fields.py · Length / Counter", "Checksum / Ascii · .val, kancalar"])
en = s.box(30, 160, 270, 60, "EndianMeta", ["endian.py · big / little"])
sig = s.box(800, 20, 270, 80, "Signature", ["signature.py", "alanlar → offset, mask → id"])
reg = s.box(800, 160, 270, 80, "Registry", ["registry.py · aile başına", "(kanal, id) → nesne"])
tm = s.box(380, 160, 160, 60, "Timing · Direction", ["timing.py"])
stt = s.box(560, 160, 160, 60, "RxState · TxState", ["state.py"])
hist = s.box(560, 280, 160, 70, "MessageHistory", ["history.py", "Record · wait_for"])
ch = s.box(30, 290, 270, 60, "Channel · ChannelSet", ["channel.py · interface, protocol"])
fr = s.box(30, 390, 270, 60, "Framing", ["framing.py · Splitter, Envelope"])
prj = s.box(800, 290, 270, 80, "projects/<proje>/", ["header (aileler, _signature)", "types, channels, messages"], "proj", 13, 11)
s.arrow(ft.r, base.l, "özel alanlar", ly=-6)
s.arrow(en.t, ft.b, "metaclass (FieldType ve Base)", lx=8, label_anchor="start")
s.arrow(sig.l, base.r, "_signature", ly=-10)
s.arrow(base.at("b", 0.9), reg.l, "kaydolur", via=[(686, 130), (760, 130), (760, 200)], ly=-6)
s.arrow(reg.t, sig.b, "compute", lx=8, label_anchor="start")
s.arrow(base.at("b", 0.15), tm.t, "_timing", lx=8, label_anchor="start")
s.arrow(base.at("b", 0.6), stt.t, "rx / tx", lx=8, label_anchor="start")
s.arrow(stt.b, hist.t, "history", lx=8, label_anchor="start")
s.arrow(base.at("l", 0.85), ch.r, "_channel", via=[(340, 88), (340, 320)], dashed=True, lx=-40, ly=60)
s.arrow(ch.b, fr.t, "framing", lx=8, label_anchor="start")
s.arrow(prj.t, reg.b, "türetir / kurar", lx=8, label_anchor="start")
s.text(400, 430, "Kesik çizgi: mesaj kanalını sınıf varsayılanı olarak alır. Dispatcher Registry ile arar, decode eder.",
       11.5, MUTED, anchor="start")
s.save("02b_mesaj_kanal")

# ====================================================================== 2c. adaptör
s = Svg(1100, 460)
ab = s.box(380, 20, 340, 70, "Adapter (ABC)", ["base.py · send, receive, reads, open(sink), close"])
s.box(780, 20, 290, 70, "Received · Polled · AdapterError", ["base.py · sonuç ve hata tipleri"], "comm", 12.5, 10.5)
ua = s.box(380, 140, 340, 80, "UtsAdapter", ["uts/adapter.py · UtsRead-<kanal>", "config, filtre, post / get"])
fk = s.box(250, 300, 260, 70, "FakeUtsAdapter", ["uts/fake.py · bellekte UTS", "inject, overflow, reset"])
rl = s.box(590, 300, 260, 70, "RealUtsAdapter", ["uts/real.py · lab UTS"])
api = s.box(880, 300, 190, 70, "ApiWrapper", ["lab kütüphanesi"], "ext")
pr = s.box(30, 140, 290, 100, "Protocol", ["uts/protocols.py", "Ethernet · Rs422 · Mil1553", "encode, decode, path, timeout"])
cf = s.box(30, 300, 190, 90, "InterfaceConfig", ["Ethernet / Rs422", "/ Mil1553Config", "to_body, from_body"], "comm", 12.5, 10.5)
fl = s.box(780, 140, 290, 70, "signature_filter", ["uts/filters.py · signature → filtre"])
uc = s.box(30, 410, 190, 40, "uts_config.py", [], "proj", 12.5)
sk = s.box(380, 400, 340, 50, "RxSink.deliver / fail", ["runtime/sink.py"], "comm", 12.5, 10.5)
s.arrow(ua.t, ab.b, "uygular", lx=8, label_anchor="start")
s.arrow(fk.t, ua.at("b", 0.25), "alt sınıf", lx=-12, label_anchor="end")
s.arrow(rl.t, ua.at("b", 0.75), "alt sınıf", lx=12, label_anchor="start")
s.arrow(rl.r, api.l, "kullanır", ly=18)
s.arrow(ua.l, pr.r, "protocol()", ly=-14)
s.arrow(pr.at("b", 0.3), cf.t, "config_type", lx=8, label_anchor="start")
s.arrow(ua.r, fl.l, "add_filter", ly=-14)
s.arrow(uc.t, cf.b, "configs=", lx=8, label_anchor="start")
s.arrow(ua.at("b", 0.5), sk.t, "deliver", lx=8, label_anchor="start", ly=60)
s.save("02c_adaptor")

# ====================================================================== 2. haberleşme modülleri
s = Svg(1140, 720)
X = [30, 330, 630, 900]
W = 210
comm = s.box(330, 20, 510, 60, "Comm", ["comm.py · tek giriş noktası"], "white")
tx = s.box(X[0], 150, W, 60, "TxScheduler", ["runtime/tx.py"])
clock = s.box(X[2], 150, W, 60, "UtsClock", ["runtime/clock.py"])
wd = s.box(X[3], 150, W, 60, "RxWatchdog", ["runtime/rx.py"])
tr = s.box(X[0], 300, W, 60, "Transport", ["runtime/transport.py"])
ad = s.box(X[1], 300, W, 60, "UtsAdapter", ["adapter/ · UtsRead-<kanal>"])
sink = s.box(X[2], 300, W, 60, "RxSink", ["runtime/sink.py"])
msg = s.box(X[0], 450, W, 90, "Mesaj", ["BaseMessageStructure", "Registry · RxState", "MessageHistory"])
proto = s.box(X[1], 450, W, 60, "Protocol", ["adapter/uts/protocols.py"])
disp = s.box(X[2], 450, W, 60, "Dispatcher", ["runtime/dispatcher.py"])
ch = s.box(X[0], 600, W, 60, "Channel · Framing", ["channel/"])
uts = s.box(X[1], 600, W, 60, "UTS", ["HTTP servisi"], "ext")
bus = s.box(X[2], 600, X[3] + W - X[2], 60, "EventBus", ["events/bus.py · abonelere kuyrukla dağıtır"])
s.arrow((360, 80), tx.t, "send / start / stop", via=[(360, 115), (135, 115)], lx=0, ly=-6)
s.arrow((810, 80), wd.t, "open / close", via=[(810, 115), (1005, 115)], ly=-6)
s.arrow((435, 80), ad.t, "open(sink)\nreceive(kanal)", lx=10, label_anchor="start", ly=-20)
s.arrow(tx.b, tr.t, "msg._pack()\n→ send", lx=8, label_anchor="start", ly=-10)
s.arrow(tr.r, ad.l, "send", ly=-6)
s.arrow(ad.r, sink.l, "deliver", ly=-6)
s.arrow(ad.b, proto.t, "encode\ndecode", lx=8, label_anchor="start", ly=-10)
s.arrow(proto.b, uts.t, "post / get", lx=8, label_anchor="start", ly=-28)
s.arrow(sink.t, clock.b, "update", lx=8, label_anchor="start")
s.arrow(wd.l, clock.r, "now", ly=-6)
s.arrow(sink.b, disp.t, "frame", lx=8, label_anchor="start")
s.arrow(disp.at("b", 0.2), msg.at("r", 0.8), "lookup + decode", via=[(672, 555), (285, 555), (285, 522)], lx=110, ly=-6)
s.arrow(disp.b, (disp.b[0], 600), "Message*\nUnknown", lx=8, label_anchor="start", ly=-12)
s.arrow(sink.at("r", 0.75), (930, 600), "WireReceived\nRxOverflow", via=[(930, 345)], lx=8, label_anchor="start", ly=-30)
s.arrow(wd.at("b", 0.7), (wd.at("b", 0.7)[0], 600), "RxTimeout\nRxRestored", lx=8, label_anchor="start", ly=-12)
s.arrow(tx.l, bus.at("b", 0.3), "", via=[(14, 180), (14, 695), (bus.at("b", 0.3)[0], 695)],
        dashed=True)
s.text(330, 690, "WireSent · MessageSent · LinkError (TxScheduler yayınlar)", 10.5, MUTED, mono=True, anchor="start")
s.arrow(msg.b, ch.t, "_channel", lx=8, label_anchor="start")
s.save("02_comm_moduller")

# ====================================================================== 3b. servisler
s = Svg(1100, 330)
bus = s.box(380, 20, 340, 60, "EventBus", ["events/bus.py · abone başına kuyruk + thread"])
cl = s.box(30, 150, 300, 80, "CommLogger", ["comm_logger.py", "MessageReceived / Sent → CSV"], "svc")
el = s.box(400, 150, 300, 80, "ErrorLog", ["errors.py", "LinkError, RxOverflow, RxTimeout → dosya"], "svc")
ms = s.box(770, 150, 300, 80, "MonitorService", ["monitor/service.py", "yerel HTTP sayfası (page.html)"], "svc")
rc = s.box(620, 260, 220, 60, "Recorder", ["monitor/recorder.py"], "svc", 13, 11)
sg = s.box(860, 260, 210, 60, "signals", ["alan yolları"], "svc", 13, 11)
csv = s.box(30, 260, 300, 50, "traffic.csv", [], "ext", 13)
s.arrow(bus.at("b", 0.2), cl.t, "abone", via=[(448, 115), (180, 115)], ly=-6)
s.arrow(bus.b, el.t, "abone", lx=8, label_anchor="start")
s.arrow(bus.at("b", 0.8), ms.t, "abone (canlı)", via=[(652, 115), (920, 115)], ly=-6)
s.arrow(ms.at("b", 0.2), rc.t, "", via=[(830, 245), (730, 245)])
s.arrow(rc.r, sg.l)
s.arrow(cl.b, csv.t)
s.arrow(csv.r, rc.l, "Import CSV (offline)", via=[(560, 285), (560, 290)], ly=-8)
s.save("03b_servisler")

# ====================================================================== 3. TX akışı
s = Svg(1100, 300)
steps = [("Test", ["comm.send(msg)", "ya da Tx-<kanal>"], "test"),
         ("TxScheduler", ["msg kilidi", "msg._pack()"], "comm"),
         ("Mesaj", ["on_send kancaları", "length · counter · CRC"], "comm"),
         ("Transport", ["envelope.on_send"], "comm"),
         ("UtsAdapter", ["Protocol.encode", "post(path, if, body)"], "comm"),
         ("UTS", ["timestamp (µs)"], "ext")]
bx = []
for i, (t, l, k) in enumerate(steps):
    bx.append(s.box(15 + i * 180, 40, 165, 90, t, l, k, 14, 11))
for a, b in zip(bx, bx[1:]):
    s.arrow(a.r, b.l)
bus = s.box(360, 200, 500, 70, "EventBus", ["WireSent → MessageSent   (hata: LinkError, send False)"], "comm")
s.arrow(bx[5].b, (bx[5].b[0], 170), "", via=[])
s.arrow((bx[5].b[0], 170), (bx[1].b[0], 170), "sent_time  →  msg._sent()  (after_send, TxState)", dashed=True)
s.arrow((bx[1].b[0], 170), bus.at("l", 0.5), via=[(bx[1].b[0], 235)])
s.text(20, 25, "Gönderim (TX): baytlar mesaj kilidi altında üretilir ve tek POST ile gider", 13, MUTED, anchor="start")
s.save("03_tx")

# ====================================================================== 4. RX akışı
s = Svg(1100, 380)
steps = [("UTS tamponu", ["ring buffer", "isBufferOverflow"], "ext"),
         ("UtsRead-<kanal>", ["get(path, if)", "Protocol.decode", "→ Polled"], "comm"),
         ("RxSink.deliver", ["RxOverflow", "frames_of: splitter", "→ envelope", "clock · WireReceived"], "comm"),
         ("Dispatcher", ["signature lookup", "yoksa kanal lookup", "msg.decode()"], "comm"),
         ("Mesaj nesnesi", ["alanlar · RxState", "rx_history"], "comm")]
bx = []
for i, (t, l, k) in enumerate(steps):
    bx.append(s.box(20 + i * 215, 40, 180, 110, t, l, k, 14, 11))
for a, b in zip(bx, bx[1:]):
    s.arrow(a.r, b.l)
bus = s.box(450, 200, 620, 60, "EventBus", ["MessageReceived · InvalidReceived · UnknownReceived"], "comm")
s.arrow(bx[3].b, (bx[3].b[0], 200))
subs = ["CommLogger", "trace", "RuleEngine", "Dut", "test aboneleri"]
for i, n in enumerate(subs):
    b = s.box(450 + i * 126, 300, 116, 44, n, [], "svc" if i < 1 else ("run" if i < 3 else ("bench" if i == 3 else "test")), 12.5)
    s.arrow((b.t[0], 260), b.t)
wait = s.box(20, 200, 360, 60, "Bekleyen test", ["comm.wait_for / wait_new → history Condition"], "test", 13, 11)
s.arrow(bx[4].at("b", 0.3), wait.r, "uyandırır", via=[(bx[4].at("b", 0.3)[0], 180), (400, 180), (400, 230)], lx=-60,
        dashed=True)
s.text(20, 25, "Alım (RX): okuma adaptörün thread'inde, paket aynı thread'de işlenir; abonelere kuyrukla gider",
       13, MUTED, anchor="start")
s.save("04_rx")

# ====================================================================== 5. test istasyonu
s = Svg(1100, 470)
b = s.box(400, 20, 300, 90, "Bench", ["open · close · reset", "end_test · service · keep"], "bench")
s.box(40, 20, 300, 90, "benches/<istasyon>.py", ["adapters() · instruments()", "create_dut() · power()"], "proj", 13, 11)
s.arrow((340, 65), b.l, "alt sınıf", ly=-8)
cm = s.box(40, 180, 240, 70, "Comm", ["adaptörle kurulur"], "comm")
ins = s.box(330, 180, 240, 70, "Instrument", ["PowerSupply (psu) ..."], "bench")
dut = s.box(620, 180, 220, 70, "Dut", ["durum makinesi"], "bench")
re_ = s.box(880, 180, 190, 70, "RuleEngine", ["bench.rules"], "run")
for x in (cm, ins, dut, re_):
    s.arrow((b.b[0], 110), x.t, "", via=[(b.b[0], 145), (x.t[0], 145)])
s.text(560, 138, "open() kurar", 10.5, MUTED, mono=True, anchor="start")
ad = s.box(40, 330, 240, 60, "Adapter", ["UtsAdapter (+configs)"], "comm")
s.arrow(cm.b, ad.t)
s.arrow(dut.l, ins.r, "power", ly=-8)
s.arrow(dut.at("b", 0.3), cm.at("b", 0.85), "durum mesajını dinler, komut gönderir", via=[(686, 295), (244, 295)], ly=-6)
s.box(330, 330, 740, 60, "trace", ["Comm eylemleri · olaylar · cihaz çağrıları · DUT geçişleri · kural ihlalleri"], "run", 13, 11)
s.text(40, 440, "reset() ile end_test() arasında eklenen abonelikler testindir; bench'in kendileri ve service() ile eklenenler kalır.",
       12, MUTED, anchor="start")
s.save("05_bench")

# ====================================================================== 6. bir testin akışı
s = Svg(1100, 560)
s.band(20, 15, 1060, 110, "Koşu (session)", "run")
items = [("pytest_configure", ["--bench → use_bench", "rapor klasörü"]), ("toplama", ["@spec → marker, -k", "asl_phases sırası"]),
         ("bench fixture", ["shared_bench().open()", "adaptör okur"]), ("koşu sonu", ["report.json", "bench.close()"])]
for i, (t, l) in enumerate(items):
    s.box(35 + i * 262, 42, 240, 70, t, l, "run", 13, 11)
s.band(20, 145, 1060, 395, "Her test (function)", "bench")
seq = [("comm fixture", ["bench.reset()", "temiz durum, rules.begin()"], "bench"),
       ("dut fixture", ["kapı kontrolü,", "dut.enter_phase(faz)"], "bench"),
       ("rules", ["default_rules + modül", "+ test kuralları"], "run"),
       ("trace.begin", ["log.txt yakalanır"], "run")]
bx = []
for i, (t, l, k) in enumerate(seq):
    bx.append(s.box(35 + i * 262, 175, 240, 70, t, l, k, 13, 11))
for a, c in zip(bx, bx[1:]):
    s.arrow(a.r, c.l)
body = s.box(35, 285, 1030, 80, "Test gövdesi", ["comm.send / wait_for → trace eylemi  ·  cihaz ve DUT çağrıları trace'e yazılır",
                                                 "expect_* (sert) · verify / measure (yumuşak) · require (ön koşul) · with step(\"...\")"], "test", 14, 11)
s.arrow(bx[3].b, (bx[3].b[0], 285))
fin = [("bus.flush()", ["kuyruktaki olaylar işlenir"], "run"), ("rules.finish()", ["ihlaller · bench.end_test()"], "run"),
       ("hüküm", ["PASS / FAIL / ERROR / SKIP"], "run"), ("rapor", ["trace.json, report.json"], "run")]
fx = []
for i, (t, l, k) in enumerate(fin):
    fx.append(s.box(35 + i * 262, 410, 240, 70, t, l, k, 13, 11))
for a, c in zip(fx, fx[1:]):
    s.arrow(a.r, c.l)
s.arrow((fx[0].t[0], 365), fx[0].t)
s.text(35, 508, "FAIL: expect, verify, measure, severity=fail kural ihlali", 11, MUTED, anchor="start", mono=True)
s.text(35, 526, "ERROR: DutNotReady (ensure, kapı), require, severity=error kural (ör. LinkOk) → ortam / ön koşul", 11, MUTED, anchor="start", mono=True)
s.save("06_test_akisi")

# ====================================================================== 6b. checks / spec / trace / rules / report
s = Svg(1100, 600)
tb = s.box(380, 20, 340, 60, "Test gövdesi", ["send · wait_* · expect / verify / measure / require"], "test", 14, 11)
cm = s.box(30, 20, 260, 80, "Comm", ["action_listeners", "send, start, stop, wait_*"], "comm")
chk = s.box(380, 150, 340, 80, "checks", ["checks.py · expect (sert), verify / measure", "(yumuşak), require (ön koşul)"], "run")
bus = s.box(800, 150, 270, 80, "EventBus", ["LinkError, RxOverflow, RxTimeout,", "InvalidReceived, DutStateChanged ..."], "comm")
re_ = s.box(800, 290, 270, 80, "RuleEngine", ["rules.py · bench.rules", "Rule.on_event → Violation"], "run")
tr = s.box(380, 290, 340, 80, "trace", ["trace.py · Trace (testin kayıtları)", "step, check, note, action, violation"], "run")
pl = s.box(380, 420, 340, 70, "pytest_plugin / CommTestCase", ["hüküm: checks sonuçları + RuleResult"], "run", 13, 11)
spc = s.box(30, 415, 260, 80, "@spec", ["spec.py · Spec, Change", "id, requirements, level ..."], "run")
rp = s.box(380, 520, 340, 60, "RunReport", ["report.py → report.json, trace.json, log.txt"], "run", 13, 11)
s.arrow(tb.b, chk.t)
s.arrow(tb.l, cm.r, "comm.send ...", ly=-6)
s.arrow(chk.b, tr.t, "check()", lx=8, label_anchor="start")
s.arrow(cm.b, tr.at("l", 0.5), "on_action", via=[(160, 330)], lx=60, ly=-6)
s.arrow(bus.at("l", 0.7), tr.at("r", 0.2), "on_event", via=[(760, 206), (760, 306)], lx=8, label_anchor="start")
s.arrow(bus.b, re_.t, "olaylar", lx=8, label_anchor="start")
s.arrow(re_.l, (720, 345), "on_violation", ly=-6)
s.arrow(re_.b, pl.r, "finish() → RuleResult", via=[(935, 455)], ly=-6)
s.arrow(tr.b, pl.t, "end() → kayıtlar", lx=8, label_anchor="start")
s.arrow(spc.r, pl.at("l", 0.6), "spec_of(test)", ly=-6)
s.arrow(pl.b, rp.t, "add_test(spec, trace, rules)", lx=8, label_anchor="start")
s.save("06b_kayit")

# ====================================================================== 7. DUT durum makinesi
s = Svg(1100, 400)
st = {}
pos = {"OFF": (30, 70), "BOOTING": (270, 70), "PBIT": (510, 70), "OPERATIONAL": (750, 70),
       "NO_RESPONSE": (270, 240), "FAULT": (510, 240), "IBIT_RUNNING": (750, 240)}
for n, (x, y) in pos.items():
    st[n] = s.box(x, y, 160, 56, n, [], "bench", 14)
lost = s.box(950, 240, 130, 56, "LOST", [], "proj", 14)
s.arrow(st["OFF"].r, st["BOOTING"].l, "power_on", ly=-8)
s.arrow(st["BOOTING"].r, st["PBIT"].l, "ilk\nheartbeat", ly=-20)
s.arrow(st["PBIT"].r, st["OPERATIONAL"].l, "PBIT\ngeçti", ly=-20)
s.arrow(st["BOOTING"].b, st["NO_RESPONSE"].t, "boot_timeout", lx=8, label_anchor="start")
s.arrow(st["PBIT"].b, st["FAULT"].t, "PBIT kaldı", lx=8, label_anchor="start")
s.arrow(st["OPERATIONAL"].at("b", 0.3), st["IBIT_RUNNING"].at("t", 0.3), "request_ibit", lx=-8, label_anchor="end")
s.arrow(st["IBIT_RUNNING"].at("t", 0.7), st["OPERATIONAL"].at("b", 0.7), "IBIT bitti", lx=8, label_anchor="start")
s.arrow(st["IBIT_RUNNING"].l, st["FAULT"].r, "CBIT/IBIT\nkaldı", ly=-20)
s.arrow(st["NO_RESPONSE"].l, st["OFF"].at("b", 0.3), "power_off", via=[(78, 268)], lx=10, ly=-8)
s.arrow(st["FAULT"].b, st["OFF"].at("b", 0.7), "power_cycle", via=[(590, 340), (142, 340)], ly=-6)
s.arrow(st["OPERATIONAL"].r, lost.t, "heartbeat\nkesildi", via=[(1015, 98)], lx=8, label_anchor="start", ly=-30)
s.text(1015, 318, "(her durumdan)", 10.5, MUTED, mono=True)
s.text(30, 30, "dut.ensure(state): bulunduğu durumdan istenen duruma götürür (OFF → power_on; FAULT / LOST / NO_RESPONSE → power_cycle)",
       12.5, MUTED, anchor="start")
s.save("07_dut")
print("svg ok", OUT)
