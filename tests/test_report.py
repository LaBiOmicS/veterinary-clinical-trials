"""Phase 6: report (HTML/DOCX/PDF, PT/EN/ES), one-command run, results query."""

import csv
import json
import re
import string

import pytest

pytest.importorskip("matplotlib")
pytest.importorskip("docx")

from test_analysis import _registry

from vct_sciento import cli
from vct_sciento import report as R
from vct_sciento import select as sel
from vct_sciento.report import i18n as L


def test_language_tables_are_complete():
    for table in (L.UI, L.TEXT, L.WARN, L.OMIT, L.ANALYSIS_NAMES, L.FIELD_NAMES, L.COMPARISON_NAMES,
                  L.PROFILE_NAMES):
        keys = {lang: set(table[lang]) for lang in L.LANGS}
        assert keys["pt"] == keys["en"] == keys["es"], table is L.UI
    for lang in L.LANGS:     # same placeholders in every language
        for k, v in L.TEXT[lang].items():
            if isinstance(v, str):
                fields = {f for _, f, _, _ in string.Formatter().parse(v) if f}
                assert fields == {f for _, f, _, _ in string.Formatter().parse(L.TEXT["en"][k]) if f}, (lang, k)


def test_number_formatting():
    assert L.pct(0.2039, "pt") == "20,4%" and L.pct(0.2039, "en") == "20.4%"
    assert L.pp(-10.2995, "en") == "−10.3 pp" and L.pp(8.8, "pt") == "+8,8 p.p."
    assert L.ci(-17.76, -0.96, "es") == "−17,8 a −1,0"
    assert L.num(1234, "en", 0) == "1,234" and L.num(1234, "pt", 0) == "1 234"
    assert L.join(["a", "b", "c"], "pt") == "a, b e c"
    assert L.year(2018.9, "en") == "2018.9" and L.year(2018.9, "pt") == "2018,9"


def _check_html(path, lang_word, figures=True):
    html = path.read_text(encoding="utf-8")
    assert lang_word in html
    assert not re.search(r"\{[a-z_0-9]+\}", html), "unformatted placeholder"
    assert ("<svg" in html) == figures
    return html


def test_report_full(tmp_path):
    pytest.importorskip("igraph")
    out = _registry(tmp_path, n=120)
    r = R.build(out, language="en", formats=["html", "docx"], root=tmp_path)
    assert r["n"] == 40 and r["figures"] >= 4 and r["tables"] >= 5
    html = _check_html(tmp_path / r["files"]["html"], "Summary")
    assert "Supplementary table S1" in html and "Newcombe" in html
    assert "Osteosarcoma trial" in html                              # annex
    import docx

    d = docx.Document(r["files"]["docx"])
    assert len(d.inline_shapes) == r["figures"]
    with open(r["files"]["supplementary"], encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows and {"diff_pp_ci95", "p", "q_bh"} <= set(rows[0])
    figs = list((tmp_path / r["figures_dir"]).glob("*.svg"))
    assert len(figs) == r["figures"] and len(list((tmp_path / r["figures_dir"]).glob("*.png"))) == r["figures"]
    r_pt = R.build(out, language="pt", formats=["html"], root=tmp_path)
    _check_html(tmp_path / r_pt["files"]["html"], "Resumo")


def test_report_pdf(tmp_path):
    """The PDF always comes out: WeasyPrint, or ReportLab where Pango is missing (Windows)."""
    out = _registry(tmp_path, n=30)                                 # small topic: networks omitted
    r = R.build(out, language="es", formats=["pdf"], root=tmp_path)
    pdf = (tmp_path / r["files"]["pdf"]).read_bytes()
    assert pdf.startswith(b"%PDF") and len(pdf) > 10_000 and r["pdf_engine"] in {"weasyprint", "reportlab"}


def test_report_empty_topic(tmp_path):
    _registry(tmp_path)
    res = sel.select({"topic": "mastite bovina", "terms": ["mastitis"]}, root=tmp_path)
    out = sel.write(res, tmp_path / "empty")
    r = R.build(out, language="en", formats=["html", "docx"], root=tmp_path)
    assert r["n"] == 0 and r["figures"] == 0
    html = _check_html(tmp_path / r["files"]["html"], "No study in the AVMA registry matches", figures=False)
    assert "Closest studies" in html or "mastitis" in html


def test_query_results(tmp_path):
    out = _registry(tmp_path)
    with pytest.raises(FileNotFoundError):
        R.query(out, "blocks")
    R.build(out, language="pt", formats=["html"], root=tmp_path)
    q = R.query(out, "blocks.funding.top_funders", limit=1)
    assert q["length"] >= 1 and len(q["value"]) == 1 and q["value"][0]["name"] == "Morris Animal Foundation"
    assert R.query(out, "blocks.production.n_topic")["value"] == 20
    with pytest.raises(KeyError, match="keys"):
        R.query(out, "blocks.nope")


def test_cli_run_keeps_screening(tmp_path, capsys):
    _registry(tmp_path)
    spec = tmp_path / "osa.json"
    spec.write_text(json.dumps({"topic": "osteossarcoma", "terms": ["osteosarcoma"], "language": "en"}))
    target = tmp_path / "run"
    args = ["run", str(spec), "--out", str(target), "--formats", "html", "--data-dir", str(tmp_path)]
    assert cli.main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["n"] == 20 and first["files"]["html"].endswith("report.html")
    sheet = target / "revisao.csv"                                  # a human excludes one included study
    rows = list(csv.DictReader(sheet.open(encoding="utf-8")))
    code = next(r["vct_code"] for r in rows if r["decisao_automatica"] == "included")
    for r in rows:
        if r["vct_code"] == code:
            r["decisao_manual"] = "excluir"
            r["observacao"] = "teste"
    with sheet.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    assert cli.main(args) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["n"] == 19


def test_pdf_falls_back_to_reportlab(tmp_path, monkeypatch):
    """Without WeasyPrint's system libraries (Windows) the PDF comes from ReportLab, with a note."""
    from vct_sciento.report import render

    def broken(doc, out):
        raise OSError("cannot load library 'libpango-1.0-0'")

    monkeypatch.setattr(render, "to_pdf", broken)
    out = _registry(tmp_path, n=30)
    r = R.build(out, language="pt", formats=["html", "pdf", "docx"], root=tmp_path)
    assert set(r["files"]) >= {"html", "docx", "pdf"} and r["pdf_engine"] == "reportlab"
    pdf = (tmp_path / r["files"]["pdf"]).read_bytes()
    assert pdf.startswith(b"%PDF") and len(pdf) > 10_000 and b"ReportLab" in pdf
    assert r["warnings"][0].startswith("PDF gerado pelo ReportLab") and "libpango" in r["warnings"][0]


def test_reportlab_engine_forced(tmp_path, monkeypatch):
    monkeypatch.setenv("VCT_PDF_ENGINE", "reportlab")
    out = _registry(tmp_path, n=30)
    r = R.build(out, language="es", formats=["pdf"], root=tmp_path)
    assert r["pdf_engine"] == "reportlab" and not any(w.startswith("PDF") for w in r["warnings"])
    assert (tmp_path / r["files"]["pdf"]).read_bytes().startswith(b"%PDF")


def test_pdf_failure_keeps_html_and_docx(tmp_path, monkeypatch):
    """If no engine works, HTML and DOCX are still created, with a warning."""
    from vct_sciento.report import render

    def broken(doc, out):
        raise ImportError("No module named 'reportlab'")

    monkeypatch.setattr(render, "make_pdf", broken)
    out = _registry(tmp_path, n=30)
    r = R.build(out, language="pt", formats=["html", "pdf", "docx"], root=tmp_path)
    assert set(r["files"]) >= {"html", "docx"} and "pdf" not in r["files"]
    assert r["warnings"][0].startswith("PDF não gerado") and "reportlab" in r["warnings"][0]
