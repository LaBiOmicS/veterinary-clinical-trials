"""Phase 6: the topic report (HTML, DOCX, PDF; PT/EN/ES), assembled entirely by the plugin from the analysis
results — sentences are templates filled with computed numbers, never free writing."""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path
from typing import Any

from vct_mcp import __version__

from . import i18n as L

FORMATS = ("html", "docx", "pdf")


PDF_FALLBACK = {
    "pt": "PDF gerado pelo ReportLab (motor alternativo): o WeasyPrint não encontrou as bibliotecas do sistema "
          "(Pango), comum no Windows. O conteúdo é o mesmo; a diagramação é mais simples.",
    "en": "PDF created with ReportLab (fallback engine): WeasyPrint could not find its system libraries (Pango), "
          "common on Windows. Same content; simpler layout.",
    "es": "PDF generado con ReportLab (motor alternativo): WeasyPrint no encontró las bibliotecas del sistema "
          "(Pango), algo común en Windows. El contenido es el mismo; la maquetación es más sencilla.",
}
PDF_UNAVAILABLE = {
    "pt": "PDF não gerado ({err}); HTML e DOCX foram gerados. Instale o extra [sciento] (inclui o ReportLab).",
    "en": "PDF not created ({err}); HTML and DOCX were created. Install the [sciento] extra (includes ReportLab).",
    "es": "PDF no generado ({err}); se generaron HTML y DOCX. Instale el extra [sciento] (incluye ReportLab).",
}


def build(selection_dir: Path, *, language: str | None = None, formats: tuple[str, ...] | list[str] = FORMATS,
          params: dict[str, Any] | None = None, root: Path | None = None) -> dict[str, Any]:
    """Analyze the selection (cached by input hash) and write the report. Empty topics get a report too."""
    from .. import analysis as anmod
    from . import model, render

    selection_dir = Path(selection_dir)
    sel = json.loads((selection_dir / "selection.json").read_text(encoding="utf-8"))
    lang = language or sel["spec"].get("language") or "pt"
    if lang not in L.LANGS:
        raise ValueError(f"language must be one of {L.LANGS}")
    bad = set(formats) - set(FORMATS)
    if bad:
        raise ValueError(f"unknown formats {sorted(bad)}; valid: {FORMATS}")
    res, annex, key = None, None, "empty"
    if sel["final"]["n"] > 0:
        res = anmod.analyze(selection_dir, root=root, params=params)
        key = Path(res["path"]).name
        annex = Path(res["path"]) / "estudos_incluidos.csv"
    out = selection_dir / "report" / key / lang
    figdir = out / "figures"
    created = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    doc = model.build(sel, res, lang, figdir, annex, __version__, created)
    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}
    if "html" in formats:
        p = out / "report.html"
        p.write_text(render.to_html(doc), encoding="utf-8")
        files["html"] = str(p)
    problems: list[str] = []
    pdf_engine = None
    if "pdf" in formats:
        try:  # WeasyPrint, else ReportLab (no Pango, e.g. Windows); HTML/DOCX are kept even if both fail
            path, pdf_engine, why = render.make_pdf(doc, out / "report.pdf")
            files["pdf"] = str(path)
            if why:
                problems.append(PDF_FALLBACK[lang] + f" ({why})")
        except (ImportError, OSError) as exc:
            problems.append(PDF_UNAVAILABLE[lang].format(err=f"{type(exc).__name__}: {str(exc)[:160]}"))
    if "docx" in formats:
        files["docx"] = str(render.to_docx(doc, out / "report.docx"))
    if res is not None:
        from ..analysis import _comparisons

        rows = _comparisons(res["blocks"])
        with (out / "supplementary_S1.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["block", "analysis", "label", "topic_n", "topic_pct", "topic_ci95",
                                              "baseline_n", "baseline_pct", "diff_pp", "diff_pp_ci95", "p", "q_bh"],
                               extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow({k: (json.dumps(v) if isinstance(v, list) else v) for k, v in r.items()})
        files["supplementary"] = str(out / "supplementary_S1.csv")
        files["results"] = str(Path(res["path"]) / "results.json")
    return {"topic": sel["topic"], "language": lang, "n": sel["final"]["n"], "path": str(out), "files": files,
            "pdf_engine": pdf_engine, "figures": doc.nfig, "tables": doc.ntab, "figures_dir": str(figdir) if doc.nfig else None,
            "results_sha256": (res or {}).get("results_sha256", "")[:16] or None,
            "warnings": problems + [model.warning_text(w, lang)
                                    for w in (res["warnings"] if res else sel.get("warnings", []))]}


def latest_results(selection_dir: Path) -> Path:
    files = sorted(Path(selection_dir).glob("analysis/*/results.json"), key=lambda p: p.stat().st_mtime)
    if not files:
        raise FileNotFoundError("no analysis yet for this selection; run vct_analyze or vct_report first")
    return files[-1]


def query(selection_dir: Path, path: str = "", limit: int = 50) -> dict[str, Any]:
    """Read one value of the latest results.json by dotted path (e.g. 'blocks.funding.top_funders',
    'blocks.networks.terms.clusters.0'); lists are cut to `limit` items. With no path, lists the top keys."""
    f = latest_results(selection_dir)
    obj: Any = json.loads(f.read_text(encoding="utf-8"))
    walked = []
    for part in [p for p in path.split(".") if p]:
        if isinstance(obj, list):
            if not part.isdigit() or int(part) >= len(obj):
                raise KeyError(f"'{part}' is not a valid index under '{'.'.join(walked) or '/'}' (length {len(obj)})")
            obj = obj[int(part)]
        elif isinstance(obj, dict):
            if part not in obj:
                raise KeyError(f"'{part}' not under '{'.'.join(walked) or '/'}'; keys: {sorted(obj)[:40]}")
            obj = obj[part]
        else:
            raise KeyError(f"'{'.'.join(walked)}' is a value, not a container")
        walked.append(part)
    out: dict[str, Any] = {"results": str(f), "path": path, "results_sha256": None}
    try:
        out["results_sha256"] = json.loads(f.read_text(encoding="utf-8"))["results_sha256"][:16]
    except (KeyError, ValueError):
        pass
    if isinstance(obj, dict) and len(json.dumps(obj)) > 20000:
        out["keys"] = sorted(obj)
        out["note"] = "value too large; query one of the keys"
    elif isinstance(obj, list):
        out["length"] = len(obj)
        out["value"] = obj[:limit]
    else:
        out["value"] = obj
    return out
