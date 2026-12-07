"""asl_testing tasarım dokümanı (.docx) üretir.

    python diagrams.py img && node render_diagrams.js img && python build_design.py ../ASL_Testing_Tasarim.docx
"""
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = sys.argv[1]

INK = RGBColor(0x1D, 0x24, 0x33)
MUTED = RGBColor(0x5B, 0x64, 0x74)
ACCENT = RGBColor(0x24, 0x56, 0xC7)
CODE_BG = "F6F7F9"
LINE = "D9DDE4"
BODY_FONT = "Calibri"
MONO = "Consolas"

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.2)
sec.top_margin = sec.bottom_margin = Cm(2.0)

st = doc.styles["Normal"]
st.font.name = BODY_FONT
st.font.size = Pt(10.5)
st.font.color.rgb = INK
st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
st.paragraph_format.space_after = Pt(4)
st.paragraph_format.line_spacing = 1.15

for name, size, color, before, after in [("Heading 1", 17, ACCENT, 18, 6), ("Heading 2", 12.5, INK, 12, 4)]:
    h = doc.styles[name]
    h.font.name = BODY_FONT
    h.font.size = Pt(size)
    h.font.bold = True
    h.font.color.rgb = color
    rf = h.element.rPr.rFonts
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), BODY_FONT)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    h.paragraph_format.space_before = Pt(before)
    h.paragraph_format.space_after = Pt(after)
    h.paragraph_format.keep_with_next = True


def shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), color)
    tcPr.append(sh)


def borders(table, color=LINE, size=4):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single" if color else "nil")
        e.set(qn("w:sz"), str(size))
        e.set(qn("w:color"), color or "auto")
        b.append(e)
    tblPr.append(b)


def cell_margins(table, top=60, bottom=60, left=110, right=110):
    tblPr = table._tbl.tblPr
    m = OxmlElement("w:tblCellMar")
    for k, v in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        e = OxmlElement(f"w:{k}")
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        m.append(e)
    tblPr.append(m)


def runs(par, text, size=None, color=None, bold=False):
    """`kod` parçaları Consolas, **kalın** parçalar kalın."""
    for part in re.split(r"(`[^`]+`|\*\*[^*]+\*\*)", text):
        if not part:
            continue
        if part.startswith("`"):
            r = par.add_run(part[1:-1])
            r.font.name = MONO
            r.font.size = Pt((size or 10.5) - 1)
            r.font.color.rgb = ACCENT
        elif part.startswith("**"):
            r = par.add_run(part[2:-2])
            r.bold = True
        else:
            r = par.add_run(part)
            r.bold = bold
        if size and not part.startswith("`"):
            r.font.size = Pt(size)
        if color and not part.startswith("`"):
            r.font.color.rgb = color
    return par


def no_split(row):
    trPr = row._tr.get_or_add_trPr()
    e = OxmlElement("w:cantSplit")
    trPr.append(e)


def h1(t):
    doc.add_heading(t, level=1)


def h2(t):
    doc.add_heading(t, level=2)


def p(t, **kw):
    return runs(doc.add_paragraph(), t, **kw)


def code(src):
    t = doc.add_table(rows=1, cols=1)
    borders(t, None)
    cell_margins(t, 70, 70, 140, 140)
    c = t.cell(0, 0)
    shade(c, CODE_BG)
    no_split(t.rows[0])
    lines = src.strip("\n").split("\n")
    par = c.paragraphs[0]
    par.paragraph_format.space_after = Pt(0)
    par.paragraph_format.line_spacing = 1.0
    for i, line in enumerate(lines):
        r = par.add_run(line)
        r.font.name = MONO
        r.font.size = Pt(9)
        r._element.rPr.rFonts.set(qn("w:eastAsia"), MONO)
        if "#" in line:
            pass
        if i < len(lines) - 1:
            r.add_break()
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


from pathlib import Path
from docx.enum.section import WD_ORIENT  # noqa: F401

IMG = Path(__file__).resolve().parent / "img"


def table(header, rows, widths, mono_first=False, size=9.5):
    t = doc.add_table(rows=1, cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    borders(t)
    cell_margins(t)
    for i, htext in enumerate(header):
        c = t.rows[0].cells[i]
        shade(c, "EEF0F3")
        runs(c.paragraphs[0], htext, size=size, bold=True)
    hdr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    hdr.append(th)
    for row in rows:
        cells = t.add_row().cells
        for i, txt in enumerate(row):
            if mono_first and i == 0 and not txt.startswith("`"):
                txt = f"`{txt}`"
            runs(cells[i].paragraphs[0], txt, size=size)
    t.autofit = False
    for i, w in enumerate(widths):
        t.columns[i].width = Cm(w)
    for row in t.rows:
        no_split(row)
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def bullets(items):
    for it in items:
        par = doc.add_paragraph(style="List Bullet")
        par.paragraph_format.space_after = Pt(2)
        runs(par, it)


_FIG = [0]


def img(name, width=16.6, caption=None):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.keep_with_next = bool(caption)
    par.add_run().add_picture(str(IMG / f"{name}.png"), width=Cm(width))
    if caption:
        _FIG[0] += 1
        caption = re.sub(r"^Şekil \d+\.", f"Şekil {_FIG[0]}.", caption)
        c = p(caption, size=9, color=MUTED)
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER


def h3(t):
    par = doc.add_paragraph()
    par.paragraph_format.space_before = Pt(10)
    par.paragraph_format.space_after = Pt(3)
    par.paragraph_format.keep_with_next = True
    r = par.add_run(t)
    r.font.name = MONO
    r.font.size = Pt(11)
    r.bold = True
    r.font.color.rgb = ACCENT


def label(name, text):
    par = doc.add_paragraph()
    par.paragraph_format.space_after = Pt(3)
    r = par.add_run(name + ": ")
    r.bold = True
    runs(par, text)
    return par


def api(rows):
    """(üye, parametreler, dönüş, ne yapar)"""
    fixed = []
    for m, prm, ret, what in rows:
        fixed.append([f"`{m}`", prm if (prm in ("—", "") or "`" in prm) else f"`{prm}`",
                      ret if (ret in ("—", "") or "`" in ret) else f"`{ret}`", what])
    table(["Üye", "Parametreler", "Dönüş", "Ne yapar"], fixed, [4.6, 4.4, 2.8, 4.8], size=9)


def module(name, path, gorev, calisma=(), kullanir="", kullanan="", rows=()):
    h3(f"{name}  ·  {path}")
    label("Görev", gorev)
    if calisma:
        lp = p("**Nasıl çalışır:**")
        lp.paragraph_format.space_after = Pt(1)
        lp.paragraph_format.keep_with_next = True
        bullets(calisma)
    if kullanir or kullanan:
        par = doc.add_paragraph()
        par.paragraph_format.space_after = Pt(4)
        if kullanir:
            r = par.add_run("Kullandığı: ")
            r.bold = True
            runs(par, kullanir)
        if kullanir and kullanan:
            par.add_run("    ")
        if kullanan:
            r = par.add_run("Kullanan: ")
            r.bold = True
            runs(par, kullanan)
    if rows:
        api(rows)


# sayfa numarası
def page_number():
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run()
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), kind)
        else:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = text
        run._r.append(e)
    run.font.size = Pt(9)
    run.font.color.rgb = MUTED


page_number()

# ====================================================================== kapak
title = doc.add_paragraph()
title.paragraph_format.space_after = Pt(4)
r = title.add_run("asl_testing Tasarım Dokümanı")
r.bold = True
r.font.size = Pt(26)
r.font.color.rgb = INK
p("Genel ve detaylı tasarım: özellikler, katmanlar, modüller ve aralarındaki ilişkiler", size=12, color=MUTED)
p("Yazar: İsmail Baysal  ·  Dal: v2.2-adapter-bench-dev", size=10, color=MUTED)
p("Bölüm 1 altyapının bütününü anlatır: hangi özellikler var, hangi katmanlara ayrılır, veri nasıl akar. "
  "Bölüm 2–6 her özelliği katman katman ele alır; her modül için görevi, nasıl çalıştığı, kimi kullandığı, "
  "kim tarafından kullanıldığı ve ana sınıf / fonksiyonların parametre ve dönüşleri verilir. Bölüm 7 yeni bir "
  "parçanın nereye ve nasıl ekleneceğini özetler.", size=10, color=MUTED)

# ====================================================================== 1
h1("1. Genel tasarım")
p("asl_testing, ICD'ye bağlı mesajlarla hedef cihaz (DUT) ile Ethernet, RS422 ve MIL-STD-1553 üzerinden "
  "haberleşen testler yazmak için bir altyapıdır. Haberleşme bugün UTS (HTTP servisi) üzerinden yapılır. "
  "Altyapı birbirinden bağımsız modüllerden oluşur: her modülün tek bir görevi vardır, yalnızca altındaki "
  "katmanı bilir ve yerine aynı sözleşmeye uyan başka bir modül konabilir (örneğin UTS yerine başka bir adaptör, "
  "simülasyon istasyonu yerine laboratuvar istasyonu).")

h2("1.1 Özellikler ve katmanlar")
p("Altyapı beş özellikten (feature) oluşur. Her özellik kendi içinde katmanlara, her katman modüllere ayrılır. "
  "Test istasyonunda `Bench` en üsttedir; haberleşme (Comm), cihazlar (Instrument) ve DUT onun altında aynı "
  "seviyededir. Comm mesaj akan hattı, Instrument mesaj akışı olmayan istasyon donanımını (güç kaynağı) yönetir; "
  "Dut ikisini kullanır: durumunu Comm'dan gelen mesajlardan okur, gücü `Bench.power` üzerinden PSU ile verir.")
img("01_genel", caption="Şekil 1. Özellikler, katmanlar ve dış dünya")
table(["Özellik", "Katman / paket", "Görev"], [
    ["Haberleşme (Comm)", "`message/`, `channel/`, `adapter/`, `runtime/`, `events/`, `comm.py`",
     "Mesajı baytlara çevirip hatta gönderir, gelen paketi doğru mesaj nesnesine yazar, olay yayınlar."],
    ["Servisler", "`services/`", "Olay yolunun aboneleri: trafik CSV'si, hata logu, canlı izleme sayfası."],
    ["Test istasyonu", "`bench.py`, `instrument.py`, `dut.py`",
     "İstasyonu tek yerde tarif eder ve açar; cihazları ve test edilen cihazın durumunu yönetir."],
    ["Test yürütme ve kayıt", "`pytest_plugin.py`, `tests/base.py`, `checks.py`, `rules.py`, `spec.py`, "
     "`trace.py`, `report.py`", "Testlerin koşturulması, kontroller, arka plan kuralları, izlenebilirlik ve rapor."],
    ["Proje tanımları", "`projects/<proje>/`, `benches/`, `uts_config.py`, `pytest.ini`",
     "Projeye ve istasyona özel her şey: mesajlar, kanallar, DUT tanımı, istasyonlar, UTS ayarları."],
], [3.4, 6.0, 7.2])

h2("1.2 Bağımlılık yönü")
bullets([
    "Üst katman alttakini kullanır, alttaki üsttekini bilmez. Haberleşme; test istasyonunu, test yürütmeyi ve "
    "pytest'i bilmez.",
    "Haberleşme içinde sıra: `comm.py` → `runtime/` ve `events/` → `adapter/` → `message/`, `channel/`.",
    "UTS'e ait her şey (HTTP yolları, JSON biçimi, config, filtre) yalnızca `adapter/uts/` içindedir. Mesaj, kanal "
    "ve çalışma zamanı UTS'i bilmez.",
    "pytest'i bilen tek modül `pytest_plugin.py`'dir. `Bench`, `Dut`, `checks`, `rules`, `trace` ve `report` "
    "script'ten, unittest'ten ya da Monitor'den de kullanılabilir.",
    "`projects/` yalnızca `message/` ve `channel/` modüllerini kullanır; `benches/` ise `Bench`, adaptörler, "
    "cihazlar ve proje tanımlarını bir araya getirir.",
    "Katmanlar arası gevşek bağ olay yolu (`EventBus`) ile kurulur: servisler, trace, kurallar ve DUT olaylara "
    "abone olur, haberleşme kodu onları tanımaz.",
])

h2("1.3 Dosya yerleşimi")
code('''asl_testing/                  çerçeve (projeden bağımsız)
  comm.py                     Comm: haberleşmenin tek giriş noktası
  message/                    mesaj modeli: base, fields, endian, signature,
                              registry, timing, state, history
  channel/                    kanal ve framing: channel, framing
  adapter/                    adaptör sözleşmesi: base
    uts/                      UTS adaptörü: adapter, protocols, filters,
                              fake, real
  runtime/                    çalışma zamanı: transport, tx, sink,
                              dispatcher, rx, clock, timer
  events/                     olaylar: types, bus
  services/                   olay aboneleri: comm_logger, errors, monitor/
  bench.py                    Bench: test istasyonu
  instrument.py               Instrument, PowerSupply: istasyon cihazları
  dut.py                      Dut, State: test edilen cihazın yaşam döngüsü
  checks.py                   expect / verify / measure / require
  rules.py                    RuleEngine ve hazır kurallar
  spec.py                     @spec: testin kimliği ve gereksinimleri
  trace.py                    testin zaman çizelgesi
  report.py                   report.json
  pytest_plugin.py            pytest eklentisi (pytest'i bilen tek yer)
projects/<proje>/             ICD: header, types, settings, channels,
                              framing, messages, dut
benches/                      istasyonlar: sim.py, lab1.py
uts_config.py                 UTS arayüz ayarları (proje + istasyon farkları)
tests/                        testler; base.py: CommTestCase
pytest.ini                    eklenti, varsayılan bench, faz sırası''')

h2("1.4 Veri akışları")
p("**Gönderim (TX).** Test `comm.send(msg)` çağırır ya da periyodik mesajı kanalın TX thread'i gönderir. "
  "Mesajın kilidi altında baytlar üretilir (kancalar, length, counter, CRC), kanalın envelope'u eklenir, adaptör "
  "protokol tanımıyla UTS isteğini oluşturup POST eder. Başarılı gönderimde mesajın `after_send` kancaları çalışır, "
  "`WireSent` ve `MessageSent` yayınlanır; hata olursa `LinkError` yayınlanır ve `send` `False` döner.")
img("03_tx", caption="Şekil 2. Gönderim akışı")
p("**Alım (RX).** Okumayı adaptör yapar: UTS adaptörü kanal başına bir okuma thread'iyle (`UtsRead-<kanal>`) "
  "periyodik GET yapar ve sonucu `RxSink`'e verir. Sink paketleri splitter ve envelope'tan geçirir, UTS saatini "
  "günceller, `WireReceived` yayınlar ve `Dispatcher`'a verir. Dispatcher paketi signature'dan (yoksa kanaldan) "
  "mesaj nesnesine eşler, doğrular ve yazar; sonuca göre `MessageReceived`, `InvalidReceived` ya da "
  "`UnknownReceived` yayınlar. Bekleyen test mesajın geçmişi üzerinden uyanır, aboneler olayı kendi "
  "thread'lerinde alır.")
img("04_rx", caption="Şekil 3. Alım akışı")
p("**Yönetim (config ve filtre).** Mesaj akışından ayrı, dikine bir yoldur: test ya da bench "
  "`comm.adapter.set_config(...)`, `add_filter(msg)` gibi çağrıları senkron yapar. Thread ve olay kullanılmaz; "
  "sonuç döner ya da `AdapterError` fırlatılır.")

h2("1.5 Thread'ler ve kilitler")
table(["Thread", "Sahibi", "Ne yapar"], [
    ["`UtsRead-<kanal>`", "`UtsAdapter`", "Kanal başına periyodik GET; paketleri aynı thread'de `RxSink` ile işler."],
    ["`Tx-<kanal>`", "`TxScheduler`", "Periyodik mesajı olan kanal başına; zamanı gelen mesajları gönderir."],
    ["`RxWatchdog`", "`Comm`", "Periyodik RX mesajlarının zaman aşımını denetler (`RxTimeout` / `RxRestored`)."],
    ["Abone thread'i", "`EventBus`", "Her abonelik kendi kuyruğu ve thread'iyle; yavaş abone diğerlerini bekletmez."],
    ["Test thread'i", "pytest / unittest", "Test gövdesi; `wait_*` mesaj geçmişinin koşul değişkeninde bekler."],
], [3.6, 3.4, 9.6])
table(["Kilit", "Yer", "Korur"], [
    ["Mesaj `RLock`", "`BaseMessageStructure`", "Gönderim (pack → POST → after_send) ve `locked_update()` bloğu."],
    ["Geçmiş `Condition`", "`MessageHistory`", "Kayıt ekleme ve `wait_for` beklemesi."],
    ["Kanal kilidi", "`RxSink`", "Bir kanalın paketlerini aynı anda tek thread işler; sıra korunur."],
    ["Interface POST kilidi", "`UtsAdapter`", "Aynı UTS arayüzüne aynı anda tek POST."],
    ["Saat kilidi", "`UtsClock`", "Tahmini UTS zamanı (okuma thread'lerinden güncellenir)."],
], [3.6, 3.8, 9.2])
p("Kilit sırası: TX'te mesaj → interface; RX'te kanal → mesaj. TX kanal kilidini almadığı için döngü oluşmaz.")

h2("1.6 Hataların yayılması")
table(["Durum", "Olay", "Görenler", "Sonuç"], [
    ["UTS isteği başarısız (POST / GET)", "`LinkError`", "ErrorLog, trace, `LinkOk` kuralı",
     "`send` False döner; `LinkOk` testi ERROR yapar."],
    ["UTS tamponu taştı", "`RxOverflow`", "ErrorLog, trace, `LinkOk`", "Paketler işlenir; `LinkOk` testi ERROR yapar."],
    ["CRC / boy hatası", "`InvalidReceived`", "trace, `Integrity` kuralı", "Paket mesaja yazılmaz."],
    ["Eşleşmeyen paket", "`UnknownReceived`", "`comm.unknown()`, `NoUnknown`", "Paket listede tutulur."],
    ["Periyodik RX gelmedi", "`RxTimeout`", "ErrorLog, trace, `Periodic`", "Paket gelince `RxRestored`."],
    ["Abone exception'ı", "—", "Genel log (ERROR)", "Abone ve diğer thread'ler devam eder."],
], [4.4, 2.8, 4.6, 4.8])

# ====================================================================== 2
h1("2. Haberleşme (Comm özelliği)")
p("Haberleşme altı katmandan oluşur. Test yalnızca en üstteki `Comm` ile ve mesaj nesneleriyle konuşur; "
  "diğer katmanlar `Comm`'un içinde kurulur ve birbirine bağlanır.")
img("02_comm_moduller", caption="Şekil 4. Haberleşme modülleri ve aralarındaki çağrılar (kesik çizgi: olay yayını)")
table(["Katman", "Soru", "Modüller"], [
    ["Mesaj", "Ne gönderilir / ne geldi?", "`base`, `fields`, `endian`, `signature`, `registry`, `timing`, `state`, `history`"],
    ["Kanal", "Hangi hattan, hangi çerçeveyle?", "`channel`, `framing`"],
    ["Adaptör", "Baytlar hatta nasıl taşınır?", "`base`, `uts/adapter`, `uts/protocols`, `uts/filters`, `uts/fake`, `uts/real`"],
    ["Çalışma zamanı", "Ne zaman gönderilir, gelen nasıl işlenir?", "`transport`, `tx`, `sink`, `dispatcher`, `rx`, `clock`, `timer`"],
    ["Olaylar", "Kim neyi öğrenir?", "`types`, `bus`"],
    ["Comm", "Test neyi çağırır?", "`comm`"],
], [3.0, 5.2, 8.4])

# ---------------------------------------------------------------- 2.1 mesaj
h2("2.1 Mesaj katmanı (message/)")
img("02b_mesaj_kanal", caption="Şekil 0. Mesaj ve kanal katmanlarının alt modülleri")
p("ICD'deki her mesaj bir ctypes yapısıdır. Hiyerarşi: `BaseMessageStructure` → proje sınıfı (header, bayt sırası, "
  "varsayılan kanal) → aile (`_signature`, kendi `Registry`'si) → mesaj sınıfı → nesne. Nesne oluşturulunca "
  "ailesinin registry'sine kaydolur; RX nesnesi gelen paketlerin yazıldığı canlı nesnedir.")
module("BaseMessageStructure", "message/base.py",
       "Bütün mesajların tabanı: ilk değerler, doğrulama ve çözme (decode), baytlara çevirme (pack), kancalar, "
       "RX / TX durumu ve geçmiş.",
       ["Sınıf ayarları alt çizgiyle yazılır: `_channel`, `_direction`, `_timing`, `_signature`, `_defaults`, "
        "`_variable_size`, `_history`. ICD alan adlarıyla çakışmaz.",
        "`pack()` özel alanları (length, counter, checksum) nesnenin bir kopyasında hesaplar ve baytları o kopyadan "
        "üretir; nesneye yalnızca kancanın değiştirdiği özel alanlar geri yazılır.",
        "`decode()` yeni durumu ayrı bir tamponda hazırlar ve nesneye tek kopyayla yazar: tek alan okuması yarım "
        "değer görmez. Birden fazla alan birlikte `snapshot()` ile okunur.",
        "Değişken boylu mesajda ctypes yapısı en büyük boydur; gerçek boy length alanındadır, TX'te `body_size()`."],
       "`fields`, `signature`, `registry`, `state`, `history`, `channel`",
       "`Dispatcher` (decode), `TxScheduler` (pack), `RuleEngine`, `Dut`, testler",
       [("Msg(*args, channel=None, direction=None, rx=None, tx=None, history=None, **alanlar)", "sınıf varsayılanlarını ezen ayarlar",
         "nesne", "Nesneyi oluşturur, varsayılanları uygular, registry'ye kaydeder."),
        ("channel / direction / signature_id", "—", "`Channel` / `Direction` / `int`", "Nesnenin kanalı, yönü, kimliği."),
        ("rx_timestamp / rx_host_time / rx_age", "—", "`float | None`", "Son geçerli paketin UTS zamanı, bilgisayar zamanı, yaşı."),
        ("rx_history", "—", "`MessageHistory | None`", "Son N geçerli paket (TX-only mesajda None)."),
        ("has_new() / peek_new()", "—", "`int`", "Son çağrıdan beri gelen paket sayısı (has_new sıfırlar)."),
        ("has_sent() / peek_sent()", "—", "`int`", "Başarılı gönderim sayısı."),
        ("snapshot()", "—", "mesaj kopyası", "Değerlerin tek adımda alınmış, kayıtsız kopyası."),
        ("locked_update()", "—", "context manager", "Birlikte gitmesi gereken alanları gönderimle yarışmadan yazar."),
        ("initialize()", "—", "—", "Sınıf varsayılanlarına döner; length / checksum yeniden hesaplanır."),
        ("on_receive(callout) / on_send(callout)", "`callout(msg)`", "callout", "RX thread'inde / pack içinde çağrılacak kanca (dekoratör olabilir)."),
        ("validate(raw)", "`raw: bytes`", "`bool`", "Boy ve özel alanları (length, CRC) denetler."),
        ("decode(raw, timestamp=None)", "`raw: bytes, timestamp: float`", "`bool`", "Geçerli paketi nesneye yazar; geçersizse False."),
        ("pack()", "—", "`bytes`", "Gönderilecek baytlar: kancalar → length / counter / checksum."),
        ("body_size() / wire_size()", "—", "`int`", "Checksum öncesi boy / hattaki toplam boy."),
        ("clear_registry() (sınıf)", "—", "—", "Projenin kayıtlı bütün nesnelerini bırakır (test arası)."),
        ])
module("FieldType ve özel tipler", "message/fields.py",
       "Mesajın yaşam döngüsüne katılan alan tipleri: uzunluk, sayaç, checksum, metin ve proje tipleri.",
       ["Her tip dört kancadan istediğini yazar: `on_init` (nesne oluşunca), `on_send` (pack içinde), "
        "`on_receive` (doğrulama), `after_send` (başarılı gönderimden sonra, gönderim kilidi altında).",
        "`.val` değeri `on_get` / `on_set` üzerinden okur / yazar. Aynı baytı paylaşan bitler tek bir tipte "
        "toplanır (örnek `CmdByte`: `msg.cmd.startReq`).",
        "`ChecksumType` her zaman son alandır (`_order = 100`); alt sınıf `compute(data)` yazar."],
       "`endian`", "`BaseMessageStructure`, `projects/<proje>/types.py`",
       [("on_init(msg) / on_send(msg) / after_send(msg)", "`msg`", "—", "Yaşam döngüsü kancaları."),
        ("on_receive(msg, raw)", "`msg, raw: bytes`", "`bool`", "Gelen pakette alan geçerli mi."),
        ("val", "—", "değer", "Alanın değeri (okuma / yazma)."),
        ("offset_in(msg) / from_raw(msg, raw)", "`msg[, raw]`", "`int` / değer", "Alanın konumu / ham paketten okunan değeri."),
        ("LengthType.min_length(msg)", "`msg`", "`int`", "Değişken boylu paketin en küçük geçerli boyu."),
        ("ChecksumType.compute(data)", "`data: bytes`", "`int`", "Checksum hesabı (proje yazar)."),
        ])
module("EndianMeta", "message/endian.py",
       "Mesajın ve özel tiplerin bayt sırası: sınıf tanımında `endian=\"big\"` ya da `\"little\"` (varsayılan little).",
       ["Metaclass, big seçilen sınıfa `BigEndianStructure` tabanını ekler. Alt sınıflar tabanlarının sırasını alır.",
        "Değer projede tek yerde durur (`settings.ENDIAN`). Sırası farklı bir özel tip mesaja konursa `TypeError`."],
       "ctypes", "`BaseMessageStructure`, `FieldType`",
       [("byte_order(cls)", "`cls`", "`'big' | 'little'`", "Sınıfın bayt sırası.")])
module("Signature", "message/signature.py",
       "Mesajı alanlarından bir kimlikle tanır: `Signature(\"src\", \"dest\", \"msgId\")`.",
       ["`bind` ilk nesnede alanların konum, maske ve bayt sırasını bir kez hesaplar; `compute` ham paketten "
        "aynı kimliği üretir. Aile `_signature = None` yazarsa RX mesajı yalnızca kanalından tanınır."],
       "ctypes alan tanımları", "`Registry`, `uts/filters.py`",
       [("Signature(*fields)", "alan adları", "nesne", "Kimliği oluşturan alanlar."),
        ("bind(msg_cls)", "mesaj sınıfı", "—", "Konum ve maskeleri hesaplar."),
        ("compute(raw)", "`raw: bytes`", "`int | None`", "Paketin kimliği; paket kısaysa None."),
        ])
module("Registry", "message/registry.py",
       "Bir ailenin kayıtlı nesneleri ve gelen paket için arama tablosu `(kanal, kimlik) → nesne`.",
       ["Aynı sınıf + kanal + kimlik + yönle oluşturulan nesne eskisinin yerini alır; eskisi bütün listelerden çıkar.",
        "Farklı sınıf aynı kanal ve kimlikle RX'e girerse `ValueError`."],
       "`Signature`", "`BaseMessageStructure` (lookup), `RxWatchdog`, `Dispatcher`",
       [("add(msg) / remove(msg)", "`msg`", "—", "Kaydeder / çıkarır."),
        ("lookup(channel, raw)", "`Channel, bytes`", "`msg | None`", "Paketin nesnesi."),
        ("channels()", "—", "`set[Channel]`", "Ailenin aldığı kanallar."),
        ("clear()", "—", "—", "Bütün nesneleri bırakır."),
        ])
module("Timing, Direction, RxState, TxState", "message/timing.py, message/state.py",
       "Mesajın zamanlaması ve yönü; nesnenin çalışırken değişen RX / TX sayaçları.",
       ["`Timing(period=None, tolerance=2.0)`: period yoksa olay mesajı. RX zaman aşımı `period * tolerance`.",
        "`Direction`: `RX`, `TX`, `BOTH`. `RxState` UTS zamanı, sayaç ve geçmişi; `TxState` gönderim sayacını tutar."],
       "—", "`BaseMessageStructure`, `RxWatchdog`, `TxScheduler`",
       [("Timing.is_periodic", "—", "`bool`", "Periyodik mi."),
        ("RxState.on_receive(timestamp) / check_new()", "`float | None`", "— / `int`", "Paketi sayar / yeni paket sayısı."),
        ("RxState.age()", "—", "`float | None`", "Son paketten beri geçen süre."),
        ("TxState.on_send() / check_sent()", "—", "— / `int`", "Gönderimi sayar / yeni gönderim sayısı."),
        ])
module("MessageHistory, Record", "message/history.py",
       "Bir RX mesajının son N geçerli paketi, sırayla. Canlı nesne son paketi gösterir; aradakiler geçmiştedir.",
       ["Kayıt (`Record`) decode'un yazdığı baytların değişmez kopyasıdır; `seq` bütün mesajlarda tek sayaçtır.",
        "Okuma veriyi tüketmez: her okuyan kendi `mark()`'ını tutar. `wait_for` koşul değişkeniyle bekler, yeni "
        "kayıtta uyanır. Dolunca en eski düşer, `dropped` artar."],
       "—", "`Comm.wait_for`, `CommTestCase`, `checks`, `rules`",
       [("mark()", "—", "`int`", "Şu anki konum."),
        ("since(mark)", "`int`", "`list[Record]`", "İşaretten sonraki kayıtlar."),
        ("last()", "—", "`Record | None`", "Son kayıt."),
        ("wait_for(predicate, after, timeout)", "`fn(snapshot)->bool, int, float`", "`Record | None`", "Koşulu sağlayan ilk yeni kayıt."),
        ("Record.snapshot()", "—", "mesaj kopyası", "O paketin değerleri."),
        ])

# ---------------------------------------------------------------- 2.2 kanal
h2("2.2 Kanal katmanı (channel/)")
module("Channel, ChannelSet", "channel/channel.py",
       "Mantıksal hat: bir arayüz numarası, protokol adı ve framing. Fiziksel ayarlar (IP, baud) kanalda değil, "
       "adaptörün config'indedir.",
       ["Alt sınıflar protokolü belirler: `EthernetChannel`, `Rs422Channel`, `Mil1553Channel(byte_order=...)`.",
        "Proje kanallarını `ChannelSet` alt sınıfında tanımlar; sınıf tanımlanırken bir arayüzün iki kez "
        "kullanılmadığı denetlenir. Mesaj kanalı sınıf varsayılanı olarak alır (`_channel`)."],
       "`framing`", "mesajlar, adaptör, `Transport`, `RxSink`",
       [("Channel(interface, framing=Framing(), name='')", "`int, Framing, str`", "nesne", "Kanal tanımı."),
        ("protocol", "—", "`str`", "`ethernet`, `rs422`, `mil1553`."),
        ("key", "—", "`(str, int)`", "Protokol ve arayüz."),
        ("ChannelSet.all()", "—", "`Iterator[Channel]`", "Projenin bütün kanalları."),
        ("check_channels(channels)", "`Iterable[Channel]`", "—", "Bir arayüz tek kanal; değilse hata."),
        ])
module("Framing, Splitter, Envelope", "channel/framing.py",
       "Mesaj baytları ile hattaki baytlar arasında olanlar.",
       ["Splitter akış seviyesindedir: adaptörden geleni paketlere böler (varsayılan: tek paket).",
        "Envelope paket seviyesindedir: TX'te ekler, RX'te çıkarır; kabul etmezse None döner ve paket o kanalda "
        "bilinmeyen olur. `offset`, mesajın hattaki konumudur (UTS filtresi için)."],
       "—", "`Transport`, `frames_of`, `uts/filters.py`, `projects/<proje>/framing.py`",
       [("Splitter.split(data)", "`bytes`", "`list[bytes]`", "Paketler."),
        ("Envelope.on_send(data)", "`bytes`", "`bytes`", "Hatta gidecek baytlar."),
        ("Envelope.on_receive(wire)", "`bytes`", "`bytes | None`", "Mesaj baytları ya da red."),
        ("Framing(splitter, envelope)", "isteğe bağlı", "nesne", "İkisini birleştirir."),
        ])

# ---------------------------------------------------------------- 2.3 adaptör
h2("2.3 Adaptör katmanı (adapter/)")
p("Adaptör, çekirdek ile cihaza giden sistem arasındaki sınırdır. UTS yerine başka bir sistem gelirse yalnızca "
  "yeni bir adaptör yazılır; mesaj, kanal, çalışma zamanı ve testler değişmez. Okumayı adaptör yapar ve okuduğunu "
  "çekirdeğin verdiği `sink`'e iletir.")
img("02c_adaptor", caption="Şekil 0. Adaptör katmanının alt modülleri")
module("Adapter, Received, Polled, AdapterError", "adapter/base.py",
       "Çekirdeğin adaptörden beklediği sözleşme.",
       ["Zorunlu: `send` ve `receive`. Okuyan adaptör `reads`, `open(sink)` ve `close` yazar. Config ve filtre "
        "isteğe bağlıdır; desteklemeyen adaptör `AdapterError` verir.",
        "`manual=True` adaptörde okuma thread'i yoktur; okumayı test `comm.receive(kanal)` ile yapar."],
       "—", "`Transport`, `RxSink`, `Comm`, `Bench`",
       [("send(channel, wire)", "`Channel, bytes`", "`float | None`", "Baytları gönderir; gönderim zamanı (sn)."),
        ("receive(channel)", "`Channel`", "`Polled`", "Son okumadan beri gelenler (`received`, `overflow`)."),
        ("reads(channel)", "`Channel`", "`bool`", "Kanalı adaptör mü okuyor."),
        ("open(sink) / close()", "`RxSink`", "—", "Okumayı başlatır / durdurur."),
        ("get_config / set_config(target, config=None, **ayarlar)", "kanal ya da mesaj", "`dict` / —", "Arayüz ayarları."),
        ("get_filter / set_filter / clear_filter", "target, groups, kind", "`(kind, groups)` / —", "Alım filtresi."),
        ("add_filter(msg) / remove_filter(msg)", "mesaj", "—", "Mesajın signature baytlarını filtreye ekler / çıkarır."),
        ("AdapterError(message, status=None, code=None)", "—", "istisna", "İstek başarısız (hata cevabı, erişilemedi, zaman aşımı)."),
        ])
module("UtsAdapter", "adapter/uts/adapter.py",
       "UTS'e ait her şey tek sınıfta: mesaj akışı, okuma thread'leri, config ve filtre, ham UTS istekleri.",
       ["`send`: kanalın protokol tanımını seçer, `encode` → `post(path, interface, body)` → cevaptan gönderim zamanı. "
        "Aynı arayüze aynı anda tek POST gider.",
        "`open(sink)`: kanalları denetler, `configs` verilmişse her kanala `set_config` yazar, eski paketleri atar "
        "(flush), sonra kanal başına `UtsRead-<kanal>` thread'ini başlatır (manual değilse).",
        "Okuma thread'i `poll_interval`'de bir GET yapar, `decode` ile `Polled` üretir ve `sink.deliver`'a verir; "
        "hata `sink.fail`'e gider, okuma sürer.",
        "UTS cevabı `{\"statusInfo\": ...}` biçimindedir; 200 olmayan cevabı `answer()` `AdapterError`'a çevirir.",
        "Ham istekler (`post`, `get`, `read_/write_config`, `read_/write_filter`) alt sınıfın işidir."],
       "`Protocol`, `filters`, `Channel`", "`Comm`, `Bench`, `benches/`",
       [("UtsAdapter(time_unit=1e-6, timeout=None, log=None, *, channels=(), configs=None, manual=False, poll_interval=0.005)",
         "kanallar, `{kanal: EthernetConfig(...)}`", "nesne", "Adaptörü kurar."),
        ("protocol(channel)", "`Channel`", "`Protocol`", "Kanalın protokol tanımı."),
        ("flush()", "—", "—", "Kanalların UTS tamponlarını boşaltır."),
        ("post(path, interface, body, timeout)", "`str, int, dict, float`", "`dict`", "POST /{path}/{interface}/messages."),
        ("get(path, interface, timeout)", "`str, int, float`", "`dict`", "GET; `messages`, `isBufferOverflow`."),
        ("read_config / write_config(path, interface[, settings])", "—", "`dict` / —", "Arayüz ayarlarının ham isteği."),
        ("read_filter / write_filter(path, interface[, kind, groups])", "—", "`(kind, groups)` / —", "Filtrenin ham isteği."),
        ("answer(status, body) (statik)", "`int, dict`", "`dict`", "Cevap gövdesi ya da `AdapterError`."),
        ])
module("Protocol ve config sınıfları", "adapter/uts/protocols.py",
       "Bir hat tipinin baytlarının UTS isteğine yazılması ve UTS öğesinden okunması; arayüz config'i.",
       ["`EthernetProtocol` (yol `ethernet`), `Rs422Protocol` (`serials`, 3 sn), `Mil1553Protocol` (`mil1553`). "
        "1553 baytları 16 bitlik değer listesine çevirir: `[rt, subnet, word_count, word, ...]`.",
        "Config sınıflarının alan adları UTS anahtarlarıdır: `EthernetConfig`, `Rs422Config`, `Mil1553Config` "
        "(`buffersize`, `overwriteEnabled=False`, `timeoutAsMs` ortak)."],
       "`Received`", "`UtsAdapter`, `FakeUtsAdapter`, `uts_config.py`",
       [("encode(channel, data)", "`Channel, bytes`", "`dict`", "İstek gövdesi."),
        ("decode(channel, item)", "`Channel, dict`", "`Received`", "UTS öğesi → bayt ve zaman."),
        ("items(answer) / overflow(answer) / sent_time(answer)", "`dict`", "`list` / `bool` / `float`", "Cevabı çözer."),
        ("simulate(channel, data, timestamp)", "—", "`dict`", "Cihaz göndermiş gibi UTS öğesi (sahte adaptör)."),
        ("InterfaceConfig.to_body() / from_body(body)", "—", "`dict` / config", "Config ↔ UTS gövdesi."),
        ])
module("signature_filter", "adapter/uts/filters.py",
       "Mesajın signature baytlarını UTS filtre grubuna çevirir; konum hattaki konumdur (envelope `offset` eklenir).",
       [], "`Signature`, `Envelope.offset`", "`UtsAdapter.add_filter / remove_filter`",
       [("signature_filter(msg, offset=0)", "mesaj, `int`", "`list[(konum, değer)]`", "Tek filtre grubu.")])
module("FakeUtsAdapter", "adapter/uts/fake.py",
       "UTS yerine bellekte çalışan adaptör: geliştirme ve simülasyon istasyonu için. Aynı JSON biçimini kullanır.",
       ["`post` gönderileni saklar, `inject` cihazın gönderdiğini UTS tamponuna koyar, `get` tamponu boşaltır.",
        "Config ve filtreleri saklar (`written`), paketlere uygulamaz."],
       "`UtsAdapter`", "`benches/sim.py`, testler",
       [("inject(channel, data, timestamp=None)", "`Channel, bytes`", "—", "Cihaz paketi gönderdi."),
        ("overflow(channel)", "`Channel`", "—", "Sonraki GET taşma bildirir."),
        ("reset()", "—", "—", "Paketleri, gönderimleri, config ve filtreleri unutur."),
        ])
module("RealUtsAdapter", "adapter/uts/real.py",
       "Laboratuvardaki gerçek UTS'in adaptörü: ham istekleri lab `ApiWrapper`'ı ile yapar.",
       ["`ApiWrapper` import edilmez, constructor'da verilir; istasyon onu `make_wrapper()` ile kurar.",
        "`post`, `get`, config ve filtre istekleri ile wrapper'ın sunduğu diğer işlemleri `UtsAdapter`'ın "
        "beklediği biçime çevirir; süre içinde cevap yoksa `AdapterError`."],
       "`UtsAdapter`, `ApiWrapper`", "`benches/lab1.py`",
       [("RealUtsAdapter(wrapper, **UtsAdapter ayarları)", "wrapper, kanallar, configs", "nesne", "Gerçek UTS adaptörü.")])

# ---------------------------------------------------------------- 2.4 runtime
h2("2.4 Çalışma zamanı katmanı (runtime/)")
module("Transport, RxFrame, frames_of", "runtime/transport.py",
       "Baytları kanal ile adaptör arasında taşır.",
       ["TX: envelope'u ekler, `adapter.send` çağırır. RX: `frames_of` splitter ve envelope'u uygular; envelope "
        "reddederse çerçeve `accepted=False` olur."],
       "`Adapter`, `Framing`", "`TxScheduler`, `RxSink`",
       [("send(channel, data)", "`Channel, bytes`", "`(wire, sent_time)`", "Gönderir; hattaki bayt ve zaman."),
        ("frames_of(channel, polled, host_time)", "`Channel, Polled, float`", "`list[RxFrame]`", "Gelenler → çerçeveler."),
        ("RxFrame", "—", "veri", "`channel, data, wire, timestamp, host_time, accepted`."),
        ])
module("TxScheduler", "runtime/tx.py",
       "Tek seferlik gönderim ve kanal başına periyodik gönderim.",
       ["`send` mesaj kilidi altında: `_pack` → `transport.send` → `_sent` (after_send). Sonra `WireSent` ve "
        "`MessageSent`; hata olursa `LinkError` ve False.",
        "Periyodik mesajı olan kanalın ilk `start`'ında `Tx-<kanal>` thread'i açılır; bir sonraki zaman "
        "`due + period` ile hesaplanır, saat `perf_counter`."],
       "`Transport`, `EventBus`, mesaj", "`Comm`",
       [("send(msg)", "mesaj", "`bool`", "Bir kez gönderir."),
        ("start(msg) / stop(msg)", "mesaj", "—", "Periyodik gönderimi başlatır / durdurur."),
        ("running(channel=None) / is_running(msg)", "—", "`list` / `bool`", "Periyodik gönderilenler."),
        ("start_thread() / stop_thread()", "—", "—", "TX thread'lerini açar / kapatır."),
        ])
module("RxSink", "runtime/sink.py",
       "Adaptörün okuduğunu olaylara ve mesajlara çevirir; adaptörün thread'inde çalışır.",
       ["Kanal kilidi altında: taşma varsa `RxOverflow` → `frames_of` → her çerçeve için saat, `WireReceived`, "
        "`dispatcher.dispatch`. Bir paketteki hata loglanır, diğerleri işlenir."],
       "`Dispatcher`, `EventBus`, `UtsClock`, `frames_of`", "`Adapter` (okuma thread'i), `Comm.receive`",
       [("deliver(channel, polled)", "`Channel, Polled`", "`list[RxFrame]`", "Gelenleri işler."),
        ("fail(channel, error)", "`Channel, Exception`", "—", "Okuma hatası → `LinkError`."),
        ])
module("Dispatcher", "runtime/dispatcher.py",
       "Çerçevenin mesaj nesnesini bulur, çözer ve sonucu yayınlar.",
       ["Önce bütün projelerde signature eşleşmesi, yoksa kanalın signature'sız mesajı. Eşleşme yoksa "
        "`UnknownReceived` (ve `unknown` listesi), doğrulama düşerse `InvalidReceived`, geçerliyse `MessageReceived`."],
       "`Registry` (lookup), `BaseMessageStructure.decode`, `EventBus`", "`RxSink`",
       [("dispatch(frame)", "`RxFrame`", "`msg | None`", "Çerçeveyi işler."),
        ("unknown", "—", "`deque[RxFrame]`", "Eşleşmeyen çerçeveler (son 1000)."),
        ])
module("RxWatchdog", "runtime/rx.py",
       "Periyodik RX mesajlarının zaman aşımı denetçisi; çerçeve okuma yapmaz.",
       ["Her `interval`'de RX mesajlarının yaşını UTS saatiyle ölçer; `period * tolerance` aşılınca `RxTimeout`, "
        "paket gelince `RxRestored`. Adaptörün okumadığı RX kanalı için bir kez hata loglar."],
       "`UtsClock`, `Registry`, `EventBus`", "`Comm`, `Bench.reset`",
       [("start() / stop()", "—", "—", "Denetçi thread'i."),
        ("check()", "—", "—", "Tek denetim turu (testten de çağrılır)."),
        ("reset()", "—", "—", "Zaman aşımı işaretlerini unutur (test arası)."),
        ])
module("UtsClock, timer", "runtime/clock.py, runtime/timer.py",
       "Tahmini UTS \"şimdi\"si; Windows'ta açık Comm süresince 1 ms zamanlayıcı çözünürlüğü.",
       [], "—", "`RxSink`, `RxWatchdog`, `Comm`",
       [("UtsClock.update(timestamp) / now()", "`float | None`", "— / `float | None`", "Saati günceller / okur."),
        ("timer.begin() / end()", "—", "—", "1 ms çözünürlüğü ister / geri verir (sayaçlı)."),
        ])

# ---------------------------------------------------------------- 2.5 olaylar
h2("2.5 Olay katmanı (events/)")
module("EventBus, Subscriber", "events/bus.py",
       "Katmanlar arası yayın / abonelik. Yayıncı aboneyi beklemez.",
       ["Her abonelik kendi kuyruğu ve thread'i olan bir `Subscriber`'dır. `object` tipine abone olan her olayı "
        "alır; `where` ile süzülür. Abone exception'ı loglanır, abone devam eder.",
        "`flush` o ana kadar yayınlanan olayların bütün abonelerce işlenmesini bekler (test sonunda trace ve kurallar için)."],
       "—", "çalışma zamanı (yayınlar); servisler, trace, kurallar, Dut, testler (abone olur)",
       [("subscribe(event_type, handler, where=None, name=None)", "tip, `fn(event)`", "`Subscriber`", "Abone olur."),
        ("unsubscribe(sub)", "`Subscriber`", "—", "Aboneliği bitirir."),
        ("publish(event)", "olay", "—", "Uygun abonelerin kuyruğuna koyar."),
        ("subscribers()", "—", "`list[Subscriber]`", "Etkin abonelikler."),
        ("flush(timeout=1.0)", "`float`", "`bool`", "Kuyruklar boşalana kadar bekler."),
        ("close()", "—", "—", "Kuyruktakiler işlendikten sonra durdurur."),
        ])
h3("Olay tipleri  ·  events/types.py")
table(["Olay", "Alanlar", "Yayınlayan"], [
    ["MessageReceived", "`message, raw, host_time, image, timestamp`", "`Dispatcher`"],
    ["InvalidReceived", "`message, raw, host_time, image, timestamp`", "`Dispatcher`"],
    ["UnknownReceived", "`channel, raw, host_time, timestamp`", "`Dispatcher`"],
    ["MessageSent", "`message, raw, host_time, image, timestamp`", "`TxScheduler`"],
    ["WireReceived / WireSent", "`channel, wire, ...`", "`RxSink` / `TxScheduler`"],
    ["RxTimeout / RxRestored", "`message, age / host_time`", "`RxWatchdog`"],
    ["RxOverflow", "`channel, host_time`", "`RxSink`"],
    ["LinkError", "`channel, operation, error, host_time`", "`TxScheduler`, `RxSink`"],
    ["DutStateChanged", "`old, new, reason, host_time, boot`", "`Dut`"],
], [4.0, 7.6, 5.0], mono_first=True)
p("Bir paket için önce hat seviyesi (`WireReceived`), sonra mesaj seviyesi olay yayınlanır. Mesaj olayları "
  "`snapshot()` ile o paketin değerlerini verir.")

# ---------------------------------------------------------------- 2.6 comm
h2("2.6 Comm (comm.py)")
module("Comm", "comm.py",
       "Haberleşmenin tek giriş noktası: katmanları kurar, birbirine bağlar, açar ve kapatır.",
       ["Kurulumda `EventBus`, `Transport`, `Dispatcher`, `RxWatchdog`, `TxScheduler` oluşturulur.",
        "`open`: zamanlayıcı → `adapter.open(sink)` → watchdog → TX thread'leri. `close` ters sırada; aboneler "
        "kuyruklarını bitirerek durur. İkinci `open` bir şey yapmaz.",
        "Eylemler (`send`, `start`, `stop`, `wait_*`, `receive`) `action_listeners`'a bildirilir; trace bunları "
        "test kodu yazmadan kaydeder."],
       "bütün haberleşme katmanları", "`Bench`, testler, servisler",
       [("Comm(adapter, projects, poll_interval=0.01, logger=None)", "adaptör, proje sınıfları", "nesne", "Haberleşmeyi kurar."),
        ("open() / close() / with comm:", "—", "—", "Açar / kapatır."),
        ("send(msg)", "mesaj", "`bool`", "Bir kez gönderir."),
        ("start(msg) / stop(msg)", "mesaj", "—", "Periyodik gönderim."),
        ("start_all(channel=None) / stop_all(channel=None)", "`Channel`", "`list[msg]`", "Kanaldaki ya da bütün periyodikler."),
        ("wait_new(msg, timeout=1.0)", "mesaj, `float`", "`int`", "Yeni paket sayısı; zaman aşımında 0."),
        ("wait_sent(msg, timeout=1.0)", "mesaj, `float`", "`int`", "Başarılı gönderim sayısı."),
        ("wait_for(msg, predicate, timeout=1.0, after=None)", "mesaj, `fn`, `float`, `int`", "`Record | None`", "Koşulu sağlayan paket."),
        ("receive(channel)", "`Channel`", "`list[RxFrame]`", "Manual adaptörde tek okuma."),
        ("unknown()", "—", "`list[RxFrame]`", "Eşleşmeyen çerçeveler."),
        ("subscribe(event_type, handler, where=None)", "tip, `fn`", "`Subscriber`", "Olaya abone olur."),
        ("on_receive(msg, handler)", "mesaj, `fn(event)`", "`Subscriber`", "Mesajın her geçerli paketi için."),
        ("adapter / bus / action_listeners", "—", "nesne", "Alt katmanlara erişim."),
        ])

# ====================================================================== 3
h1("3. Servisler (services/)")
p("Servisler olay yolunun aboneleridir. Haberleşme kodu onları tanımaz; bir servis eklemek ya da çıkarmak "
  "başka bir modülü değiştirmez. Koşu boyu sürecek servis `bench.service(...)` ile kaydedilir: test arası "
  "reset onu silmez, bench kapanırken kapatılır.")
img("03b_servisler", caption="Şekil 0. Servisler ve olay yolu")
module("CommLogger", "services/comm_logger.py",
       "Gönderilen ve alınan her paketi CSV'ye yazar (zaman, yön, sınıf, kanal, UTS zamanı, baytlar).",
       ["`MessageReceived` ve `MessageSent`'e abone olur; yazma kendi thread'inde olduğu için gönderimi yavaşlatmaz."],
       "`Comm.subscribe`", "`pytest_plugin` (`bench.service` ile koşu boyu `traffic.csv`), Monitor (CSV içe aktarma)",
       [("CommLogger(comm, path)", "`Comm, str`", "nesne", "Kaydı başlatır."),
        ("close()", "—", "—", "Dosyayı kapatır.")])
module("ErrorLog", "services/errors.py",
       "Haberleşme sorunlarını ayrı bir dosyaya yazar: UTS hataları, taşma, RX zaman aşımı, abone hataları.",
       [], "`Comm.subscribe`", "`Bench`, testler",
       [("ErrorLog(comm, path)", "`Comm, str`", "nesne", "Kaydı başlatır."), ("close()", "—", "—", "Kapatır.")])
module("MonitorService, Recorder, signals", "services/monitor/",
       "Mesaj değerlerini zamanla izleyen yerel web sayfası: canlı (olaylardan) ya da CommLogger CSV'sinden.",
       ["`Recorder` her mesaj akışı için (zaman, ctypes görüntüsü) tutar; alan değerleri yalnızca görüntülenen "
        "sinyaller için çözülür. `signals` alan yollarını üretir (`speed`, `comut[0]`, `cmd.startReq`).",
        "Testsiz açılış: `python -m asl_testing.services.monitor <ProjeSınıfı> <mesaj modülü>`."],
       "`Comm.subscribe`, `signals`", "geliştirici (tarayıcı)",
       [("MonitorService(comm=None, projects=(), port=8050)", "Comm, projeler", "nesne", "Sayfa servisi."),
        ("start() / stop() / url", "—", "— / `str`", "Sunucuyu açar / kapatır."),
        ("listen() / unlisten()", "—", "—", "Canlı kaydı başlatır / durdurur."),
        ("Recorder.load_csv(text) / series(id, path)", "—", "`int` / `(t, v, i)`", "CSV yükler / sinyal serisi."),
        ])

# ====================================================================== 4
h1("4. Test istasyonu")
p("Test istasyonu, bir istasyonun ne olduğunu ve nasıl açıldığını tek yerde tarif eder: hangi projeler, "
  "hangi adaptörler, hangi cihazlar, DUT nasıl tanınır, hangi kurallar her testte geçerlidir. Test ne "
  "yapılacağını söyler; aynı test simülasyonda ve laboratuvarda değişmeden koşar. Comm, Instrument, Dut ve "
  "RuleEngine Bench'in altında aynı seviyededir; biri diğerinin içinde değildir.")
img("05_bench", caption="Şekil 5. Bench ve kurduğu parçalar")
module("Bench", "bench.py",
       "İstasyonun taban sınıfı: kurar, açar, test başında temiz duruma getirir, kapatır.",
       ["Alt sınıf `name` ve `projects` verir; `adapters()`, `instruments()`, `create_dut()`, `power(on)`, `default_rules()` yazar. "
        "Modülü import edilince adıyla kaydolur (`Bench.find(\"sim\")`).",
        "`open`: adaptörleri ve `Comm`'u kurar, açar; cihazları bağlar, DUT'u kurup bağlar (`create_dut()` → `dut.attach()`), kural motorunu (`bench.rules`) kurar; trace'i "
        "`Comm.action_listeners`'a ve olay yoluna bağlar. Kendi abonelikleri silinmez.",
        "`reset` (test başı): periyodikler durur, registry temizlenir, bilinmeyenler ve zaman aşımı işaretleri "
        "sıfırlanır, DUT mesajlarını yeniden oluşturur (`dut.on_reset()`, durum korunur), `on_reset()` çağrılır, testin kuralları başlar (`rules.begin()`). Bundan sonra eklenen abonelikler "
        "testindir.",
        "`end_test` (test sonu): `reset`'ten sonra eklenen abonelikleri siler. Testten önce kurulanlar (session "
        "fixture, `setUpClass`, conftest: CommLogger, ErrorLog, Monitor) koşu boyunca kalır. Test içinde koşu boyu "
        "servis kurmak için `bench.service(...)`.",
        "Koşu boyunca tek bench açık kalır: `shared_bench()` pytest eklentisi ve `CommTestCase` için aynı nesneyi verir."],
       "`Comm`, adaptörler, `Instrument`, `Dut`, `RuleEngine`, `trace`", "`pytest_plugin`, `CommTestCase`, `benches/`",
       [("adapters()", "—", "`dict[str, Adapter]`", "İstasyonun adaptörleri (alt sınıf yazar)."),
        ("instruments()", "—", "`dict[str, Instrument]`", "İstasyon cihazları; adıyla erişilir (`bench.psu`)."),
        ("create_dut()", "—", "`Dut | None`", "Test edilen cihaz (varsayılan None); `bench.dut` olarak erişilir."),
        ("power(on)", "`bool`", "—", "DUT'un gücü: PSU, röle ya da simüle cihaz; `Dut.power` çağırır."),
        ("default_rules()", "—", "`list[Rule]`", "Her testte etkin kurallar; varsayılan `Integrity()`, `NoUnknown()`, `LinkOk()`."),
        ("on_reset()", "—", "—", "İstasyona özel test arası temizlik."),
        ("open() / close() / with bench:", "—", "`Bench` / —", "Açar / kapatır."),
        ("reset()", "—", "—", "Test başı: temiz durum, kurallar başlar."),
        ("end_test()", "—", "—", "Test sonu: testin aboneliklerini siler."),
        ("service(svc)", "CommLogger, ErrorLog ...", "svc", "Koşu boyu servis; abonelikleri kalır, `close()` kapatır."),
        ("keep(subscriber)", "`Subscriber`", "—", "Test eklemiş olsa da `end_test`'in silmediği abonelik."),
        ("rules", "—", "`RuleEngine`", "Testlerin kural motoru."),
        ("flush(timeout=1.0)", "`float`", "`bool`", "Olayların işlenmesini bekler."),
        ("comm / adapter", "—", "nesne", "Açık Comm ve adaptörü."),
        ("Bench.find(name) / Bench.load(modules)", "`str` / modüller", "sınıf / —", "Ada göre bulur / modülleri yükler."),
        ("use_bench(name, modules) / shared_bench() / close_shared_bench()", "—", "— / `Bench` / —", "Koşunun ortak bench'i."),
        ])
module("Instrument, PowerSupply", "instrument.py",
       "Mesaj akışı olmayan istasyon cihazları (güç kaynağı, röle, ölçü aleti). Adaptör değildir: ayar yazılır, "
       "değer ölçülür; SCPI ile seri ya da Ethernet üzerinden konuşması kendi iç detayıdır.",
       ["`Instrument` tabanı `open` / `close` ve trace kaydını sağlar: her çağrı (`psu.set_voltage 28.0 V`) testin "
        "zaman çizelgesine eylem olarak yazılır.",
        "İstasyonda olmayan bir cihazı isteyen test (fixture parametresi) atlanır (SKIP)."],
       "`trace`", "`Bench`, `Dut.power`, testler",
       [("Instrument.open() / close()", "—", "—", "Bağlantı."),
        ("PowerSupply(resource)", "VISA adresi", "nesne", "Güç kaynağı."),
        ("set_voltage(volt) / set_current_limit(amper)", "`float`", "—", "Çıkış ayarı."),
        ("on() / off() / is_on", "—", "— / `bool`", "Çıkışı açar / kapatır."),
        ("power_cycle(off_time=1.0)", "`float`", "—", "Kapat, bekle, aç."),
        ("measure_voltage() / measure_current()", "—", "`float`", "Ölçüm."),
        ])
module("Dut, State, BootRecord, BitResult, DutNotReady", "dut.py",
       "Test edilen cihazın güncel durumu tek nesnede: testler ve fixture'lar ondan ister "
       "(`dut.ensure(State.OPERATIONAL)`), testte ayrıca bekleme döngüsü yazılmaz. pytest'i bilmez.",
       ["Bench `create_dut()` ile kurar, `attach()` ile bağlar: DUT mesajlarının paketlerine bench aboneliğiyle "
        "abone olur ve heartbeat denetçisini başlatır. Abonelik bench'indir, reset silmez; durum testler boyunca korunur.",
        "Her pakette `read_state(name, values)` durumu, `read_bit(name, values)` BIT sonuçlarını verir. `read_state` "
        "None dönerse durum heartbeat ve BIT sonuçlarından çıkarılır (BIT kaldı → FAULT, IBIT bitti → OPERATIONAL).",
        "Heartbeat denetimi: BOOTING'de `boot_timeout` içinde heartbeat yoksa NO_RESPONSE; heartbeat "
        "`lost_after` periyot gelmezse LOST.",
        "Her geçiş `DutStateChanged` olarak yayınlanır (OPERATIONAL'a geçişte açılış süreleriyle); trace ve kurallar görür.",
        "Fazlar (`PHASES`): `powerup` → güç kapalı başlar; `operational` → `ensure(OPERATIONAL)`; `malfunction` → "
        "aynısı, testten sonra `power_cycle`. `enter_phase` / `leave_phase` eklenti ve `CommTestCase` tarafından çağrılır.",
        "İstenen duruma ulaşılamazsa `DutNotReady`: test FAIL değil ERROR olur, sorun ön koşuldadır."],
       "`Comm`, `Bench.power`, `EventBus`", "`Bench`, `pytest_plugin` (`dut` fixture'ı), `CommTestCase`, `rules.when`, testler",
       [("heartbeat / heartbeat_period / lost_after / boot_timeout", "sınıf ayarları", "—", "Heartbeat mesajının `messages()` anahtarı ve süreler."),
        ("messages()", "—", "`dict[str, msg]`", "DUT'un RX mesajları (proje yazar; her reset'te yeniden)."),
        ("read_state(name, values)", "`str`, snapshot", "`State | None`", "Paketten durum (proje yazar)."),
        ("read_bit(name, values)", "`str`, snapshot", "`dict[str, BitResult]`", "Paketteki BIT sonuçları (proje yazar)."),
        ("request_ibit()", "—", "—", "IBIT komutunu gönderir (proje yazar)."),
        ("power(on)", "`bool`", "—", "Varsayılan `bench.power(on)`."),
        ("state / alive", "—", "`State` / `bool`", "Son durum / heartbeat süresinde geldi mi."),
        ("bit / boot / history", "—", "`dict` / `BootRecord` / `list[Transition]`", "BIT sonuçları, açılış süreleri, geçişler."),
        ("power_on() / power_off() / power_cycle(off_time=0.0)", "`float`", "—", "Güç; `power_on` açılış kaydını başlatır."),
        ("wait_state(state, timeout=None)", "`State, float`", "`float`", "Bekler, geçen süreyi döner; olmazsa `DutNotReady` (geçmişle)."),
        ("ensure(state=OPERATIONAL, timeout=None)", "`State, float`", "—", "OFF → power on; FAULT / LOST / NO_RESPONSE → power cycle; sonra bekler."),
        ("run_ibit(timeout=None)", "`float`", "`BitResult`", "IBIT ister ve sonucunu bekler."),
        ("wait_bit(name, timeout=None)", "`str, float`", "`BitResult`", "Bir BIT sonucunu bekler."),
        ("enter_phase(name) / leave_phase(name)", "`str`", "—", "Fazın giriş durumu / fazdan sonra toparlama."),
        ("attach() / on_reset() / close()", "—", "—", "Bench'in çağırdıkları."),
        ("BitResult / BootRecord / Transition", "—", "veri", "`done, passed, code, time` · `power_on, first_heartbeat, pbit_done, operational` · `time, old, new, reason`."),
        ])
img("07_dut", caption="Şekil 6. DUT durum makinesi")

# ====================================================================== 5
h1("5. Test yürütme ve kayıt")
p("Bu özellik testlerin nasıl koşturulduğunu, kontrollerin nasıl kaydedildiğini ve sonucun nasıl raporlandığını "
  "belirler. pytest'e bağlı tek modül eklentidir; diğerleri unittest ve script ile de çalışır.")
img("06_test_akisi", caption="Şekil 0. Bir koşu ve bir testin akışı")
h2("Beş modülün ilişkisi: checks, spec, trace, rules, report")
p("**trace** testin zaman çizelgesidir ve diğerlerinin buluştuğu yerdir. Comm her eylemi (`send`, `start`, `wait_*`) "
  "`action_listeners` ile, olay yolu hataları (`LinkError`, `RxTimeout` ...) `on_event` ile trace'e yazar; test kodu "
  "bunun için bir şey yazmaz.")
p("**checks** testin kendi kontrolleridir: `expect` sert (test durur), `verify` / `measure` yumuşak (sonda "
  "değerlendirilir), `require` ön koşul (ERROR). Her biri sonucunu `trace.check` ile trace'e yazar.")
p("**rules** test sürerken arka planda geçerli olması gereken koşullardır. `RuleEngine` olay yolunu dinler, ihlalleri "
  "trace'e `violation` olarak yazar ve test sonunda `RuleResult` verir.")
p("**spec** testin kimliğidir (`@spec`: id, gereksinimler, seviye, teknik, sürüm). Koşuyu etkilemez; eklenti onu "
  "`spec_of(test)` ile okur, test seçimi (`-k`, `-m requirement`) ve rapor için kullanır.")
p("**report** sondur: test bitince eklenti (ya da `CommTestCase`) hükmü verir (checks sonuçları + RuleResult) ve "
  "`RunReport.add_test(spec, trace, rules)` ile `report.json`, `trace.json` ve `log.txt` yazılır.")
img("06b_kayit", caption="Şekil 0. checks, spec, trace, rules ve report arasındaki bağlar")
module("pytest_plugin", "pytest_plugin.py",
       "pytest ile altyapı arasındaki tek bağ: bench seçimi, fixture'lar, faz sırası, hüküm ve rapor.",
       ["`pytest.ini`'de açılır: `addopts = -p asl_testing.pytest_plugin --bench=sim`, `asl_benches`, "
        "`asl_results`, `asl_phases = powerup operational malfunction`.",
        "Toplamada `@spec` id'leri marker ve keyword olur (`-m requirement`, `-k EOS-104`). Testler faz sırasına dizilir: "
        "fazsız testler önce, sonra `asl_phases` sırası; faz içinde dosya sırası korunur. Bilinmeyen faz kullanım hatasıdır.",
        "Kapı: powerup fazında bir test düşerse sonraki fazların `dut` kullanan testleri \"DUT did not power up\" "
        "sebebiyle (`DutNotReady`) hemen ERROR olur, boşuna zaman aşımı beklenmez.",
        "Her testte trace ve log açılır. Test gövdesinden sonra (`pytest_runtest_call`) `rules.finish()`: `fail` ihlali "
        "gövde geçse bile FAIL, `error` ihlali (LinkOk) `comm` teardown'ında ERROR. Kural sonucu rapora eklenir, "
        "rapor yeniden yazılır.",
        "Rapor açıksa koşu boyu trafik `bench.service(CommLogger(...))` ile `results/<koşu>/traffic.csv`'ye yazılır."],
       "`Bench`, `Dut`, `RuleEngine`, `checks`, `spec`, `trace`, `report`", "pytest",
       [("--bench=<ad>", "seçenek", "—", "Koşunun istasyonu (varsayılan pytest.ini'de)."),
        ("--phase=<faz>", "seçenek", "—", "Yalnızca o fazın testleri."),
        ("--no-asl-report / --no-asl-traffic", "seçenek", "—", "Rapor / `traffic.csv` yazılmaz."),
        ("--asl-requirements=<csv>", "seçenek", "—", "Gereksinim dışa aktarımı (id, revision); rapora etki analizi."),
        ("bench (session)", "fixture", "`Bench`", "Açık bench; koşu sonunda kapanır."),
        ("comm (function)", "fixture", "`Comm`", "Reset edilmiş Comm; sonda periyodikler durur, `end_test`."),
        ("adapter / psu", "fixture", "nesne", "Bench'in parçaları; bench'te yoksa SKIP."),
        ("dut", "fixture", "`Dut`", "Fazın giriş durumunda DUT; bench'te DUT yoksa SKIP, kapı kapalıysa ERROR."),
        ("rules", "fixture", "`RuleEngine`", "`bench.rules`: `add`, `allow`, `suspended`, `expect_violation`."),
        ("@pytest.mark.phase(\"operational\")", "marker", "—", "Testin fazı ve giriş durumu."),
        ("@pytest.mark.rules(...) / allow(\"ad\")", "marker", "—", "Ek kural / kuralı uyarıya düşürme."),
        ])
module("CommTestCase, HardwareTestCase", "tests/base.py",
       "unittest testleri için ince taban: aynı ortak bench'i kullanır, pytest fixture'larıyla aynı işi yapar.",
       ["`setUp` bench'i reset eder; `self.comm`, `self.adapter`, `self.rules` (`bench.rules`), `self.dut` hazırdır, "
        "sınıf özelliği `phase` faz girişini kurar (`enter_phase`, temizlikte `leave_phase`; DUT yoksa SKIP). Kontrol metotları `checks` fonksiyonlarını çağırır, sonuç trace'e yazılır.",
        "Test sonunda periyodikler durur, `bench.end_test()`, `rules.finish()`: `error` ihlali `RuntimeError` (ERROR), "
        "`fail` ihlali `self.fail` (FAIL).",
        "`HardwareTestCase` `ASL_HARDWARE=1` değilse atlanır."],
       "`shared_bench`, `checks`, `trace`", "tests/",
       [("send(msg) / start(msg)", "mesaj", "—", "Gönderir (düşerse FAIL) / test sonunda durdurulan periyodik."),
        ("expect_new / expect_sent(msg, timeout)", "mesaj", "`int`", "Paket / gönderim bekler; yoksa FAIL."),
        ("expect_value(msg, condition, timeout, after, show)", "mesaj, `fn`", "değerler", "Koşulu sağlayan paket; gelenler mesajda."),
        ("send_and_expect(request, answer, condition, timeout, retries)", "istek, cevap, `fn`", "değerler", "Gönder ve cevabı bekle."),
        ("expect_no_value / expect_silence / expect_not_sent", "mesaj, süre", "—", "Süre boyunca olmaması gereken."),
        ("wait_value / find_value / values / mark", "mesaj, `fn`", "değer / liste / `int`", "Düşürmeyen yardımcılar."),
        ("own_comm(adapter) / replace(obj, ad, değer)", "—", "`Comm` / —", "Testin kendi Comm'u / geçici değiştirme."),
        ("device_sends(msg)", "mesaj", "—", "Simülasyonda cihaz göndermiş gibi."),
        ])
module("checks", "checks.py",
       "Test içindeki kontrollerin üç seviyesi; her biri sonucunu trace'e yazar.",
       ["**expect** (sert): koşul sağlanmazsa test o anda durur, FAIL. Konu olan davranış için.",
        "**verify / measure** (yumuşak): kaydedilir, test devam eder; sonda en az biri düştüyse FAIL. Birbirinden "
        "bağımsız çok alan kontrolü ve sayısal ölçüm (değer, limit, birim raporda görünür) için.",
        "**require** (ön koşul): `PreconditionError`, hüküm ERROR; raporda \"ön koşul\" olarak ayrı görünür.",
        "Mesaj bekleyen kontroller (`expect_value`, `send_and_expect`) aynı modüldedir; `CommTestCase` aynı adlarla çağırır."],
       "`trace`, `Comm`, `MessageHistory`", "testler, `CommTestCase`, `pytest_plugin` (test sonu değerlendirme)",
       [("expect(ok, text, expected=None, actual=None)", "`bool, str`", "—", "Sert kontrol."),
        ("verify(ok, text, expected=None, actual=None)", "`bool, str`", "`bool`", "Yumuşak kontrol."),
        ("measure(name, value, low=None, high=None, unit='')", "ad, değer, limitler", "`bool`", "Ölçüm ve limit."),
        ("require(ok, text)", "`bool, str`", "—", "Ön koşul; düşerse ERROR."),
        ("expect_value(comm, msg, condition, timeout, after, show)", "—", "değerler", "Paket koşulu."),
        ("send_and_expect(comm, request, answer, condition, timeout, retries)", "—", "değerler", "İstek / cevap."),
        ("results() / reset()", "—", "liste / —", "Testin yumuşak sonuçları (eklenti okur)."),
        ])
module("RuleEngine, Rule, Violation", "rules.py",
       "Test bir şey yaparken arka planda sürekli geçerli olması gereken koşullar (CANoe constraint / condition "
       "karşılığı). Test gövdesinde kod yazılmaz; ihlal testi o an kesmez, sonda sonuca yansır.",
       ["`RuleEngine` bench'in tek abonesidir (`object`, kendi thread'inde); olayları etkin kurallara dağıtır, ihlalleri "
        "`on_violation` dinleyicilerine (trace: `violation` kaydı) verir.",
        "Test başında `begin()` yalnızca bench varsayılanlarıyla başlar; test sonunda `finish()` her kuralın `finish()`'ini "
        "çağırır ve `RuleResult` döner (`failures`, `errors`). Mesaj kuralı bir nesne ya da sınıf alır (sınıfın bütün nesneleri).",
        "Kurallar dört yerden gelir: bench varsayılanı (`Bench.default_rules()`), modül (`pytestmark = pytest.mark.rules(...)`), "
        "test (`@pytest.mark.rules` ya da `rules.add`), koşula bağlı (`when(lambda: ...).then(kural)`).",
        "Önem: `fail` → FAIL, `error` → ERROR (ortam), `warn` → yalnızca raporda. `allow` kuralı `warn`'a düşürür; "
        "hangi testte hangi kuralın kapatıldığı raporda listelenir."],
       "`EventBus`, `trace`", "`Bench`, `pytest_plugin`, `CommTestCase`",
       [("Rule(name=None, severity=None)", "`str`, `fail|error|warn`", "nesne", "Kural tabanı; `events` dinlenen olaylar."),
        ("Rule.start()", "—", "—", "Test (ya da askıdan dönüş) başı: durumu unutur."),
        ("Rule.on_event(event)", "olay", "`str | None`", "İhlal varsa sebep."),
        ("Rule.finish()", "—", "`list[str]`", "Test sonu değerlendirmesi."),
        ("RuleEngine(bus=None, defaults=())", "`EventBus`, kurallar", "nesne", "Motor (bench kurar)."),
        ("begin()", "—", "—", "Test başı: yalnızca varsayılanlar."),
        ("add(*rules)", "kurallar", "—", "Bu testin kuralları."),
        ("allow(*names)", "kural adları", "—", "Bu testte yalnızca uyarı."),
        ("suspended(*names)", "kural adları", "context", "Blok içinde kural olay görmez."),
        ("expect_violation(name, count=None)", "`str, int`", "—", "İhlal beklenir; olmazsa FAIL."),
        ("violations(name=None)", "`str`", "`list[Violation]`", "Şimdiye kadarki ihlaller."),
        ("finish()", "—", "`RuleResult | None`", "Test sonu hükmü; test yoksa None."),
        ("on_violation", "—", "liste", "İhlal dinleyicileri (trace)."),
        ("RuleResult", "—", "veri", "`active, allowed, suspended, violations, failures, errors`."),
        ("Violation", "—", "veri", "`rule, severity, reason, host_time, message`."),
        ])
table(["Hazır kural", "Kontrol"], [
    ["Periodic(msg, period, tolerance=0.2)", "Paketler arası süre `period * (1 ± tolerance)`, sonda paketler durmamış; `from_definitions(proje)` RX `Timing`'lerinden kurar."],
    ["Received(msg, within)", "Testin başından `within` saniye içinde geldi."],
    ["NotReceived(msg, during=None)", "İlk `during` saniyede (None: test boyunca) gelmedi."],
    ["Sent / NotSent(msg)", "Gönderildi / gönderilmedi."],
    ["Counter(msg, field, step=1, wrap=...)", "Sayaç atlamadan artıyor."],
    ["Range(msg, field, lo, hi)", "Değer aralıkta."],
    ["InList / NotInList(msg, field, values)", "Değer izinli listede / yasak listede değil."],
    ["Integrity(channel=None)", "CRC, length, boy hatası yok."],
    ["NoUnknown(channel=None)", "Tanımsız paket yok."],
    ["LinkOk()", "`LinkError` / `RxOverflow` yok (severity `error`)."],
    ["Invariant / Forbid(msg, condition)", "`condition(değerler)` her pakette sağlansın / hiç sağlanmasın."],
    ["Custom(name, fn, events, severity)", "Projenin kuralı: `fn(event)` ihlal sebebi ya da None."],
    ["when(condition).then(rule)", "`condition()` doğruyken etkin; her açılışta kural yeniden başlar."],
], [6.2, 10.4], mono_first=True)
module("spec, Spec", "spec.py",
       "Testin kimliği ve gereksinim bilgisi, testin üzerinde (`@spec`). pytest'i bilmez.",
       ["Bilinmeyen alan `TypeError`. Biçim kuralları (açıklama kalıbı, gereksinim kimliği kalıbı) kütüphanede değil "
        "projededir: `spec.validators`.",
        "`history`'deki gereksinim revizyonu etki analizi için kullanılır: `--asl-requirements export.csv` verilirse "
        "revizyonu değişen gereksinimlere bağlı testler raporda listelenir.",
        "Faz spec'te değil marker'dadır; `preconditions` metin olarak rapora gider, uygulanması fixture'lardadır."],
       "—", "`pytest_plugin`, `report`",
       [("spec(id, title='', description='', requirements=(), level=None, technique=(), kinds=(), "
         "preconditions=(), postconditions=(), priority=None, suite='', version='', history=(), author='', "
         "notes='', extra=None)", "alanlar; enum ya da metin", "dekoratör", "Spec'i teste bağlar, `spec.validators`'ı çalıştırır."),
        ("spec.validators", "`fn(Spec) -> str | None`", "liste", "Projenin kontrolleri; hata metni `ValueError` olur."),
        ("spec_of(test)", "test fonksiyonu", "`Spec | None`", "Testin spec'i."),
        ("Spec.revisions()", "—", "`dict[str, str]`", "Gereksinim → testin izlediği revizyon (history'deki son)."),
        ("Spec.as_dict()", "—", "`dict`", "Rapora giden biçim."),
        ("Change(version, date, text, requirement='')", "metinler", "veri", "Sürüm kaydı; `\"EOS-104 rev B\"`."),
        ("parse_revision(text)", "`str`", "`(id, rev) | None`", "Revizyonu ayırır."),
        ("Level / Technique / Kind / Priority", "—", "enum", "LLR·SWI·HSI·SYS; EP, BVA, ...; NORMAL·ROBUSTNESS; HIGH·MEDIUM·LOW."),
        ])
module("trace", "trace.py",
       "Testin zaman çizelgesi: eylemler, kontroller, beklemeler, hatalar, adımlar; test kodu yazmadan.",
       ["Kaynaklar: `Comm.action_listeners` (send, start, stop, wait_*), olay yolu (`LinkError`, `RxOverflow`, "
        "`RxTimeout`, `RxRestored`, `InvalidReceived`, `DutStateChanged`), cihaz çağrıları, `checks`, kural ihlalleri.",
        "Periyodik gönderimin her paketi yazılmaz (CSV'de); yalnızca başlat / durdur. Aynı anda tek test kaydedilir.",
        "`with step(\"...\")` isteğe bağlı başlıktır; içindeki kayıtları gruplar, istisna olursa adımı düşmüş yazar."],
       "—", "`Bench` (bağlar), `checks`, `rules`, `Instrument`, `pytest_plugin`, `report`",
       [("begin(name) / end()", "`str`", "`Trace` / `list[dict]`", "Testin kaydını açar / kapatır."),
        ("step(title)", "`str`", "context", "Adım başlığı."),
        ("check(what, passed, detail='')", "`str, bool, str`", "—", "Kontrol kaydı."),
        ("note(text)", "`str`", "—", "Serbest not."),
        ("on_action(kind, msg, info) / on_event(event)", "—", "—", "Comm ve olay yolu bağlantıları."),
        ("on_violation(violation)", "`Violation`", "—", "Kural ihlali kaydı."),
        ])
module("RunReport", "report.py",
       "Koşunun raporu: `results/<koşu>/report.json` ve test başına klasör (`log.txt`, `trace.json`).",
       ["Rapor her testten sonra yeniden yazılır; yarıda kalan koşu da kayıtlıdır. İçerik: koşu özeti (bench, "
        "başlangıç, süre, PASS / FAIL / ERROR / SKIP sayıları), test başına sonuç, süre, spec, hata mesajı, trace, "
        "kurallar (`RuleResult`), `requirements` (gereksinim → testler, seviye, tür, teknik), `coverage` (gereksinim "
        "başına NORMAL / ROBUSTNESS sayısı), `suites`; revizyon verilmişse `impact` (revizyonu değişen gereksinimlerin testleri).",
        "Koşu boyu trafik `results/<koşu>/traffic.csv` (bench'in CommLogger'ı). JUnit isteğe bağlı: `--junitxml`."],
       "—", "`pytest_plugin`",
       [("RunReport(root, bench='', run_name=None, revisions=None)", "klasör, bench, `{id: rev}`", "nesne", "Koşu raporu."),
        ("read_revisions(path)", "CSV (id, revision)", "`dict[str, str]`", "Gereksinim dışa aktarımını okur."),
        ("test_folder(test_id)", "`str`", "`Path`", "Testin klasörü."),
        ("add_test(id, outcome, duration_s, spec, message, trace, folder, rules)", "—", "`dict`", "Test sonucunu ekler."),
        ("write()", "—", "`Path`", "report.json yazar."),
        ])

# ====================================================================== 5.x örnekler
h2("pytest ile kullanım örnekleri")
p("Örnekler örnek projenin mesajlarını kullanır: `request` / `comut` (istek ve cevap), `dut_status` (DUT'un "
  "heartbeat ve durum mesajı: `mode`, `pbit`, `bitCode`). Testler yalnızca fixture alır; bench, reset, trace ve rapor "
  "eklentinin işidir.")
p("**Kurulum.** Eklenti `pytest.ini`'de açılır; istasyon komut satırından değişir, testler değişmez.")
code('''# pytest.ini
[pytest]
addopts = -p asl_testing.pytest_plugin --bench=sim
asl_benches = benches.sim benches.lab1
asl_results = results
asl_phases = powerup operational malfunction

# koşturma
pytest                              # sim istasyonu
pytest --bench=lab1                 # gerçek UTS'li laboratuvar
pytest --phase=operational          # yalnızca bir faz
pytest -k EOS-104                   # bir gereksinimin testleri''')

p("**Sert kontrol (expect).** Konu olan davranış: sağlanmazsa test o anda FAIL olur.")
code('''from asl_testing import Direction
from asl_testing.checks import expect, expect_value
from projects.example_project.messages import comut, request

SRC, DEST = 0x0001, 0x0002

def test_request_answered(comm):
    req = request(SRC, DEST, 0x10, direction=Direction.TX)
    ans = comut(DEST, SRC, 0x20)
    req.request[0] = 41
    expect(comm.send(req), "istek gönderildi")
    expect_value(comm, ans, lambda a: a.comut[0] == 42, timeout=1.0)''')

p("**Yumuşak kontrol ve ölçüm (verify, measure).** Birbirinden bağımsız kontroller: test devam eder, sonda en az "
  "biri düştüyse FAIL. Ölçülen değer, limit ve birim raporda görünür.")
code('''from asl_testing.checks import measure, verify
from asl_testing.dut import State

@pytest.mark.phase("operational")
def test_status_fields(dut, psu):
    st = dut.messages()["status"].snapshot()
    verify(st.mode == 2, "mod OPERATIONAL", expected=2, actual=st.mode)
    verify(st.pbit == 1, "PBIT geçti", expected=1, actual=st.pbit)
    verify(st.bitCode == 0, "BIT kodu yok", expected=0, actual=st.bitCode)
    measure("akım", psu.measure_current(), low=0.2, high=1.5, unit="A")''')

p("**Ön koşul (require).** Testin konusu değil şartıdır: sağlanmazsa test ERROR olur ve raporda ön koşul olarak "
  "ayrı görünür. Aynı kontrol testin konusuysa `expect` kullanılır.")
code('''from asl_testing.checks import require

def test_ibit_after_mode_change(comm, dut):
    require(dut.state is State.OPERATIONAL, "DUT çalışır durumda")
    result = dut.run_ibit(timeout=5.0)
    expect(result.passed, "IBIT geçti", actual=result.code)''')

p("**Bench kuralları.** `default_rules()` her testte etkindir (sim ve lab1: `Integrity`, `NoUnknown`, `LinkOk`); "
  "testte kod yazılmaz. Test geçse bile CRC hatası gelirse FAIL, UTS bağlantısı koparsa ERROR olur.")
code('''class Lab1Bench(Bench):
    def default_rules(self):
        return [Integrity(), NoUnknown(), LinkOk(),
                *Periodic.from_definitions(ProjectBase)]''')

p("**Modül ve test kuralları.** `pytestmark` modüldeki her teste, marker tek teste kural ekler; `rules` fixture'ı "
  "gövdeden ekler.")
code('''from asl_testing.rules import Counter, Periodic, Range, when
from projects.example_project.messages import comut, dut_status

# bu dosyadaki her test
pytestmark = pytest.mark.rules(Periodic(dut_status, period=0.02))

@pytest.mark.rules(Counter(comut, "messageCounter"),
                   Range(comut, "comut[0]", 0, 100))
def test_counter_steps(comm):
    ...                  # sayaç atlarsa ya da değer aralık dışıysa FAIL

def test_ibit_keeps_period(comm, dut, rules):
    operational = lambda: dut.state is State.OPERATIONAL
    rules.add(when(operational).then(Periodic(dut_status, period=0.02)))
    dut.run_ibit()                         # IBIT sırasında periyot denetlenmez''')

p("**Hata enjeksiyonu: allow, suspended, expect_violation.** Kural adı sınıf adının küçük harfidir (`integrity`, "
  "`counter`). `allow` kuralı yalnızca uyarıya düşürür, `suspended` bir blokta kapatır, `expect_violation` ihlalin "
  "olmasını şart koşar (olmazsa FAIL). Hangi testte hangi kuralın kapatıldığı raporda listelenir.")
code('''# bu test CRC'yi bilerek bozuyor
@pytest.mark.allow("integrity")
def test_bad_crc_is_dropped(comm, adapter):
    adapter.inject(MyChannels.CONTROL, corrupt(comut(DEST, SRC, 0x20)))
    rx = comut(DEST, SRC, 0x20)
    expect(not comm.wait_new(rx, timeout=0.2), "bozuk paket mesaja yazılmadı")

def test_counter_reset_on_reboot(comm, dut, rules):
    rules.add(Counter(comut, "messageCounter"))
    with rules.suspended("counter"):       # açılışta sayaç sıfırlanır
        dut.power_cycle()
        dut.wait_state(State.OPERATIONAL)
    ...                                    # sayaç yine denetlenir

def test_crc_error_is_reported(comm, adapter, rules):
    rules.expect_violation("integrity", count=1)   # tam bir CRC hatası
    adapter.inject(MyChannels.CONTROL, corrupt(comut(DEST, SRC, 0x20)))''')

p("**Kimlik ve faz (@spec, phase).** `@spec` testin kimliğidir, koşuyu değiştirmez; `phase` koşum sırasını ve "
  "DUT'un başlangıç durumunu belirler.")
code('''from asl_testing.spec import Change, Kind, Level, Technique, spec

@spec(id="TC-EOS-104", title="NFOV komutu sonrası görüş alanı",
      description="This test case verifies that; NFOV komutu alındığında "
                  "EOS 200 ms içinde NARROW bildirir.",
      requirements=["EOS-104"], level=Level.HSI,
      technique=[Technique.EP, Technique.TIMING],
      kinds=[Kind.NORMAL], suite="EOS.FieldOfView", version="1.1",
      history=[Change("1.0", "2026-10-02", "İlk sürüm"),
               Change("1.1", "2026-11-15", "Süre 300 → 200 ms",
                      requirement="EOS-104 rev B")])
@pytest.mark.phase("operational")          # dut fixture: ensure(OPERATIONAL)
def test_nfov_command(comm, dut):
    with step("NFOV gönder"):
        comm.send(fov_cmd(SRC, DEST, 0x30, direction=Direction.TX, fov=NFOV))
    with step("cevabı bekle"):
        ans = fov_status(DEST, SRC, 0x31)
        expect_value(comm, ans, lambda s: s.fov == NARROW, timeout=0.2)

@pytest.mark.phase("powerup")              # DUT kapalı başlar, test açar
def test_boot_time(dut):
    dut.power_on()
    dut.wait_state(State.OPERATIONAL, timeout=5.0)
    boot = dut.boot.as_dict()
    measure("açılış süresi", boot["operational"], high=3.0, unit="s")''')

p("**unittest ile aynısı.** `CommTestCase` aynı bench'i, kuralları ve kontrolleri kullanır; faz sınıf özelliğidir.")
code('''class StatusTests(CommTestCase):
    phase = "operational"

    def test_status_fields(self):
        self.rules.add(Counter(comut, "messageCounter"))
        st = self.dut.messages()["status"].snapshot()
        verify(st.mode == 2, "mod OPERATIONAL")
        self.expect_value(comut(DEST, SRC, 0x20), lambda a: a.comut[0] >= 0)''')
p("Koşudan sonra `results/<koşu>/report.json` her test için hükmü, spec'i, kontrolleri (trace), kural sonucunu ve "
  "gereksinim tablosunu içerir; `traffic.csv` koşunun bütün trafiğidir.", color=MUTED, size=10)

# ====================================================================== 6
h1("6. Proje tanımları")
p("Projeye ve istasyona özel her şey çerçevenin dışındadır. Çerçeve değişmeden yeni bir proje ya da istasyon eklenir.")
table(["Dosya", "İçerik", "Kullanan"], [
    ["`projects/<proje>/header.py`", "Proje sınıfı (`ProjectBase`: header alanları, varsayılan kanal) ve aileler (`_signature`)", "mesajlar"],
    ["`projects/<proje>/types.py`", "Proje özel tipleri: `Length16`, `Counter8`, `CRC16` ...", "mesajlar"],
    ["`projects/<proje>/settings.py`", "`ENDIAN`: projenin bayt sırası", "header, types"],
    ["`projects/<proje>/channels.py`", "`ChannelSet` alt sınıfı (`MyChannels`)", "mesajlar, bench, uts_config"],
    ["`projects/<proje>/framing.py`", "Envelope / splitter (ör. `EthHeader`, `offset = 8`)", "channels"],
    ["`projects/<proje>/messages.py`", "Mesaj sınıfları (alanlar, timing, yön)", "testler, Dut"],
    ["`projects/<proje>/dut.py`", "`Dut` alt sınıfı: `messages`, `read_state`, `read_bit`, `request_ibit`", "bench"],
    ["`projects/<proje>/sim_device.py`", "`SimDevice`: simülasyonda açılan, PBIT yapan, IBIT'e cevap veren cihaz", "`benches/sim.py`"],
    ["`benches/sim.py`", "`SimBench`: `FakeUtsAdapter` + `SimDevice`; `power(on)` simüle cihazı açar", "pytest `--bench=sim`"],
    ["`benches/lab1.py`", "`Lab1Bench`: `RealUtsAdapter` + lab `ApiWrapper`, PSU", "pytest `--bench=lab1`"],
    ["`uts_config.py`", "`CONFIGS` (her istasyonda aynı) + `STATIONS` (adres ve kanal farkları); `configs(istasyon)`", "bench → `UtsAdapter(configs=)`"],
    ["`pytest.ini`", "Eklenti, varsayılan bench, `asl_benches`, `asl_results`, `asl_phases`", "pytest"],
], [4.6, 8.0, 4.0])
code('''class Lab1Bench(Bench):
    name = "lab1"
    projects = [ProjectBase]
    def adapters(self):
        return {"uts": RealUtsAdapter(self.make_wrapper(), channels=MyChannels,
                                      configs=uts_config.configs(self.name))}
    def instruments(self):
        return {"psu": PowerSupply("TCPIP::192.168.1.20::INSTR")}
    def create_dut(self):
        return EosDut(self)
    def power(self, on):
        self.psu.on() if on else self.psu.off()
    def default_rules(self):
        return [Integrity(), NoUnknown(), LinkOk(), *Periodic.from_definitions(ProjectBase)]''')

# ====================================================================== 7
h1("7. Genişletme noktaları")
p("Altyapıya yeni bir parça eklemek için değişen tek yer aşağıdadır; diğer modüller dokunulmadan kalır.")
table(["Eklenecek", "Nereye", "Sözleşme"], [
    ["Yeni hat sistemi (seri / Moxa, doğrudan Ethernet, CAN)", "`adapter/<ad>/`", "`Adapter`: `send`, `receive`, `reads`, `open(sink)`, `close`"],
    ["UTS'e yeni protokol", "`adapter/uts/protocols.py`", "`Protocol` alt sınıfı: `path`, `encode`, `decode`, config sınıfı"],
    ["Yeni kanal tipi", "`channel/channel.py`", "`Channel` alt sınıfı (`protocol`)"],
    ["Yeni çerçeve biçimi", "`projects/<proje>/framing.py`", "`Envelope` / `Splitter`"],
    ["Yeni proje", "`projects/<proje>/`", "Proje sınıfı, aileler, kanallar, mesajlar"],
    ["Yeni servis (kayıt, izleme, simülasyon)", "`services/`", "Olay yoluna abone; `bench.service(...)`"],
    ["Yeni cihaz", "`instrument.py` ya da projede", "`Instrument` alt sınıfı"],
    ["Yeni istasyon", "`benches/<istasyon>.py`", "`Bench` alt sınıfı: `adapters`, `instruments`, `dut`, `default_rules`"],
    ["Yeni kural", "`rules.py` ya da projede", "`Rule`: `events`, `on_event`, `finish`"],
    ["Proje spec kuralları", "projede", "`spec.validators`"],
], [5.2, 4.6, 6.8])

doc.save(OUT)
print("ok", OUT)
