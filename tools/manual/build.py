"""Builds the two user manuals: docs/kilavuz/arayuz_kilavuzu.html (asl-ui) and docs/kilavuz/kod_kilavuzu.html (code).

    python tools/manual/build.py

Each manual is one HTML file that opens without a network: the text comes from arayuz.md / kod.md, the look and the
search from template.html, the pictures (img/*.webp) are written into the page. Standard library only.

The text is markdown with a few lines of its own:
    @@ id | Tab title | one line about the tab      a new tab
    ## Title                                        a section of the tab (listed on the left)
    :: signature :: purpose                         an item: signature and what it is for
    ::: ornek Title  ...  :::                       an example that opens and closes
    ::: not  ...  :::    ::: dikkat  ...  :::       a note / a warning
    ```python run                                   a test file: tests/test_manual.py runs it on stations/sim.toml
"""

__author__ = "İsmail Baysal"

import base64
import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "docs" / "kilavuz"
MANUALS = {"arayuz": "arayuz_kilavuzu.html", "kod": "kod_kilavuzu.html"}

FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
PY_WORDS = ("False None True and as assert async await break class continue def del elif else except finally for from "
            "global if import in is lambda nonlocal not or pass raise return try while with yield").split()
PY = re.compile(r"(?P<c>#[^\n]*)|(?P<s>[rbf]?\"\"\".*?\"\"\"|[rbf]?\"(?:\\.|[^\"\\\n])*\"|[rbf]?'(?:\\.|[^'\\\n])*')"
                r"|(?P<d>@[\w.]+)|(?P<n>\b(?:0x[0-9A-Fa-f]+|\d+(?:\.\d+)?)\b)|(?P<k>\b(?:" + "|".join(PY_WORDS) + r")\b)",
                re.S)
TOML = re.compile(r"(?P<c>#[^\n]*)|(?P<k>^\[[^\n#]*?\])|(?P<s>\"[^\"\n]*\")|(?P<n>\b\d+(?:\.\d+)?\b|\btrue\b|\bfalse\b)", re.M)
SHELL = re.compile(r"(?P<c>(?:^|(?<=\s))#[^\n]*)", re.M)
LANGS = {"python": PY, "toml": TOML, "bash": SHELL}
BOXES = {"ornek": "Örnek", "not": "Not", "dikkat": "Dikkat"}


def slug(text: str) -> str:
    text = re.sub(r"[`*]", "", text).replace("İ", "i").lower().translate(FOLD)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def highlight(code: str, lang: str) -> str:
    pattern, out, at = LANGS.get(lang), [], 0
    if pattern is None:
        return html.escape(code, quote=False)
    for m in pattern.finditer(code):
        out += [html.escape(code[at:m.start()], quote=False),
                f'<i class="{m.lastgroup}">{html.escape(m.group(), quote=False)}</i>']
        at = m.end()
    return "".join(out) + html.escape(code[at:], quote=False)


def inline(text: str) -> str:
    """`code`, **bold**, [text](link); everything else is escaped."""
    out = []
    for part in re.split(r"(`[^`]+`)", text):
        if part.startswith("`") and len(part) > 2:
            out.append(f"<code>{html.escape(part[1:-1], quote=False)}</code>")
            continue
        part = html.escape(part, quote=False)
        part = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", part)
        out.append(part)
    text = "".join(out)
    return re.sub(r"\[([^\]]+)\]\((#[^)\s]+)\)", r'<a href="\2">\1</a>', text)


def picture(alt: str, name: str) -> str:
    data = base64.b64encode((HERE / "img" / name).read_bytes()).decode()
    alt = html.escape(alt)
    return (f'<figure><button class="shot" aria-label="Büyüt: {alt}"><img alt="{alt}" '
            f'src="data:image/webp;base64,{data}"></button><figcaption>{alt}</figcaption></figure>')


def cells(line: str) -> list[str]:
    return [c.strip().replace("\0", "|") for c in line.strip().strip("|").replace(r"\|", "\0").split("|")]


def blocks(lines: list[str], where: str) -> str:
    """The HTML of some lines (no tab or section titles in them)."""
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            lang = (line[3:].split() or [""])[0]
            end = lines.index("```", i + 1)
            code = "\n".join(lines[i + 1:end])
            out.append(f'<div class="code"><button class="copy">Kopyala</button>'
                       f'<pre tabindex="0"><code>{highlight(code, lang)}</code></pre></div>')
            i = end + 1
        elif line.startswith("::: "):
            kind, _, title = line[4:].partition(" ")
            if kind not in BOXES:
                raise ValueError(f"{where}: unknown box {line!r}")
            end = lines.index(":::", i + 1)
            body = blocks(lines[i + 1:end], where)
            if kind == "ornek":
                out.append(f'<details class="ornek"><summary><span class="tag">Örnek</span> '
                           f'<span>{inline(title)}</span></summary><div class="in">{body}</div></details>')
            else:
                out.append(f'<div class="box {kind}"><b class="tag">{BOXES[kind]}</b>{body}</div>')
            i = end + 1
        elif line.startswith(":: "):
            rows = []
            while i < len(lines) and lines[i].startswith(":: "):
                sign, _, text = lines[i][3:].partition(" :: ")
                rows.append(f"<div class=\"api\"><dt><code>{highlight(sign.strip(), 'python')}</code></dt>"
                            f"<dd>{inline(text.strip())}</dd></div>")
                i += 1
            out.append(f"<dl>{''.join(rows)}</dl>")
        elif line.startswith("### "):
            out.append(f"<h3>{inline(line[4:])}</h3>")
            i += 1
        elif line.startswith("!["):
            m = re.fullmatch(r"!\[(.+)\]\((.+)\)", line.strip())
            out.append(picture(*m.groups()))
            i += 1
        elif line.startswith("|"):
            table = []
            while i < len(lines) and lines[i].startswith("|"):
                table.append(cells(lines[i]))
                i += 1
            head = "".join(f"<th>{inline(c)}</th>" for c in table[0])
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>" for row in table[2:])
            out.append(f'<div class="wide"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
        elif re.match(r"(- |\d+\. )", line):
            tag = "ul" if line.startswith("- ") else "ol"
            items: list[str] = []
            while i < len(lines) and lines[i].strip():
                m = re.match(r"(?:- |\d+\. )(.*)", lines[i])
                if m:
                    items.append(m.group(1))
                elif lines[i].startswith("  "):
                    items[-1] += " " + lines[i].strip()
                else:
                    break
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(t)}</li>" for t in items) + f"</{tag}>")
        else:
            text = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"(```|::|\||!\[|- |\d+\. |#)", lines[i]):
                text.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(text))}</p>")
    return "\n".join(out)


def parse(source: str) -> tuple[str, str, list[dict]]:
    """(title, subtitle, tabs); a tab: id, title, lead, sections [(id, title, html)]."""
    lines = source.splitlines()
    title, subtitle = lines[0][2:].strip(), lines[1][2:].strip()
    tabs: list[dict] = []
    body: list[str] = []
    name, fenced = "", False

    def close() -> None:
        if name:
            tabs[-1]["sections"].append((slug(name), name, blocks(body, f"{tabs[-1]['id']}/{name}")))

    for line in lines[2:]:
        if line.startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith("@@ "):
            close()
            tab_id, tab_title, lead = (p.strip() for p in line[3:].split("|", 2))
            tabs.append({"id": tab_id, "title": tab_title, "lead": lead, "sections": []})
            name, body = "", []
        elif not fenced and line.startswith("## "):
            close()
            name, body = line[3:].strip(), []
        else:
            body.append(line)
    close()
    return title, subtitle, tabs


def render(name: str) -> str:
    title, subtitle, tabs = parse((HERE / f"{name}.md").read_text(encoding="utf-8"))
    buttons, panes = [], []
    for n, tab in enumerate(tabs):
        first = " on" if n == 0 else ""
        buttons.append(f'<button role="tab" id="tab-{tab["id"]}" aria-controls="{tab["id"]}" data-tab="{tab["id"]}" '
                       f'aria-selected="{"true" if n == 0 else "false"}">{html.escape(tab["title"])}</button>')
        links = "".join(f'<a href="#{tab["id"]}/{sid}">{inline(text)}</a>' for sid, text, _ in tab["sections"])
        sections = "".join(f'<section id="{tab["id"]}/{sid}"><h2>{inline(text)}</h2>\n{body}</section>\n'
                           for sid, text, body in tab["sections"])
        panes.append(f'<div class="pane{first}" role="tabpanel" id="{tab["id"]}" aria-labelledby="tab-{tab["id"]}">'
                     f'<nav class="side" aria-label="Bölümler">{links}</nav><div class="text"><header class="lead">'
                     f'<h1>{html.escape(tab["title"])}</h1><p>{inline(tab["lead"])}</p></header>{sections}'
                     f'<div class="turn"></div></div></div>')
    page = (HERE / "template.html").read_text(encoding="utf-8")
    for key, value in {"TITLE": html.escape(title), "SUBTITLE": html.escape(subtitle),
                       "TABS": "".join(buttons), "PANES": "\n".join(panes)}.items():
        page = page.replace("{{" + key + "}}", value)
    return page


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, target in MANUALS.items():
        page = render(name)
        (OUT / target).write_text(page, encoding="utf-8", newline="\n")
        print(f"{OUT / target}: {len(page.encode()) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
