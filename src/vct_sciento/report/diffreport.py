"""Phase 7 reports: 'what changed in the registry' (snapshot × snapshot) and 'what changed in the topic'
(selection on the old snapshot × selection on the new one). Template sentences filled with computed values."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from vct_mcp import __version__

from . import i18n as L
from .model import Doc

EVENT_NAMES = {
    "pt": {"new_study": "estudo novo", "removed_study": "estudo removido", "status": "situação", "results": "resultados",
           "dates": "datas", "sites": "locais", "categories": "categorias", "funding": "financiamento",
           "content": "texto (título, diagnóstico, intervenção, descrição, critérios)", "design": "desenho",
           "enrollment": "recrutamento", "other": "outros campos"},
    "en": {"new_study": "new study", "removed_study": "removed study", "status": "status", "results": "results",
           "dates": "dates", "sites": "sites", "categories": "categories", "funding": "funding",
           "content": "text (title, diagnosis, intervention, description, criteria)", "design": "design",
           "enrollment": "enrollment", "other": "other fields"},
    "es": {"new_study": "estudio nuevo", "removed_study": "estudio retirado", "status": "estado", "results": "resultados",
           "dates": "fechas", "sites": "sitios", "categories": "categorías", "funding": "financiación",
           "content": "texto (título, diagnóstico, intervención, descripción, criterios)", "design": "diseño",
           "enrollment": "reclutamiento", "other": "otros campos"},
}

T = {
    "pt": {
        "reg_title": "Monitoramento do registro AVMA", "reg_sub": "Mudanças entre os snapshots {old} e {new}",
        "topic_title": "Atualização do tema", "topic_sub": "{topic}: snapshot {old} → {new}",
        "gen": "Gerado em {date} pelo plugin veterinary-clinical-trials {version}.",
        "s_summary": "Resumo", "s_events": "Mudanças por tipo", "s_status": "Transições de situação",
        "s_added": "Estudos novos", "s_removed": "Estudos que saíram do registro", "s_drift": "Avisos de coleta",
        "s_headline": "Números principais antes × depois", "s_entered": "Estudos que entraram no tema",
        "s_left": "Estudos que saíram do tema", "s_screen": "Candidatos novos a triar",
        "s_recheck": "Estudos com texto alterado (rever a decisão)", "s_results": "Resultados publicados",
        "reg_summary": "O registro passou de {old_n} para {new_n} estudos entre {old} e {new}: {added} novos, "
                       "{removed} removidos e {changed} com alguma mudança.",
        "topic_summary": "{opening}: {entered} entraram e {left} saíram. "
                         "{carried} decisões de triagem foram mantidas pelo código VCT; {to_screen} candidatos novos "
                         "aguardam triagem e {recheck} estudos tiveram o texto alterado e devem ter a decisão revista.",
        "topic_open": "O tema passou de {old_n} para {new_n} estudos incluídos",
        "topic_open_same": "O tema manteve {new_n} estudos incluídos",
        "pending_note": "Os números do tema no snapshot novo excluem os {n} estudos ainda sem triagem; faça a "
                        "triagem e gere o relatório de novo.",
        "no_changes": "Nenhuma mudança.", "none": "Nenhum estudo.",
        "reg_summary_same": "O registro manteve {new_n} estudos entre {old} e {new}: {added} novos, {removed} "
                            "removidos e {changed} com alguma mudança.",
        "status_list_caption": "Estudos que mudaram de situação", "events_caption": "Estudos com cada tipo de mudança",
        "status_caption": "Transições de situação entre os snapshots", "headline_caption": "Números principais do tema",
        "c_event": "Tipo de mudança", "c_studies": "Estudos", "c_from": "De", "c_to": "Para", "c_code": "Código",
        "c_title": "Título", "c_status": "Situação", "c_year": "Ano de início", "c_species": "Espécies",
        "c_measure": "Medida", "c_before": "Antes ({old})", "c_after": "Depois ({new})", "c_diff": "Diferença",
        "m_n": "Estudos incluídos", "m_share": "Parcela do registro", "m_recruiting": "Recrutando",
        "m_industry": "Financiamento da indústria", "m_multicenter": "Multicêntricos (2+ instituições)",
        "m_randomized": "Randomizados", "m_results": "Com resultados publicados", "m_gini": "Gini das instituições líderes",
        "added_caption": "Estudos novos no registro", "removed_caption": "Estudos removidos do registro",
        "entered_caption": "Estudos incluídos no snapshot novo e não no antigo",
        "left_caption": "Estudos incluídos no snapshot antigo e não no novo",
        "screen_caption": "Candidatos que não existiam na seleção anterior",
        "recheck_caption": "Decisão mantida, texto alterado no registro",
        "results_caption": "Estudos do tema com resultados novos ou alterados", "left_registry": "saiu do registro",
    },
    "en": {
        "reg_title": "AVMA registry monitoring", "reg_sub": "Changes between snapshots {old} and {new}",
        "topic_title": "Topic update", "topic_sub": "{topic}: snapshot {old} → {new}",
        "gen": "Generated on {date} by the veterinary-clinical-trials plugin {version}.",
        "s_summary": "Summary", "s_events": "Changes by type", "s_status": "Status transitions",
        "s_added": "New studies", "s_removed": "Studies removed from the registry", "s_drift": "Harvest warnings",
        "s_headline": "Headline numbers before × after", "s_entered": "Studies that entered the topic",
        "s_left": "Studies that left the topic", "s_screen": "New candidates to screen",
        "s_recheck": "Studies with changed text (re-check the decision)", "s_results": "Results posted",
        "reg_summary": "The registry went from {old_n} to {new_n} studies between {old} and {new}: {added} new, "
                       "{removed} removed and {changed} with some change.",
        "topic_summary": "{opening}: {entered} entered and {left} left. "
                         "{carried} screening decisions were carried over by VCT code; {to_screen} new candidates await "
                         "screening and {recheck} studies had their text changed and need the decision re-checked.",
        "topic_open": "The topic went from {old_n} to {new_n} included studies",
        "topic_open_same": "The topic kept {new_n} included studies",
        "pending_note": "The topic's numbers on the new snapshot exclude the {n} studies not yet screened; screen "
                        "them and build the report again.",
        "no_changes": "No changes.", "none": "No study.",
        "reg_summary_same": "The registry kept {new_n} studies between {old} and {new}: {added} new, {removed} "
                            "removed and {changed} with some change.",
        "status_list_caption": "Studies whose status changed", "events_caption": "Studies with each type of change",
        "status_caption": "Status transitions between the snapshots", "headline_caption": "Topic headline numbers",
        "c_event": "Type of change", "c_studies": "Studies", "c_from": "From", "c_to": "To", "c_code": "Code",
        "c_title": "Title", "c_status": "Status", "c_year": "Start year", "c_species": "Species",
        "c_measure": "Measure", "c_before": "Before ({old})", "c_after": "After ({new})", "c_diff": "Difference",
        "m_n": "Included studies", "m_share": "Share of the registry", "m_recruiting": "Recruiting",
        "m_industry": "Industry funding", "m_multicenter": "Multicenter (2+ institutions)",
        "m_randomized": "Randomized", "m_results": "With results posted", "m_gini": "Gini of lead institutions",
        "added_caption": "New studies in the registry", "removed_caption": "Studies removed from the registry",
        "entered_caption": "Studies included on the new snapshot and not on the old one",
        "left_caption": "Studies included on the old snapshot and not on the new one",
        "screen_caption": "Candidates that were not in the previous selection",
        "recheck_caption": "Decision kept, text changed in the registry",
        "results_caption": "Topic studies with new or changed results", "left_registry": "left the registry",
    },
    "es": {
        "reg_title": "Monitoreo del registro AVMA", "reg_sub": "Cambios entre los snapshots {old} y {new}",
        "topic_title": "Actualización del tema", "topic_sub": "{topic}: snapshot {old} → {new}",
        "gen": "Generado el {date} por el plugin veterinary-clinical-trials {version}.",
        "s_summary": "Resumen", "s_events": "Cambios por tipo", "s_status": "Transiciones de estado",
        "s_added": "Estudios nuevos", "s_removed": "Estudios retirados del registro", "s_drift": "Avisos de la recolección",
        "s_headline": "Números principales antes × después", "s_entered": "Estudios que entraron en el tema",
        "s_left": "Estudios que salieron del tema", "s_screen": "Candidatos nuevos para cribar",
        "s_recheck": "Estudios con texto modificado (revisar la decisión)", "s_results": "Resultados publicados",
        "reg_summary": "El registro pasó de {old_n} a {new_n} estudios entre {old} y {new}: {added} nuevos, "
                       "{removed} retirados y {changed} con algún cambio.",
        "topic_summary": "{opening}: {entered} entraron y {left} salieron. "
                         "{carried} decisiones de cribado se mantuvieron por el código VCT; {to_screen} candidatos "
                         "nuevos esperan cribado y {recheck} estudios cambiaron de texto y deben revisarse.",
        "topic_open": "El tema pasó de {old_n} a {new_n} estudios incluidos",
        "topic_open_same": "El tema mantuvo {new_n} estudios incluidos",
        "pending_note": "Los números del tema en el snapshot nuevo excluyen los {n} estudios aún sin cribar; "
                        "críbelos y genere el informe de nuevo.",
        "no_changes": "Ningún cambio.", "none": "Ningún estudio.",
        "reg_summary_same": "El registro mantuvo {new_n} estudios entre {old} y {new}: {added} nuevos, {removed} "
                            "retirados y {changed} con algún cambio.",
        "status_list_caption": "Estudios que cambiaron de estado", "events_caption": "Estudios con cada tipo de cambio",
        "status_caption": "Transiciones de estado entre los snapshots", "headline_caption": "Números principales del tema",
        "c_event": "Tipo de cambio", "c_studies": "Estudios", "c_from": "De", "c_to": "A", "c_code": "Código",
        "c_title": "Título", "c_status": "Estado", "c_year": "Año de inicio", "c_species": "Especies",
        "c_measure": "Medida", "c_before": "Antes ({old})", "c_after": "Después ({new})", "c_diff": "Diferencia",
        "m_n": "Estudios incluidos", "m_share": "Proporción del registro", "m_recruiting": "Reclutando",
        "m_industry": "Financiación de la industria", "m_multicenter": "Multicéntricos (2+ instituciones)",
        "m_randomized": "Aleatorizados", "m_results": "Con resultados publicados", "m_gini": "Gini de las instituciones líderes",
        "added_caption": "Estudios nuevos en el registro", "removed_caption": "Estudios retirados del registro",
        "entered_caption": "Estudios incluidos en el snapshot nuevo y no en el antiguo",
        "left_caption": "Estudios incluidos en el snapshot antiguo y no en el nuevo",
        "screen_caption": "Candidatos que no estaban en la selección anterior",
        "recheck_caption": "Decisión mantenida, texto modificado en el registro",
        "results_caption": "Estudios del tema con resultados nuevos o modificados", "left_registry": "salió del registro",
    },
}


def _t(lang: str, key: str, **kw: Any) -> str:
    return T[lang][key].format(**kw) if kw else T[lang][key]


def _doc(lang: str, title: str, sub: str) -> Doc:
    d = Doc(lang, None)
    created = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    d.meta = {"title": title, "subtitle": sub, "gen": _t(lang, "gen", date=created, version=__version__),
              "topic": sub}
    return d


def _link(code: str, url: str | None) -> Any:
    return {"text": code, "href": url} if url else code


def _write(d: Doc, out: Path, stem: str, formats: list[str]) -> dict[str, str]:
    from . import render

    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}
    if "html" in formats:
        p = out / f"{stem}.html"
        p.write_text(render.to_html(d), encoding="utf-8")
        files["html"] = str(p)
    if "pdf" in formats:
        files["pdf"] = str(render.to_pdf(d, out / f"{stem}.pdf"))
    if "docx" in formats:
        files["docx"] = str(render.to_docx(d, out / f"{stem}.docx"))
    return files


def _status_table(d: Doc, lang: str, transitions: list[dict[str, Any]]) -> None:
    rows = [[L.cap(L.label(x["from"], lang)) if x["from"] else "—", L.cap(L.label(x["to"], lang)) if x["to"] else "—",
             x["studies"]] for x in transitions]
    if rows:
        d.table(_t(lang, "status_caption"), [_t(lang, "c_from"), _t(lang, "c_to"), _t(lang, "c_studies")], rows)
    else:
        d.p(_t(lang, "no_changes"))


def build_registry(diff: dict[str, Any], out: Path, lang: str = "pt", formats: list[str] | None = None
                   ) -> dict[str, str]:
    lang = lang if lang in L.LANGS else "pt"
    s = diff["studies"]
    d = _doc(lang, _t(lang, "reg_title"), _t(lang, "reg_sub", old=diff["old"], new=diff["new"]))
    d.h(1, _t(lang, "s_summary"), raw=True)
    d.p(_t(lang, "reg_summary" if s["old"] != s["new"] else "reg_summary_same", old_n=L.num(s["old"], lang, 0), new_n=L.num(s["new"], lang, 0), old=diff["old"],
           new=diff["new"], added=s["added"], removed=s["removed"], changed=s["changed"]))
    d.h(1, _t(lang, "s_events"), raw=True)
    rows = [[L.cap(EVENT_NAMES[lang][k]), v] for k, v in diff["studies_by_event"].items() if v]
    if rows:
        d.table(_t(lang, "events_caption"), [_t(lang, "c_event"), _t(lang, "c_studies")], rows)
    else:
        d.p(_t(lang, "no_changes"))
    d.h(1, _t(lang, "s_status"), raw=True)
    _status_table(d, lang, diff["status_transitions"])
    rows = [[_link(c["vct_code"], diff.get("urls", {}).get(c["vct_code"])), diff.get("titles", {}).get(c["vct_code"], ""),
             L.cap(L.label(c["old"], lang)), L.cap(L.label(c["new"], lang))]
            for c in diff["changes"] if c["field"] == "status"]
    if rows:
        d.table(_t(lang, "status_list_caption"), [_t(lang, c) for c in ("c_code", "c_title", "c_from", "c_to")], rows)
    for key, items in (("added", diff["added"]), ("removed", diff["removed"])):
        d.h(1, _t(lang, f"s_{key}"), raw=True)
        rows = [[_link(a["vct_code"], a["url"]), a["title"], L.cap(L.label(a["status"], lang)), a["start_year"],
                 ", ".join(L.label(x, lang) for x in a["species"])] for a in items]
        if rows:
            d.table(_t(lang, f"{key}_caption"), [_t(lang, c) for c in ("c_code", "c_title", "c_status", "c_year",
                                                                          "c_species")], rows)
        else:
            d.p(_t(lang, "none"))
    warns = diff.get("drift", {}).get("warnings", [])
    if warns:
        d.h(1, _t(lang, "s_drift"), raw=True)
        d.ul(warns)
    return _write(d, out / lang, "registry_changes", formats or ["html"])


def _metric(h: dict[str, Any] | None, key: str) -> float | None:
    if not h:
        return None
    if key == "n":
        return h["n"]
    if key == "share":
        return h["share_of_registry"]
    if key == "recruiting":
        r = h["recruiting_now"]
        return r.get("n") if isinstance(r, dict) else r
    if key == "gini":
        return h["lead_gini"]
    row = h.get({"industry": "industry_funding", "multicenter": "multicenter", "randomized": "randomized",
                 "results": "results_posted"}[key])
    return row["topic_pct"] if row else None


def build_topic(td: dict[str, Any], out: Path, lang: str = "pt", formats: list[str] | None = None) -> dict[str, str]:
    lang = lang if lang in L.LANGS else "pt"
    old, new = td["old_snapshot"], td["new_snapshot"]
    titles, urls = td["titles"], td["urls"]
    d = _doc(lang, _t(lang, "topic_title"), _t(lang, "topic_sub", topic=td["topic"], old=old, new=new))
    d.h(1, _t(lang, "s_summary"), raw=True)
    opening = _t(lang, "topic_open" if td["n"]["old"] != td["n"]["new"] else "topic_open_same",
                 old_n=td["n"]["old"], new_n=td["n"]["new"])
    d.p(_t(lang, "topic_summary", opening=opening, entered=len(td["entered"]),
           left=len(td["left"]), carried=td["carried"], to_screen=len(td["new_candidates_to_screen"]),
           recheck=len(td["recheck"])))
    if td["pending"]:
        d.p(_t(lang, "pending_note", n=len(td["pending"])), "note")
    d.h(1, _t(lang, "s_headline"), raw=True)
    hb, ha = td["headline"].get("old"), td["headline"].get("new")
    rows = []
    for key, kind in (("n", "int"), ("share", "pct"), ("recruiting", "int"), ("industry", "pct"),
                      ("multicenter", "pct"), ("randomized", "pct"), ("results", "pct"), ("gini", "num")):
        a, b = _metric(hb, key), _metric(ha, key)
        if a is None and b is None:
            continue
        fmt = {"int": lambda x: "—" if x is None else L.num(x, lang, 0), "pct": lambda x: L.pct(x, lang),
               "num": lambda x: L.num(x, lang, 3)}[kind]
        if a is None or b is None:
            diff = "—"
        elif kind == "pct":
            diff = L.pp(100 * (b - a), lang)
        elif kind == "int":
            diff = f"{'+' if b >= a else '−'}{L.num(abs(b - a), lang, 0)}"
        else:
            diff = f"{'+' if b >= a else '−'}{L.num(abs(b - a), lang, 3)}"
        rows.append([_t(lang, f"m_{key}"), fmt(a), fmt(b), diff])
    d.table(_t(lang, "headline_caption"), [_t(lang, "c_measure"), _t(lang, "c_before", old=old),
                                           _t(lang, "c_after", new=new), _t(lang, "c_diff")], rows)
    for sec, key in (("s_entered", "entered"), ("s_left", "left"), ("s_screen", "new_candidates_to_screen"),
                     ("s_recheck", "recheck"), ("s_results", "results_posted")):
        d.h(1, _t(lang, sec), raw=True)
        cap = {"entered": "entered_caption", "left": "left_caption", "new_candidates_to_screen": "screen_caption",
               "recheck": "recheck_caption", "results_posted": "results_caption"}[key]
        rows = []
        for c in td[key]:
            title = titles.get(c, "")
            if key == "left" and c in td["left_registry"]:
                title = f"{title} ({_t(lang, 'left_registry')})"
            rows.append([_link(c, urls.get(c)), title])
        if rows:
            d.table(_t(lang, cap), [_t(lang, "c_code"), _t(lang, "c_title")], rows)
        else:
            d.p(_t(lang, "none"))
    d.h(1, _t(lang, "s_status"), raw=True)
    _status_table(d, lang, td["status_transitions"])
    return _write(d, out / lang, "topic_changes", formats or ["html"])
