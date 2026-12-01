"""Report document model: a list of blocks (headings, paragraphs, lists, tables, figures) assembled from the
analysis results with the language templates. Renderers (HTML, DOCX; PDF from HTML) consume the same blocks."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from . import figures as F
from . import i18n as L

Block = dict[str, Any]


class Doc:
    def __init__(self, lang: str, figdir: Path | None):
        self.lang = lang
        self.figdir = figdir
        self.blocks: list[Block] = []
        self.nfig = 0
        self.ntab = 0
        self.meta: dict[str, Any] = {}

    # building blocks
    def h(self, level: int, key_or_text: str, raw: bool = False) -> None:
        text = key_or_text if raw else L.ui(self.lang, key_or_text)
        self.blocks.append({"type": "h", "level": level, "text": text, "id": f"s{len(self.blocks)}"})

    def p(self, text: str, cls: str = "") -> None:
        if text:
            self.blocks.append({"type": "p", "text": text, "class": cls})

    def ul(self, items: list[str]) -> None:
        items = [i for i in items if i]
        if items:
            self.blocks.append({"type": "ul", "items": items})

    def table(self, caption: str, cols: list[str], rows: list[list[Any]], note: str = "", supp: str = "",
              numeric: list[int] | None = None) -> str:
        if not rows:
            return ""
        if supp:
            label = f"{L.ui(self.lang, 'supp')} {supp}"
        else:
            self.ntab += 1
            label = f"{L.ui(self.lang, 'table')} {self.ntab}"
        self.blocks.append({"type": "table", "label": label, "caption": caption, "cols": cols, "rows": rows,
                            "note": note, "numeric": numeric or []})
        return label

    def figure(self, paths: dict[str, str] | None, caption: str, data: tuple[list[str], list[list[Any]]] | None = None
               ) -> str:
        if not paths:
            return ""
        self.nfig += 1
        label = f"{L.ui(self.lang, 'figure')} {self.nfig}"
        self.blocks.append({"type": "figure", "label": label, "caption": caption, **paths,
                            "data": {"cols": data[0], "rows": data[1]} if data else None})
        return label

    def next_fig(self) -> int:
        return self.nfig + 1


# --------------------------------------------------------------------------- helpers
def ref(sentence: str, label: str) -> str:
    """Insert a figure/table reference before the sentence's final period."""
    if not label:
        return sentence
    return f"{sentence[:-1]} ({label})." if sentence.endswith(".") else f"{sentence} ({label})"


def _cmp_row(r: dict[str, Any], lang: str, label: str | None = None) -> list[Any]:
    lo_hi = r.get("diff_pp_ci95")
    return [label or L.cap(L.label(r["label"], lang)), r["topic_n"], L.pct(r["topic_pct"], lang),
            L.pct(r["baseline_pct"], lang),
            f"{L.pp(r['diff_pp'], lang)} ({L.ci(*lo_hi, lang) if lo_hi else '—'})"]


def _cmp_cols(lang: str) -> list[str]:
    return [L.ui(lang, "col_label"), L.ui(lang, "col_n"), L.ui(lang, "col_topic"), L.ui(lang, "col_baseline"),
            L.ui(lang, "col_diff")]


def _row(tab: dict[str, Any], label: str) -> dict[str, Any] | None:
    return next((r for r in tab["rows"] if r["label"] == label), None)


def _cmp_sentence(r: dict[str, Any] | None, what: str, lang: str) -> str:
    if not r or r.get("diff_pp_ci95") is None:
        return ""
    return L.t(lang, "cmp", what=what, tp=L.pct(r["topic_pct"], lang), bp=L.pct(r["baseline_pct"], lang),
               diff=L.pp(r["diff_pp"], lang), ci=L.ci(*r["diff_pp_ci95"], lang))


def _omitted(d: dict[str, Any], what: str, lang: str) -> str:
    code = d.get("omitted_code")
    reason = L.OMIT[lang][code].format(**d.get("omitted_params", {})) if code in L.OMIT[lang] else d.get("omitted", "")
    return L.t(lang, "omitted", what=what, reason=reason)


def warning_text(w: dict[str, Any], lang: str) -> str:
    code, p = w["code"], w.get("params") or {}
    W = L.WARN[lang]
    try:
        if code.startswith("coverage_"):
            return W["coverage"].format(field=L.FIELD_NAMES[lang].get(p["field"], p["field"]), k=p["k"], n=p["n"])
        if code.startswith("network_") and code.endswith("_omitted"):
            return W["network_omitted"].format(network=L.ui(lang, p["network"]))
        if code.startswith("network_") and code.endswith("_unstable"):
            return W["network_unstable"].format(network=L.ui(lang, p["network"]), ari=L.num(p["ari"], lang, 2))
        if code in ("thematic_map_omitted", "evolution_omitted", "trend_topics_omitted",
                    "conceptual_structure_omitted"):
            return W["analysis_omitted"].format(analysis=L.ANALYSIS_NAMES[lang][p["analysis"]])
        if code == "normalization":
            return w["message"]
        if code in W:
            return W[code].format(**p)
    except (KeyError, IndexError):
        pass
    return w["message"]


def _period_list(rows: list[dict[str, Any]], lang: str) -> str:
    return "; ".join(f"{r['period']}: {L.pct(r['pct'], lang)} ({r['k']}/{r['n']})" for r in rows if r["n"])


# --------------------------------------------------------------------------- sections
def build(sel: dict[str, Any], res: dict[str, Any] | None, lang: str, figdir: Path | None,
          annex_csv: Path | None, version: str, created: str) -> Doc:
    d = Doc(lang, figdir)
    d.meta = {"topic": sel["topic"], "snapshot": sel["snapshot"]["id"], "N": sel["snapshot"]["n_studies"],
              "version": version, "created": created, "sha": (res or {}).get("results_sha256", "")[:16]}
    if res is None:
        _empty(d, sel, lang)
        _selection(d, sel, None, lang)
        _warnings(d, sel, None, lang)
        return d
    b = res["blocks"]
    _summary(d, sel, res, lang)
    _selection(d, sel, res, lang)
    _production(d, b["production"], lang, res)
    _profile(d, b, lang)
    _funding(d, b["funding"], lang)
    _institutions(d, b["institutions"], lang)
    _investigators(d, b["investigators"], lang)
    _design(d, b["design"], b["transparency"], lang)
    _networks(d, b.get("networks", {}), lang)
    _thematic(d, b.get("thematic", {}), lang)
    _warnings(d, sel, res, lang)
    _methods(d, sel, res, lang, version)
    _annex(d, annex_csv, lang)
    _supplementary(d, res, lang)
    return d


def _why(why: str, lang: str) -> str:
    if why.startswith("palavra: "):
        return f"{L.ui(lang, 'why_word')}: {why[len('palavra: '):]}"
    return L.ui(lang, "why_species") if why == "mesma espécie" else why


def _empty(d: Doc, sel: dict[str, Any], lang: str) -> None:
    d.h(1, "s_summary")
    pend = sel["final"].get("pending_review", 0)
    if pend:
        d.p(L.t(lang, "pending_only", k=pend))
    else:
        d.p(L.t(lang, "empty", topic=sel["topic"], snapshot=sel["snapshot"]["id"], N=L.num(sel["snapshot"]["n_studies"],
                                                                                           lang, 0)))
    if sel.get("suggested_terms"):
        d.p(L.t(lang, "suggested", list=L.join([f"{x['term']} ({x['studies']})" for x in sel["suggested_terms"][:10]],
                                               lang)))
    rel = sel.get("related") or []
    if rel:
        d.h(2, "s_related")
        d.table(L.ui(lang, "s_related"), [L.ui(lang, "col_code"), L.ui(lang, "col_title"), L.ui(lang, "col_species"),
                                          L.ui(lang, "col_why")],
                [[{"text": r["vct_code"], "href": r["url"]}, r["title"],
                  ", ".join(L.cap(L.label(s, lang)) for s in r["species"]), _why(r["why"], lang)] for r in rel])


def _summary(d: Doc, sel: dict[str, Any], res: dict[str, Any], lang: str) -> None:
    b = res["blocks"]
    p = b["production"]
    d.h(1, "s_summary")
    sp = [r for r in b["profile"]["species"]["rows"] if r["topic_n"]]
    items = [L.t(lang, "n_found", n=p["n_topic"], topic=sel["topic"], share=L.pct(p["topic_share_of_registry"], lang),
                 N=L.num(p["n_registry"], lang, 0), snapshot=sel["snapshot"]["id"], y0=p["first_start_year"],
                 y1=p["last_start_year"]),
             L.t(lang, "species", list=L.join([f"{L.label(r['label'], lang)} (n = {r['topic_n']}; "
                                               f"{L.pct(r['topic_pct'], lang)})" for r in sp], lang)),
             _trend(p, lang)]
    ind = _row(b["funding"]["registry_funding_types"], "company")
    items.append(_cmp_sentence(ind, L.COMPARISON_NAMES[lang]["industry"], lang))
    items.append(_cmp_sentence(_row(b["institutions"]["multicenter"], "2+ institutions"),
                               L.COMPARISON_NAMES[lang]["multicenter"], lang))
    items.append(_cmp_sentence(_row(b["design"]["randomized"], "yes"), L.COMPARISON_NAMES[lang]["randomized"], lang))
    lead = b["institutions"]["lead_ranking"]
    if lead:
        items.append(L.t(lang, "lead_top", name=lead[0]["name"], k=lead[0]["studies"], pct=L.pct(lead[0]["share"], lang)))
    net = b.get("networks", {})
    tm = b.get("thematic", {}).get("thematic_map", {})
    if "themes" in tm:
        items.append(_tmap_sentence(tm, lang))
    elif "omitted" in net and "collaboration" not in net:
        items.append(_omitted(net, L.ui(lang, "s_networks"), lang))
    d.ul(items)
    d.p(L.t(lang, "cmp_note"), "note")


def _trend(p: dict[str, Any], lang: str) -> str:
    tc = p["trend_counts"]
    if tc.get("sen_slope") is None or not p.get("trend_years"):
        return L.t(lang, "trend_insufficient")
    phrase = {"increasing": "trend_up", "decreasing": "trend_down"}.get(tc["trend"], "trend_none")
    ci = tc.get("sen_ci95")
    return L.t(lang, "trend", a=p["trend_years"][0], b=p["trend_years"][1], phrase=L.t(lang, phrase),
               slope=L.num(tc["sen_slope"], lang, 2), ci=L.ci(*ci, lang, 2) if ci else "—")


def _selection(d: Doc, sel: dict[str, Any], res: dict[str, Any] | None, lang: str) -> None:
    spec = sel["spec"]
    d.h(1, "s_selection")
    d.p(L.t(lang, "terms_spec", terms=", ".join(f"“{x}”" for x in spec["terms"]),
            species=", ".join(L.label(s, lang) for s in spec.get("species") or []) or "—",
            fields=", ".join(spec["fields"])))
    c = sel["counts"]
    fin = sel["final"]
    d.p(L.t(lang, "flow", inc=c["included"], rev=c["review"], exc=c["excluded"], final=fin["n"],
            pending=fin.get("pending_review", 0)))
    if fin.get("included_by_source"):
        d.p(L.t(lang, "screening", by_source=", ".join(f"{k}: {v}" for k, v in fin["included_by_source"].items())))
    crit = spec.get("criteria") or {}
    d.ul([f"{x['id']}: {x['text']}" for k in ("inclusion", "exclusion") for x in crit.get(k, [])])


def _production(d: Doc, p: dict[str, Any], lang: str, res: dict[str, Any]) -> None:
    d.h(1, "s_production")
    fig = F.production(p["by_start_year"], lang, d.figdir) if d.figdir and p["by_start_year"] else None
    lab = d.figure(fig, L.ui(lang, "studies_per_year"),
                   ([L.ui(lang, "col_year"), L.ui(lang, "col_topic"), L.ui(lang, "col_baseline"),
                     L.ui(lang, "registry_share")],
                    [[r["year"], r["topic"], r["baseline"], L.pct(r["topic_share"], lang)] for r in p["by_start_year"]
                     if r["registry"]]))
    d.p(ref(_trend(p, lang), lab))
    d.p(L.t(lang, "recruiting", k=p["recruiting_now"]))
    dur = p["planned_duration_days"]
    hl = dur.get("hodges_lehmann") or {}
    if dur["topic"]["median"] is not None and hl.get("ci95"):
        d.p(L.t(lang, "duration", m=L.num(dur["topic"]["median"], lang, 0), q1=L.num(dur["topic"]["q1"], lang, 0),
                q3=L.num(dur["topic"]["q3"], lang, 0), bm=L.num(dur["baseline"]["median"], lang, 0),
                hl=L.num(hl["estimate"], lang, 0), ci=L.ci(*hl["ci95"], lang, 0)))
    d.table(L.ui(lang, "col_status"), _cmp_cols(lang), [_cmp_row(r, lang) for r in p["status"]["rows"]])


def _profile(d: Doc, b: dict[str, Any], lang: str) -> None:
    pr = b["profile"]
    d.h(1, "s_profile")
    titles = L.PROFILE_NAMES[lang]
    for fld, tab in pr.items():
        rows = [r for r in tab["rows"] if r["topic_n"]] or tab["rows"][:5]
        d.table(titles[fld], _cmp_cols(lang), [_cmp_row(r, lang) for r in rows])
    # forest plot of the headline comparisons
    items: list[tuple[str, float, float, float]] = []

    def add(tab: dict[str, Any], lab: str, name: str) -> None:
        r = _row(tab, lab)
        if r and r.get("diff_pp_ci95"):
            items.append((name, r["diff_pp"], *r["diff_pp_ci95"]))

    for r in [r for r in pr["species"]["rows"] if r["topic_n"]][:3]:
        add(pr["species"], r["label"], L.label(r["label"], lang))
    for r in [r for r in pr["primaryField"]["rows"] if r["topic_n"]][:3]:
        add(pr["primaryField"], r["label"], L.label(r["label"], lang))
    for r in [r for r in pr["interventionType"]["rows"] if r["topic_n"]][:4]:
        add(pr["interventionType"], r["label"], L.label(r["label"], lang))
    for lab in ("company", "foundation", "government", "institution"):
        add(b["funding"]["registry_funding_types"], lab, L.label(lab, lang))
    cn = L.COMPARISON_NAMES[lang]
    add(b["institutions"]["multicenter"], "2+ institutions", cn["multicenter"])
    add(b["design"]["randomized"], "yes", cn["randomized"])
    add(b["design"]["investigator_blinded"], "yes", cn["investigator_blinded"])
    add(b["transparency"]["results_posted"], "yes", cn["results_posted"])
    if items:
        d.h(2, "s_comparisons")
        fig = F.forest(items, lang, d.figdir) if d.figdir else None
        d.figure(fig, L.ui(lang, "fig_forest"),
                 ([L.ui(lang, "col_label"), L.ui(lang, "col_diff")],
                  [[i[0], f"{L.pp(i[1], lang)} ({L.ci(i[2], i[3], lang)})"] for i in items]))
        d.p(L.t(lang, "cmp_note"), "note")


def _funding(d: Doc, f: dict[str, Any], lang: str) -> None:
    d.h(1, "s_funding")
    d.table(L.ui(lang, "s_funding"), _cmp_cols(lang), [_cmp_row(r, lang) for r in f["registry_funding_types"]["rows"]])
    st = f["studies_with_funding_text"]
    d.p(L.t(lang, "funding_text", k=st["topic"], pct=L.pct(st["topic_pct"], lang)))
    top = f["top_funders"][:15]
    if top:
        types = {"company": L.label("company", lang), "foundation": L.label("foundation", lang),
                 "government": L.label("government", lang), "institution": L.label("institution", lang)}
        fig = F.hbars([(x["name"], x["studies"], x["type"]) for x in top], L.ui(lang, "col_studies"), d.figdir,
                      "fig_top_funders", legend=types) if d.figdir else None
        d.figure(fig, L.ui(lang, "col_funder"),
                 ([L.ui(lang, "col_funder"), L.ui(lang, "col_type"), L.ui(lang, "col_studies")],
                  [[x["name"], L.label(x["type"], lang), x["studies"]] for x in top]))
        d.p(L.t(lang, "top_funders", list=L.join([f"{x['name']} ({x['studies']})" for x in top[:5]], lang)))
    if f["industry_by_period"] and len(f["industry_by_period"]) > 1:
        d.p(L.t(lang, "industry_period", list=_period_list(f["industry_by_period"], lang)))


def _institutions(d: Doc, i: dict[str, Any], lang: str) -> None:
    d.h(1, "s_institutions")
    lead = i["lead_ranking"][:15]
    if lead:
        fig = F.hbars([(x["name"], x["studies"], "") for x in lead], L.ui(lang, "col_studies"), d.figdir,
                      "fig_lead_institutions") if d.figdir else None
        d.figure(fig, L.ui(lang, "col_inst"),
                 ([L.ui(lang, "col_inst"), L.ui(lang, "col_type"), L.ui(lang, "col_state"), L.ui(lang, "col_studies"),
                   L.ui(lang, "col_share"), "ROR"],
                  [[x["name"], L.label(x["type"], lang), x["state"], x["studies"], L.pct(x["share"], lang),
                    x.get("ror", "").rsplit("/", 1)[-1]] for x in lead]))
        d.p(L.t(lang, "lead_top", name=lead[0]["name"], k=lead[0]["studies"], pct=L.pct(lead[0]["share"], lang)))
    c = i["lead_concentration"]
    if c["topic"]["gini"] is not None:
        d.p(L.t(lang, "concentration", e=c["topic"]["entities"], g=L.num(c["topic"]["gini"], lang, 2),
                h=L.num(c["topic"]["hhi"], lang, 3), top5=L.pct(c["topic"]["top5_share"], lang),
                bg=L.num(c["baseline"]["gini"], lang, 2)))
    d.p(_cmp_sentence(_row(i["multicenter"], "2+ institutions"), L.COMPARISON_NAMES[lang]["multicenter"], lang))
    d.table(L.ui(lang, "col_type"), _cmp_cols(lang), [_cmp_row(r, lang) for r in i["lead_type"]["rows"] if r["topic_n"]])
    if i["states"]:
        d.p(L.t(lang, "states", list=L.join([f"{x['state']} ({x['studies']})" for x in i["states"][:8]], lang)))


def _investigators(d: Doc, inv: dict[str, Any], lang: str) -> None:
    d.h(1, "s_investigators")
    d.p(L.t(lang, "inv", d=inv["distinct_investigators"], m=L.num(inv["per_study"]["topic"]["median"], lang, 0)))
    lk = inv["lotka"]
    d.p(L.t(lang, "lotka", e=L.num(lk["exponent"], lang, 2), ks=L.num(lk["ks"], lang, 3)) if lk.get("exponent")
        else L.t(lang, "lotka_none"))
    d.table(L.ui(lang, "s_investigators"), [L.ui(lang, "col_name"), L.ui(lang, "col_studies")],
            [[x["name"], x["studies"]] for x in inv["top"][:10]], note=L.t(lang, "inv_note"))


def _design(d: Doc, de: dict[str, Any], tr: dict[str, Any], lang: str) -> None:
    d.h(1, "s_design")
    cn = L.COMPARISON_NAMES[lang]
    d.ul([_cmp_sentence(_row(de[k], "yes"), cn[k], lang) for k in ("randomized", "investigator_blinded",
                                                                  "owner_blinded")])
    if len(de["randomized_by_period"]) > 1:
        d.p(L.t(lang, "random_period", list=_period_list(de["randomized_by_period"], lang)))
    d.p(L.t(lang, "outcomes", p=L.num(de["primary_outcomes"]["topic"]["median"], lang, 0),
            s=L.num(de["secondary_outcomes"]["topic"]["median"], lang, 0)))
    d.table(L.ui(lang, "s_design"), _cmp_cols(lang),
            [_cmp_row(r, lang) for r in de["outcome_classes"]["rows"] if r["topic_n"]])
    d.p(L.t(lang, "design_note"), "note")
    d.h(1, "s_transparency")
    d.p(_cmp_sentence(_row(tr["results_posted"], "yes"), cn["results_posted"], lang))


def _tmap_sentence(tm: dict[str, Any], lang: str) -> str:
    parts = []
    for q in ("motor", "basic", "niche", "emerging_or_declining"):
        th = [t["label"] for t in tm["themes"] if t["quadrant"] == q]
        if th:
            parts.append(f"{L.ui(lang, q)} — {'; '.join(th)}")
    return L.t(lang, "tmap", list=" | ".join(parts))


def _networks(d: Doc, net: dict[str, Any], lang: str) -> None:
    d.h(1, "s_networks")
    if "collaboration" not in net:
        d.p(_omitted(net, L.ui(lang, "s_networks"), lang))
        return
    for k in ("collaboration", "funder_institution", "terms"):
        r = net[k]
        name = L.ui(lang, k)
        d.h(2, f"{L.ui(lang, 'network')}: {name}", raw=True)
        if "omitted" in r:
            d.p(_omitted(r, f"{L.ui(lang, 'network')}: {name}", lang))
            continue
        fig = F.network(r, lang, d.figdir, f"fig_network_{k}") if d.figdir else None
        lab = d.figure(fig, f"{L.ui(lang, 'network')}: {name}",
                       ([L.ui(lang, "col_name"), L.ui(lang, "col_n"), L.ui(lang, "col_cluster"), "x", "y",
                         L.ui(lang, "col_mean_year")],
                        [[nd["label"] + (f" ({L.ui(lang, nd['kind'] + '_kind')})" if nd.get("kind") else ""),
                          nd["occurrences"], nd["cluster"], nd["x"], nd["y"], L.year(nd["mean_start_year"], lang)]
                         for nd in r["nodes"]]))
        sens = r["sensitivity"]
        d.p(ref(L.t(lang, "net", name=name, n=r["nodes_in_map"], e=r["edges_in_map"],
                share=L.pct(r["share_of_studies_in_map"], lang), k=r["clustering"]["clusters"],
                r=L.num(r["clustering"]["resolution"], lang, 2), ari=L.num(sens["ari_mean"], lang, 2)), lab))
        if not sens["stable"]:
            d.p(L.t(lang, "net_unstable"), "note")
        if k == "collaboration" and r.get("studies_left_out_too_many_institutions"):
            d.p(L.t(lang, "net_left_out", k=len(r["studies_left_out_too_many_institutions"]),
                    m=net["parameters"]["max_items_per_study"]), "note")
        if k == "terms":
            d.p(L.t(lang, "excluded_terms", list=", ".join(net.get("excluded_terms", []))), "note")
            if d.figdir:
                d.figure(F.network(r, lang, d.figdir, "fig_network_terms_overlay", overlay=True),
                         f"{L.ui(lang, 'network')}: {name} — {L.ui(lang, 'fig_mean_year')}")
        d.table(f"{L.ui(lang, 'network')}: {name} — {L.ui(lang, 'col_cluster')}",
                [L.ui(lang, "col_cluster"), L.ui(lang, "col_size"), L.ui(lang, "col_studies"), L.ui(lang, "col_top"),
                 L.ui(lang, "col_mean_year"), L.ui(lang, "col_industry")],
                [[c["cluster"], c["size"], c["studies"], "; ".join(c["top_items"]), L.year(c["mean_start_year"], lang),
                  L.pct(c["industry_share"], lang)] for c in r["clusters"]])


def _thematic(d: Doc, th: dict[str, Any], lang: str) -> None:
    if not th:
        return
    d.h(1, "s_thematic")
    an = L.ANALYSIS_NAMES[lang]
    tm = th.get("thematic_map", {})
    d.h(2, an["thematic_map"], raw=True)
    if "themes" in tm:
        fig = F.thematic_map(tm, lang, d.figdir) if d.figdir else None
        lab = d.figure(fig, an["thematic_map"])
        d.p(ref(_tmap_sentence(tm, lang), lab))
        d.table(an["thematic_map"], [L.ui(lang, "col_theme"), L.ui(lang, "col_top"), L.ui(lang, "col_studies"),
                                     L.ui(lang, "col_centrality"), L.ui(lang, "col_density"),
                                     L.ui(lang, "col_quadrant")],
                [[t["theme"], "; ".join(t["terms"][:6]), t["studies"], L.num(t["centrality"], lang, 2),
                  L.num(t["density"], lang, 1), L.ui(lang, t["quadrant"])] for t in tm["themes"]])
    elif "omitted" in tm:
        d.p(_omitted(tm, an["thematic_map"], lang))
    ev = th.get("evolution", {})
    d.h(2, an["evolution"], raw=True)
    if ev.get("global_themes_by_period"):
        gt = ev["global_themes_by_period"]
        fig = F.themes_by_period(gt, lang, d.figdir) if d.figdir else None
        n = d.next_fig()
        d.figure(fig, an["evolution"],
                 ([L.ui(lang, "col_theme"), L.ui(lang, "col_period"), L.ui(lang, "col_share"), L.ui(lang, "col_ci")],
                  [[g["label"], x["period"], f"{L.pct(x['pct'], lang)} ({x['k']}/{x['n']})",
                    L.ci(*x["ci95"], lang, 1, 100) if x["ci95"] else "—"] for g in gt for x in g["periods"]]))
        d.p(L.t(lang, "tbp", fig=n if fig else "—"))
    elif "omitted" in ev:
        d.p(_omitted(ev, an["evolution"], lang))
    if ev.get("links"):
        d.table(an["evolution"], [L.ui(lang, "col_period"), L.ui(lang, "col_theme"), L.ui(lang, "col_period"),
                                  L.ui(lang, "col_theme"), "inclusion"],
                [[x["from_period"], x["from_theme"], x["to_period"], x["to_theme"], L.num(x["inclusion"], lang, 2)]
                 for x in ev["links"]])
    tt = th.get("trend_topics", {})
    d.h(2, an["trend_topics"], raw=True)
    if "terms" in tt:
        recent = sorted(tt["terms"], key=lambda r: (-r["year_median"], -r["studies"]))[:6]
        d.p(L.t(lang, "trend_topics", list=L.join([f"{r['term']} ({L.year(r['year_median'], lang)})" for r in recent],
                                                  lang)))
        d.table(an["trend_topics"], [L.ui(lang, "col_term"), L.ui(lang, "col_studies"), L.ui(lang, "col_q")],
                [[r["term"], r["studies"], (f"{L.year(r['year_q1'], lang)}–{L.year(r['year_median'], lang)}–"
                                           f"{L.year(r['year_q3'], lang)}")] for r in tt["terms"]])
    elif "omitted" in tt:
        d.p(_omitted(tt, an["trend_topics"], lang))
    cs = th.get("conceptual_structure", {})
    d.h(2, an["conceptual_structure"], raw=True)
    if "coordinates" in cs:
        fig = F.conceptual(cs, lang, d.figdir) if d.figdir else None
        lab = d.figure(fig, an["conceptual_structure"],
                       ([L.ui(lang, "col_term"), "dim 1", "dim 2", L.ui(lang, "col_cluster")],
                        [[c["term"], c["dim1"], c["dim2"], c["cluster"]] for c in cs["coordinates"]]))
        bz = cs["inertia_dim1_dim2_benzecri"]
        raw = cs["inertia_dim1_dim2_raw"]
        d.p(ref(L.t(lang, "mca", t=cs["terms"], s=cs["studies"], raw=L.pct(raw[0] + raw[1], lang),
                bz=L.pct(bz[0] + bz[1], lang), k=cs["k"], sil=L.num(cs["silhouette"], lang, 2)), lab))
    elif "omitted" in cs:
        d.p(_omitted(cs, an["conceptual_structure"], lang))
    tf = th.get("three_field", {})
    d.h(2, an["three_field"], raw=True)
    if "omitted" in tf:
        d.p(_omitted(tf, an["three_field"], lang))
    else:
        for name, r in tf.items():
            if not r.get("links"):
                continue
            fields = L.join([L.FIELD_NAMES[lang][f] for f in r["fields"]], lang)
            fig = F.three_field(r, lang, d.figdir, f"fig_three_field_{name}") if d.figdir else None
            n = d.next_fig()
            d.figure(fig, f"{an['three_field']}: {fields}",
                     (["", "", "", "", L.ui(lang, "col_studies")],
                      [[L.FIELD_NAMES[lang][x["from_field"]], L.label(x["from"], lang),
                        L.FIELD_NAMES[lang][x["to_field"]], L.label(x["to"], lang), x["studies"]] for x in r["links"]]))
            d.p(L.t(lang, "three_field", fields=fields, fig=n if fig else "—"))


def _warnings(d: Doc, sel: dict[str, Any], res: dict[str, Any] | None, lang: str) -> None:
    d.h(1, "s_warnings")
    items = [L.WARN[lang]["registry_scope"]]
    seen = set()
    sel_w = [{**w, "params": {"n": sel["final"]["n"]}} for w in sel.get("warnings") or []
             if not (res and w["code"] == "small_topic")]
    for w in (res["warnings"] if res else []) + sel_w:
        txt = warning_text(w, lang)
        if txt not in seen:
            seen.add(txt)
            items.append(txt)
    if res and "collaboration" in res["blocks"].get("networks", {}):
        items.append(L.WARN[lang]["network_params"])
    d.ul(items)


def _methods(d: Doc, sel: dict[str, Any], res: dict[str, Any], lang: str, version: str) -> None:
    d.h(1, "s_methods")
    inp = res["inputs"]
    net = res["parameters"].get("networks") or {}
    from ..analysis import networks as N

    for para in L.TEXT[lang]["methods"]:
        d.p(para.format(snapshot=sel["snapshot"]["id"], N=L.num(sel["snapshot"]["n_studies"], lang, 0),
                        norm=inp["normalization_version"][:12], res=L.num(net.get("resolution", 1.0), lang, 2),
                        min_studies=N.MIN_STUDIES, version=version, aversion=inp["analysis_version"],
                        sha=res["results_sha256"][:16]))
    rows = [["snapshot", f"{inp['snapshot_id']} (studies.csv {inp['snapshot_studies_sha256'][:12]})"],
            ["spec_hash", inp["selection_spec_hash"]], ["normalization", inp["normalization_version"][:12]],
            ["periods", "; ".join(f"{a}–{b}" for a, b in res["parameters"]["periods"])],
            ["results_sha256", res["results_sha256"]]]
    rows += [[f"networks.{k}", str(v)] for k, v in sorted(net.items())]
    d.table(L.ui(lang, "s_methods"), [L.ui(lang, "col_param"), L.ui(lang, "col_value")], rows)
    d.h(2, "s_references")
    d.ul(L.REFERENCES)


def _annex(d: Doc, path: Path | None, lang: str) -> None:
    if not path or not path.exists():
        return
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    d.h(1, "s_annex")
    d.table(L.ui(lang, "s_annex"),
            [L.ui(lang, "col_code"), L.ui(lang, "col_title"), L.ui(lang, "col_year"), L.ui(lang, "col_status"),
             L.ui(lang, "col_species"), L.ui(lang, "col_inst")],
            [[{"text": r["vct_code"], "href": r["url"]}, r["title"], r["start_year"], L.label(r["status"], lang),
              "; ".join(L.cap(L.label(s, lang)) for s in r["species"].split("; ") if s), r["lead_institution"]]
             for r in sorted(rows, key=lambda r: (r["start_year"], r["vct_code"]))])


def _supplementary(d: Doc, res: dict[str, Any], lang: str) -> None:
    from ..analysis import _comparisons

    rows = _comparisons(res["blocks"])
    d.h(1, "s_supp")
    d.table(L.ui(lang, "s_comparisons"),
            [L.ui(lang, "col_analysis"), L.ui(lang, "col_label"), L.ui(lang, "col_n"), L.ui(lang, "col_topic"),
             L.ui(lang, "col_baseline"), L.ui(lang, "col_diff"), L.ui(lang, "col_p"), L.ui(lang, "col_q_bh")],
            [[f"{r['block']}.{r['analysis']}", L.label(r["label"], lang), r["topic_n"], L.pct(r["topic_pct"], lang),
              L.pct(r["baseline_pct"], lang),
              f"{L.pp(r['diff_pp'], lang)} ({L.ci(*r['diff_pp_ci95'], lang) if r.get('diff_pp_ci95') else '—'})",
              L.num(r["p"], lang, 4), L.num(r["q_bh"], lang, 4)] for r in rows], supp="S1")
