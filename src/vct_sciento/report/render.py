"""Renderers of the report model: self-contained HTML (inline SVG figures), PDF (WeasyPrint from the same HTML,
print layout; ReportLab when WeasyPrint's system libraries are missing, e.g. on Windows) and DOCX (python-docx, PNG figures at 300 dpi)."""

from __future__ import annotations

import html
import os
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
    """PDF with WeasyPrint (needs Pango, usually absent on Windows)."""
    from weasyprint import HTML

    HTML(string=to_html(doc, for_pdf=True), base_url=str(out.parent)).write_pdf(out)
    return out


def make_pdf(doc: Doc, out: Path) -> tuple[Path, str, str]:
    """PDF with the best engine available: WeasyPrint, else ReportLab (pure Python, works on Windows).
    VCT_PDF_ENGINE=reportlab|weasyprint forces one. Returns (path, engine, why the fallback was used)."""
    engine = os.environ.get("VCT_PDF_ENGINE", "").strip().lower()
    why = ""
    if engine != "reportlab":
        try:
            return to_pdf(doc, out), "weasyprint", ""
        except (ImportError, OSError) as exc:
            if engine == "weasyprint":
                raise
            why = f"{type(exc).__name__}: {str(exc).splitlines()[0][:160]}" if str(exc) else type(exc).__name__
    return to_pdf_reportlab(doc, out), "reportlab", why


# --------------------------------------------------------------------------- PDF (ReportLab)
def _rl_fonts() -> tuple[str, str]:
    """DejaVu Sans from matplotlib's data (same font on every OS, covers κ, ≥, ×, accents)."""
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "VctSans" in pdfmetrics.getRegisteredFontNames():
        return "VctSans", "VctSans-Bold"
    try:
        import matplotlib

        ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        faces = {"VctSans": "DejaVuSans.ttf", "VctSans-Bold": "DejaVuSans-Bold.ttf",
                 "VctSans-Italic": "DejaVuSans-Oblique.ttf", "VctSans-BoldItalic": "DejaVuSans-BoldOblique.ttf"}
        for name, file in faces.items():
            pdfmetrics.registerFont(TTFont(name, str(ttf / file)))
        addMapping("VctSans", 0, 0, "VctSans")
        addMapping("VctSans", 1, 0, "VctSans-Bold")
        addMapping("VctSans", 0, 1, "VctSans-Italic")
        addMapping("VctSans", 1, 1, "VctSans-BoldItalic")
        return "VctSans", "VctSans-Bold"
    except Exception:  # noqa: BLE001 - fall back to the built-in font (Latin-1 only)
        return "Helvetica", "Helvetica-Bold"


def _x(s: Any) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def to_pdf_reportlab(doc: Doc, out: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (
        Image,
        KeepTogether,
        ListFlowable,
        ListItem,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    font, bold = _rl_fonts()
    lang, m = doc.lang, doc.meta
    text, text2, rule, band = (colors.HexColor(c) for c in ("#191919", "#5c5c5c", "#d9d9d9", "#f4f6f9"))
    base = ParagraphStyle("base", fontName=font, fontSize=9.5, leading=13.5, textColor=text, spaceAfter=5)
    st = {
        "title": ParagraphStyle("title", base, fontName=bold, fontSize=18, leading=22, spaceAfter=4),
        "sub": ParagraphStyle("sub", base, fontSize=11.5, leading=15, textColor=text2, spaceAfter=3),
        "gen": ParagraphStyle("gen", base, fontSize=7.5, leading=10, textColor=text2, spaceAfter=8),
        "h1": ParagraphStyle("h1", base, fontName=bold, fontSize=13.5, leading=17, spaceBefore=14, spaceAfter=6),
        "h2": ParagraphStyle("h2", base, fontName=bold, fontSize=11, leading=14, spaceBefore=10, spaceAfter=4),
        "p": base,
        "note": ParagraphStyle("note", base, fontSize=8.2, leading=11, textColor=text2),
        "li": ParagraphStyle("li", base, spaceAfter=2),
        "cap": ParagraphStyle("cap", base, fontSize=8.5, leading=11.5, spaceBefore=3, spaceAfter=4),
        "tnote": ParagraphStyle("tnote", base, fontSize=7.4, leading=9.5, textColor=text2, spaceAfter=8),
        "th": ParagraphStyle("th", base, fontName=bold, fontSize=7.2, leading=9, spaceAfter=0),
        "td": ParagraphStyle("td", base, fontSize=7.2, leading=9, spaceAfter=0),
        "toc": ParagraphStyle("toc", base, fontSize=8.8, leading=12, spaceAfter=0),
    }
    st["tdn"] = ParagraphStyle("tdn", st["td"], alignment=TA_RIGHT)
    page_w, page_h = A4
    margin_x, margin_y = 16 * mm, 18 * mm
    frame_w = page_w - 2 * margin_x

    class Heading(Paragraph):
        def __init__(self, txt: str, style: ParagraphStyle, key: str, level: int) -> None:
            super().__init__(f'<a name="{key}"/>{_x(txt)}', style)
            self.key, self.level, self.plain = key, level, txt

        def draw(self) -> None:
            super().draw()
            self.canv.bookmarkPage(self.key)
            self.canv.addOutlineEntry(self.plain, self.key, level=self.level, closed=self.level > 0)

    def cell(v: Any, numeric: bool, header: bool = False) -> Paragraph:
        if isinstance(v, dict):
            inner = f'<link href="{_x(v["href"])}" color="#1b64be">{_x(v["text"])}</link>'
        else:
            inner = _x(v)
        return Paragraph(inner, st["th"] if header else st["tdn"] if numeric else st["td"])

    def col_widths(cols: list[str], rows: list[list[Any]]) -> list[float]:
        def ln(v: Any) -> int:
            s = str(v["text"]) if isinstance(v, dict) else "" if v is None else str(v)
            return max((len(w) for w in s.split()), default=1), len(s)

        weights = []
        for j, c in enumerate(cols):
            sizes = [ln(r[j]) for r in rows[:300]]
            longest = max([ln(c)[1]] + [n for _, n in sizes])
            # the header is bold (wider glyphs): count its words 15% longer
            word = max([round(ln(c)[0] * 1.15)] + [w for w, _ in sizes])
            weights.append((max(min(longest, 60), 4), max(min(word, 24), 3)))
        total = sum(w for w, _ in weights)
        widths = [frame_w * w / total for w, _ in weights]
        # columns never narrower than their longest word (approx. 4.7 pt per char at 7.2 pt, digits included)
        mins = [min(lw * 4.7 + 10, frame_w / len(cols) * 1.6) for _, lw in weights]
        for _ in range(3):
            short = [i for i, w in enumerate(widths) if w < mins[i]]
            if not short:
                break
            extra = sum(mins[i] - widths[i] for i in short)
            for i in short:
                widths[i] = mins[i]
            rest = [i for i in range(len(widths)) if i not in short]
            pool = sum(widths[i] for i in rest) or 1
            for i in rest:
                widths[i] -= extra * widths[i] / pool
        return widths

    def table(cols: list[str], rows: list[list[Any]]) -> Table:
        data = [[cell(c, False, True) for c in cols]] + [[cell(v, _is_num(v)) for v in r] for r in rows]
        t = Table(data, colWidths=col_widths(cols, rows), repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), band),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, rule),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        return t

    def caption(label: str, txt: str) -> Paragraph:
        return Paragraph(f"<b>{_x(label)}.</b> {_x(txt)}", st["cap"])

    title = m.get("title") or L.ui(lang, "title")
    subtitle = m.get("subtitle") or L.ui(lang, "subtitle", topic=m.get("topic", ""))
    gen = m.get("gen") or L.ui(lang, "generated", date=m.get("created", ""), version=m.get("version", ""),
                                snapshot=m.get("snapshot"), n=L.num(m.get("N"), lang, 0), sha=m.get("sha") or "—")
    story: list[Any] = [Paragraph(_x(title), st["title"]), Paragraph(_x(subtitle), st["sub"]),
                        Paragraph(_x(gen), st["gen"])]
    toc = [b for b in doc.blocks if b["type"] == "h" and b["level"] == 1]
    if toc:
        items = [Paragraph(f'{i}. <a href="#{b["id"]}" color="#1b64be">{_x(b["text"])}</a>', st["toc"])
                 for i, b in enumerate(toc, 1)]
        half = (len(items) + 1) // 2
        grid = [[items[i], items[i + half] if i + half < len(items) else ""] for i in range(half)]
        box = Table([[Paragraph(f"<b>{_x(L.ui(lang, 'toc'))}</b>", st["toc"]), ""]] + grid,
                    colWidths=[frame_w / 2] * 2, hAlign="LEFT")
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), band), ("SPAN", (0, 0), (1, 0)),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
        story += [box, Spacer(1, 6)]

    pending_heading: list[Any] = []  # keep a heading with the block that follows it
    for b in doc.blocks:
        t = b["type"]
        flow: list[Any] = []
        if t == "h":
            lvl = 0 if b["level"] == 1 else 1
            if lvl == 0:
                hd = Heading(b["text"], st["h1"], b["id"], 0)
                rule_t = Table([[""]], colWidths=[frame_w], rowHeights=[1])
                rule_t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, -1), 0.6, rule)]))
                pending_heading += [hd, rule_t]
            else:
                pending_heading.append(Heading(b["text"], st["h2"], b["id"], 1))
            continue
        if t == "p":
            flow = [Paragraph(_x(b["text"]), st["note"] if b.get("class") == "note" else st["p"])]
        elif t == "ul":
            flow = [ListFlowable([ListItem(Paragraph(_x(x), st["li"]), leftIndent=12, value="•")
                                  for x in b["items"]], bulletType="bullet", start="•", leftIndent=12,
                                 bulletFontName=font, bulletFontSize=8)]
        elif t == "table":
            tab = table(b["cols"], b["rows"])
            cap = caption(b["label"], b["caption"])
            flow = [KeepTogether([cap, tab])] if len(b["rows"]) <= 25 else [cap, tab]
            if b.get("note"):
                flow.append(Paragraph(_x(b["note"]), st["tnote"]))
            else:
                flow.append(Spacer(1, 6))
        elif t == "figure":
            png = b.get("png")
            if png and Path(png).exists():
                iw, ih = ImageReader(png).getSize()
                w = frame_w
                h = w * ih / iw
                max_h = page_h - 2 * margin_y - 60
                if h > max_h:
                    w, h = w * max_h / h, max_h
                flow = [KeepTogether([Image(png, width=w, height=h), caption(b["label"], b["caption"])]),
                        Spacer(1, 6)]
            else:
                flow = [caption(b["label"], b["caption"])]
        if pending_heading and flow:
            story.append(KeepTogether(pending_heading + flow[:1]))
            story += flow[1:]
            pending_heading = []
        else:
            story += flow
    story += pending_heading

    class NumberedCanvas(rl_canvas.Canvas):
        """Page "n / total" in the footer (two-pass, like CSS counter(pages))."""

        def __init__(self, *a: Any, **k: Any) -> None:
            super().__init__(*a, **k)
            self._pages: list[dict[str, Any]] = []

        def showPage(self) -> None:
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self.setFont(font, 7.5)
                self.setFillColor(text2)
                self.drawRightString(page_w - margin_x, margin_y / 2, f"{self._pageNumber} / {total}")
                super().showPage()
            super().save()

    pdf = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=margin_x, rightMargin=margin_x, topMargin=margin_y,
                            bottomMargin=margin_y, title=f"{title} — {m.get('topic', '')}",
                            author="veterinary-clinical-trials", subject=subtitle)
    pdf.build(story, canvasmaker=NumberedCanvas)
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
