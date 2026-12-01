"""Renderers of the report model: self-contained HTML (inline SVG figures), PDF (WeasyPrint from the same HTML,
print layout) and DOCX (python-docx, PNG figures at 300 dpi)."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

from . import i18n as L
from .model import Doc

CSS = """
:root { --text:#191919; --text2:#5c5c5c; --rule:#d9d9d9; --accent:#1b64be; --band:#f4f6f9; }
* { box-sizing: border-box; }
body { margin: 0; background: #fff; color: var(--text); font: 15px/1.55 "DejaVu Sans", "Segoe UI", Arial, sans-serif; }
main { max-width: 980px; margin: 0 auto; padding: 24px 16px 64px; }
header h1 { font-size: 1.6rem; margin: 0 0 4px; }
header .sub { font-size: 1.05rem; color: var(--text2); margin: 0 0 6px; }
header .gen { font-size: .8rem; color: var(--text2); }
nav.toc { background: var(--band); padding: 10px 16px; border-radius: 6px; margin: 18px 0 8px; font-size: .9rem; }
nav.toc ol { margin: 4px 0; padding-left: 20px; columns: 2; }
h1.sec { font-size: 1.3rem; border-bottom: 1px solid var(--rule); padding-bottom: 4px; margin-top: 2.1em; }
h2 { font-size: 1.08rem; margin-top: 1.5em; }
p.note { font-size: .85rem; color: var(--text2); }
figure { margin: 1.2em 0; }
figure .img svg, figure .img img { max-width: 100%; height: auto; }
figcaption, caption { font-size: .88rem; color: var(--text); text-align: left; margin: 6px 0; }
figcaption b, caption b { color: var(--text); }
details { font-size: .82rem; margin-top: 4px; }
details summary { cursor: pointer; color: var(--accent); }
.tw { overflow-x: auto; margin: 1em 0; }
table { border-collapse: collapse; width: 100%; font-size: .82rem; }
th, td { padding: 4px 8px; border-bottom: 1px solid var(--rule); text-align: left; vertical-align: top; }
th { background: var(--band); font-weight: 600; }
td.num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.tnote { font-size: .78rem; color: var(--text2); margin-top: 3px; }
a { color: var(--accent); }
ul.refs li { font-size: .85rem; }
@media (max-width: 640px) { nav.toc ol { columns: 1; } body { font-size: 14px; } }
"""

PRINT_CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm;
        @bottom-right { content: counter(page) " / " counter(pages); font-size: 8pt; color: #666; } }
body { font-size: 9.5pt; }
main { max-width: none; padding: 0; }
nav.toc ol { columns: 2; }
details { display: none; }
h1.sec { break-after: avoid; page-break-after: avoid; }
h2 { break-after: avoid; }
figure, .tw { break-inside: avoid; }
table { font-size: 7.6pt; }
tr { break-inside: avoid; }
a { color: #191919; text-decoration: none; }
"""


def _cell(v: Any) -> str:
    if isinstance(v, dict):
        return f'<a href="{html.escape(v["href"])}">{html.escape(str(v["text"]))}</a>'
    return html.escape("" if v is None else str(v))


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _table_html(cols: list[str], rows: list[list[Any]], caption: str = "") -> str:
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f'<td class="num">{_cell(v)}</td>' if _is_num(v) else f"<td>{_cell(v)}</td>"
                                    for v in r) + "</tr>" for r in rows)
    cap = f"<caption>{caption}</caption>" if caption else ""
    return f'<div class="tw"><table>{cap}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _svg_inline(path: str) -> str:
    s = Path(path).read_text(encoding="utf-8")
    s = re.sub(r"<\?xml[^>]*>\s*", "", s)
    s = re.sub(r"<!DOCTYPE[^>]*>\s*", "", s)
    return s


def to_html(doc: Doc, *, for_pdf: bool = False) -> str:
    lang = doc.lang
    m = doc.meta
    parts = []
    toc = [b for b in doc.blocks if b["type"] == "h" and b["level"] == 1]
    for b in doc.blocks:
        t = b["type"]
        if t == "h":
            tag = "h1" if b["level"] == 1 else "h2"
            cls = ' class="sec"' if b["level"] == 1 else ""
            parts.append(f'<{tag}{cls} id="{b["id"]}">{html.escape(b["text"])}</{tag}>')
        elif t == "p":
            cls = f' class="{b["class"]}"' if b.get("class") else ""
            parts.append(f"<p{cls}>{html.escape(b['text'])}</p>")
        elif t == "ul":
            cls = ' class="refs"' if any(x.startswith(("Aria M", "Benjamini Y")) for x in b["items"]) else ""
            parts.append(f"<ul{cls}>" + "".join(f"<li>{html.escape(x)}</li>" for x in b["items"]) + "</ul>")
        elif t == "table":
            cap = f"<b>{html.escape(b['label'])}.</b> {html.escape(b['caption'])}"
            parts.append(_table_html(b["cols"], b["rows"], cap))
            if b.get("note"):
                parts.append(f'<p class="tnote">{html.escape(b["note"])}</p>')
        elif t == "figure":
            img = _svg_inline(b["svg"])
            cap = f"<b>{html.escape(b['label'])}.</b> {html.escape(b['caption'])}"
            data = ""
            if b.get("data") and not for_pdf:
                data = (f"<details><summary>{html.escape(L.ui(lang, 'data_table'))}</summary>"
                        f"{_table_html(b['data']['cols'], b['data']['rows'])}</details>")
            parts.append(f'<figure><div class="img" role="img" aria-label="{html.escape(b["caption"])}">{img}</div>'
                         f"<figcaption>{cap}</figcaption>{data}</figure>")
    nav = (f'<nav class="toc"><b>{html.escape(L.ui(lang, "toc"))}</b><ol>'
           + "".join(f'<li><a href="#{b["id"]}">{html.escape(b["text"])}</a></li>' for b in toc) + "</ol></nav>")
    gen = m.get("gen") or L.ui(lang, "generated", date=m.get("created", ""), version=m.get("version", ""),
                                snapshot=m.get("snapshot"), n=L.num(m.get("N"), lang, 0), sha=m.get("sha") or "—")
    title = m.get("title") or L.ui(lang, "title")
    subtitle = m.get("subtitle") or L.ui(lang, "subtitle", topic=m.get("topic", ""))
    css = CSS + (PRINT_CSS if for_pdf else "")
    return (f'<!doctype html>\n<html lang="{ {"pt": "pt-BR", "en": "en", "es": "es"}[lang] }"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html.escape(title)} — {html.escape(m.get('topic', ''))}</title><style>{css}</style></head><body><main>"
            f"<header><h1>{html.escape(title)}</h1><p class=\"sub\">{html.escape(subtitle)}"
            f"</p><p class=\"gen\">{html.escape(gen)}</p></header>{nav}{''.join(parts)}</main></body></html>\n")


def to_pdf(doc: Doc, out: Path) -> Path:
    from weasyprint import HTML

    HTML(string=to_html(doc, for_pdf=True), base_url=str(out.parent)).write_pdf(out)
    return out


# --------------------------------------------------------------------------- DOCX
def _hyperlink(paragraph: Any, url: str, text: str) -> None:
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    r_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    col = OxmlElement("w:color")
    col.set(qn("w:val"), "1B64BE")
    rpr.append(col)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    link.append(run)
    paragraph._p.append(link)


def to_docx(doc: Doc, out: Path) -> Path:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    lang, m = doc.lang, doc.meta
    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2)
    st = d.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10)
    d.add_heading(m.get("title") or L.ui(lang, "title"), 0)
    d.add_paragraph(m.get("subtitle") or L.ui(lang, "subtitle", topic=m.get("topic", "")))
    g = d.add_paragraph(m.get("gen") or L.ui(lang, "generated", date=m.get("created", ""), version=m.get("version", ""),
                                             snapshot=m.get("snapshot"), n=L.num(m.get("N"), lang, 0),
                                             sha=m.get("sha") or "—"))
    for r in g.runs:
        r.font.size = Pt(8)
        r.font.color.rgb = RGBColor(0x5C, 0x5C, 0x5C)

    def caption(label: str, text: str) -> None:
        p = d.add_paragraph()
        r = p.add_run(f"{label}. ")
        r.bold = True
        r.font.size = Pt(9)
        r2 = p.add_run(text)
        r2.font.size = Pt(9)

    for b in doc.blocks:
        t = b["type"]
        if t == "h":
            d.add_heading(b["text"], 1 if b["level"] == 1 else 2)
        elif t == "p":
            p = d.add_paragraph(b["text"])
            if b.get("class") == "note":
                for r in p.runs:
                    r.font.size = Pt(8.5)
                    r.font.color.rgb = RGBColor(0x5C, 0x5C, 0x5C)
        elif t == "ul":
            for x in b["items"]:
                d.add_paragraph(x, style="List Bullet")
        elif t == "table":
            caption(b["label"], b["caption"])
            tab = d.add_table(rows=1, cols=len(b["cols"]))
            tab.style = "Light Grid Accent 1"
            for c, name in zip(tab.rows[0].cells, b["cols"], strict=True):
                c.text = name
            for row in b["rows"]:
                cells = tab.add_row().cells
                for c, v in zip(cells, row, strict=True):
                    if isinstance(v, dict):
                        _hyperlink(c.paragraphs[0], v["href"], str(v["text"]))
                    else:
                        c.text = "" if v is None else str(v)
                        if _is_num(v):
                            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            for row in tab.rows:
                for c in row.cells:
                    for p in c.paragraphs:
                        for r in p.runs:
                            r.font.size = Pt(7.5)
            if b.get("note"):
                n = d.add_paragraph(b["note"])
                for r in n.runs:
                    r.font.size = Pt(8)
        elif t == "figure":
            d.add_picture(b["png"], width=Cm(16.5))
            caption(b["label"], b["caption"])
    d.core_properties.title = f"{m.get('title') or L.ui(lang, 'title')} — {m.get('topic', '')}"
    d.core_properties.author = "veterinary-clinical-trials"
    d.save(out)
    return out
