"""The Word document: test procedure without a run, test report with one. Needs python-docx (pip install asl_testing[report]).

1 the list of test cases, 2 a section per test case (identity, precondition, table of steps: action, expected, actual,
result; empty cells in a procedure, to be filled in by hand), 3 requirement -> test cases.
"""

__author__ = "İsmail Baysal"

from datetime import datetime
from pathlib import Path

from asl_testing.report.match import FAIL, PASS, CaseResult

COLORS = {PASS: "1B7F4B", FAIL: "B3261E"}


def write(path, results: list[CaseResult], run: dict = None, title: str = "") -> Path:
    try:
        import docx
        from docx.enum.section import WD_ORIENT
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Cm, Pt, RGBColor
    except ImportError:
        raise RuntimeError("the Word document needs python-docx: pip install python-docx") from None

    doc = docx.Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Cm(29.7), Cm(21.0)
    section.left_margin = section.right_margin = Cm(1.8)
    section.top_margin = section.bottom_margin = Cm(1.6)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)
    doc.styles["Normal"].paragraph_format.space_after = Pt(3)

    def fill(cell, text, bold=False, color=None):
        cell.text = ""
        for i, line in enumerate(str(text).split("\n")):
            p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            part = p.add_run(line)
            part.bold, part.font.size = bold, Pt(9)
            if color:
                part.font.color.rgb = RGBColor.from_string(color)

    def shade(cell, color):
        mark = OxmlElement("w:shd")
        mark.set(qn("w:val"), "clear")
        mark.set(qn("w:fill"), color)
        cell._tc.get_or_add_tcPr().append(mark)

    def table(header, rows, widths):
        t = doc.add_table(rows=1, cols=len(header))
        t.style, t.autofit = "Table Grid", False
        repeat = OxmlElement("w:tblHeader")
        t.rows[0]._tr.get_or_add_trPr().append(repeat)
        for cell, text in zip(t.rows[0].cells, header):
            fill(cell, text, bold=True)
            shade(cell, "E4E8EE")
        for row in rows:
            line = t.add_row()
            line._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for cell, text in zip(line.cells, row):
                fill(cell, text, bold=text in COLORS, color=COLORS.get(text) if isinstance(text, str) else None)
        for column, width in zip(t.columns, widths):
            column.width = Cm(width)
        for line in t.rows:
            for cell, width in zip(line.cells, widths):
                cell.width = Cm(width)
        doc.add_paragraph()

    name = title or ("Test Raporu" if run else "Test Prosedürü")
    doc.core_properties.title, doc.core_properties.author = name, ""
    doc.add_heading(name, 0)
    if run:
        counts = [f"{sum(r.result == x for r in results)} {x}" for x in (PASS, FAIL, "NOT RUN")]
        doc.add_paragraph(f"Koşu: {run.get('folder', '')}   İstasyon: {run.get('station', '')}   "
                          f"Tarih: {datetime.fromtimestamp(run['started']):%d.%m.%Y %H:%M}   Sonuç: {', '.join(counts)}")
    else:
        doc.add_paragraph(f"{len(results)} test durumu. Test dosyalarından üretildi: {datetime.now():%d.%m.%Y}")

    doc.add_heading("1 Test durumu listesi", 1)
    table(["Kimlik", "Açıklama", "Gereksinimler", "Tür", "Sonuç"],
          [[r.case.tc_id, r.case.description or r.case.name, "\n".join(r.case.requirements), r.case.type,
            r.result if run else ""] for r in results], [5.5, 11.6, 4, 2.5, 2.5])

    doc.add_heading("2 Test adımları", 1)
    for r in results:
        c = r.case
        doc.add_heading(c.tc_id, 2)
        facts = [("Açıklama", c.description), ("Gereksinimler", ", ".join(c.requirements)),
                 ("Ön koşul", ", ".join(c.precondition)), ("Parametreler", c.params), ("Test dosyası", f"{c.file}::{c.name}")]
        if run:
            facts += [("Sonuç", r.result), ("Not", r.comment)]
        for label, text in facts:
            if text:
                p = doc.add_paragraph()
                p.paragraph_format.space_after, p.paragraph_format.keep_with_next = Pt(1), True
                p.add_run(f"{label}: ").bold = True
                value = p.add_run(text)
                if label == "Sonuç" and text in COLORS:
                    value.bold, value.font.color.rgb = True, RGBColor.from_string(COLORS[text])
        rows = [[s.step.id, s.step.title, "\n".join(s.step.expected), "\n".join(s.actual), s.result if run else ""]
                for s in r.steps]
        if c.always:
            rows.append(["R", "Test boyunca", "\n".join(c.always), "\n".join(r.broken), r.always if run else ""])
        table(["Adım", "İşlem", "Beklenen sonuç", "Gerçekleşen", "Sonuç"], rows, [1.4, 8, 7.2, 7.2, 2.3])

    doc.add_heading("3 İzlenebilirlik", 1)
    reqs: dict = {}
    for r in results:
        for req in r.case.requirements:
            reqs.setdefault(req, []).append(r)
    table(["Gereksinim", "Test durumları", "Sonuç"],
          [[q, "\n".join(r.case.tc_id for r in rs), "\n".join(r.result for r in rs) if run else ""]
           for q, rs in sorted(reqs.items())], [6, 15, 5.1])
    path = Path(path)
    doc.save(path)
    return path
