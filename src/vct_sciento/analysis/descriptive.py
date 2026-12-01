"""Descriptive scientometric blocks for a topic, each compared with the rest of the registry (baseline).

Reporting policy (decided 2026-12-01, for publication): the primary result of every comparison is an effect size
with a 95% confidence interval — difference in percentage points (Newcombe hybrid score CI), Hodges-Lehmann
shift for numeric variables, Sen's slope for trends. The registry is a census; the intervals are read under a
superpopulation view (the registered trials as one realization of the process that generates them). P-values
(Fisher exact, Mann-Whitney, Mann-Kendall) with Benjamini-Hochberg adjustment within each table are kept as
secondary information for tables and supplementary material, never as the basis of the text.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any

from . import stats as S
from .data import Dataset, person_key

Getter = Callable[[str], Iterable[str]]


# --------------------------------------------------------------------------- helpers
def compare(ds: Dataset, getter: Getter, *, top: int | None = None, among: Callable[[str], bool] | None = None,
            ) -> dict[str, Any]:
    """Share of studies with each label (multi-label), topic vs baseline, with Wilson CI and Fisher test."""
    topic = [c for c in ds.topic if among is None or among(c)]
    base = [c for c in ds.baseline if among is None or among(c)]
    tc, bc = Counter(), Counter()
    for c in topic:
        tc.update(set(getter(c)))
    for c in base:
        bc.update(set(getter(c)))
    labels = sorted(set(tc) | set(bc), key=lambda lab: (-tc[lab], -bc[lab], lab))
    if top:
        labels = [lab for lab in labels if tc[lab]][:top] or labels[:top]
    rows = []
    for lab in labels:
        a, c = tc[lab], bc[lab]
        p = S.fisher_exact(a, len(topic) - a, c, len(base) - c) if topic and base else None
        rows.append({"label": lab, "topic_n": a, "topic_pct": S.r4(a / len(topic)) if topic else None,
                     "topic_ci95": S.wilson(a, len(topic)), "baseline_n": c,
                     "baseline_pct": S.r4(c / len(base)) if base else None,
                     "diff_pp": S.r4((a / len(topic) - c / len(base)) * 100) if topic and base else None,
                     "diff_pp_ci95": ([S.r4(v * 100) for v in ci] if topic and base and
                                      (ci := S.newcombe_diff(a, len(topic), c, len(base))) else None),
                     "p": S.r4(p) if p is not None else None})
    for r, q in zip(rows, S.bh([r["p"] for r in rows]), strict=True):
        r["q_bh"] = q
    return {"topic_n_studies": len(topic), "baseline_n_studies": len(base), "rows": rows}


def flag(ds: Dataset, col: str) -> Getter:
    return lambda c: ["yes"] if ds.studies[c][col] == "true" else ["no"]


def year(ds: Dataset, c: str) -> int | None:
    y = ds.studies[c]["start_year"]
    return int(y) if y else None


def by_period(ds: Dataset, per: list[list[int]], getter: Callable[[str], bool]) -> list[dict[str, Any]]:
    out = []
    for lo, hi in per:
        codes = [c for c in ds.topic if (y := year(ds, c)) and lo <= y <= hi]
        k = sum(1 for c in codes if getter(c))
        out.append({"period": f"{lo}–{hi}", "n": len(codes), "k": k,
                    "pct": S.r4(k / len(codes)) if codes else None, "ci95": S.wilson(k, len(codes))})
    return out


def numeric(ds: Dataset, value: Callable[[str], float | None]) -> dict[str, Any]:
    t = [v for c in ds.topic if (v := value(c)) is not None]
    b = [v for c in ds.baseline if (v := value(c)) is not None]
    return {"topic": S.quantiles(t), "baseline": S.quantiles(b), "hodges_lehmann": S.hodges_lehmann(t, b),
            "mann_whitney": S.mann_whitney(t, b)}


# --------------------------------------------------------------------------- blocks
def production(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    cur = ctx["snapshot_year"]
    ty = Counter(y for c in ds.topic if (y := year(ds, c)))
    by = Counter(y for c in ds.baseline if (y := year(ds, c)))
    years = sorted(set(ty) | set(by))
    lo = min(ty) if ty else None
    rows = [{"year": y, "topic": ty[y], "baseline": by[y], "registry": ty[y] + by[y],
             "topic_share": S.r4(ty[y] / (ty[y] + by[y])) if ty[y] + by[y] else None,
             "incomplete_year": y == cur}
            for y in (range(years[0], years[-1] + 1) if years else [])]
    complete = [r for r in rows if lo and lo <= r["year"] < cur]
    reg = Counter(2000 + int(c[3:5]) for c in ds.topic)
    status = compare(ds, lambda c: [ds.studies[c]["status"]])
    dur = numeric(ds, lambda c: float(ds.studies[c]["duration_days"]) if ds.studies[c]["duration_days"] else None)
    return {
        "n_topic": len(ds.topic), "n_registry": len(ds.studies),
        "topic_share_of_registry": S.r4(len(ds.topic) / len(ds.studies)),
        "first_start_year": lo, "last_start_year": max(ty) if ty else None,
        "by_start_year": rows,
        "by_registration_year": [{"year": y, "topic": reg[y]} for y in sorted(reg)],
        "trend_counts": S.mann_kendall([r["topic"] for r in complete]),
        "trend_share": S.mann_kendall([r["topic_share"] or 0.0 for r in complete]),
        "trend_years": [complete[0]["year"], complete[-1]["year"]] if complete else None,
        "start_year": numeric(ds, lambda c: year(ds, c)),
        "planned_duration_days": dur,
        "status": status,
        "recruiting_now": sum(1 for c in ds.topic if ds.studies[c]["status"] == "RECRUITING"),
        "legacy_ahsd": compare(ds, flag(ds, "legacy_ahsd")),
    }


def profile(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for fld, top in (("species", None), ("primaryField", None), ("subfield", 20), ("interventionType", None),
                     ("financialIncentive", None)):
        out[fld] = compare(ds, lambda c, f=fld: ds.labels(c, f), top=top)
    return out


INDUSTRY = {"company"}


def funding(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    has_text = lambda c: bool(ds.studies[c]["funding_sources"].strip())
    top = Counter()
    names = {}
    for c in ds.topic:
        for f in {r["funder_id"]: r for r in ds.funders.get(c, [])}.values():
            top[f["funder_id"]] += 1
            names[f["funder_id"]] = (f["name"], f["type"], f["curated"])
    with_text = sum(1 for c in ds.topic if has_text(c))
    return {
        "registry_funding_types": compare(ds, lambda c: sorted(ds.funding_types.get(c, set())) or ["not reported"]),
        "funder_types_in_text": compare(ds, lambda c: [r["type"] for r in ds.funders.get(c, [])], among=has_text),
        "studies_with_funding_text": {"topic": with_text, "topic_pct": S.r4(with_text / len(ds.topic))},
        "top_funders": [{"funder_id": fid, "name": names[fid][0], "type": names[fid][1],
                         "curated": names[fid][2] == "true", "studies": n,
                         "pct_of_studies_with_text": S.r4(n / with_text) if with_text else None}
                        for fid, n in sorted(top.items(), key=lambda x: (-x[1], x[0]))[:20]],
        "industry_by_period": by_period(ds, ctx["periods"],
                                        lambda c: bool(ds.funding_types.get(c, set()) & INDUSTRY)),
    }


def institutions(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    lead = Counter()
    info = {}
    for c in ds.topic:
        r = ds.lead.get(c)
        if r and r["inst_id"]:
            lead[r["inst_id"]] += 1
            info[r["inst_id"]] = r
    base_lead = Counter(r["inst_id"] for c in ds.baseline if (r := ds.lead.get(c)) and r["inst_id"])
    site_count = Counter()
    site_info = {}
    for c in ds.topic:
        for r in {s["inst_id"]: s for s in ds.site_inst.get(c, []) if s["inst_id"]}.values():
            site_count[r["inst_id"]] += 1
            site_info[r["inst_id"]] = r
    n = len(ds.topic)
    states, countries = Counter(), Counter()
    for c in ds.topic:
        states.update({f"{s['country'] or '?'}-{s['state']}" for s in ds.sites.get(c, []) if s["state"]})
        countries.update({s["country"] or "unknown" for s in ds.sites.get(c, [])})
    n_inst = lambda c: len({s["inst_id"] for s in ds.site_inst.get(c, []) if s["inst_id"]})
    return {
        "lead_ranking": [{"inst_id": k, "name": info[k]["name"], "type": info[k]["type"], "state": info[k]["state"],
                          "ror": ds.ror.get(k, ""), "curated": info[k]["curated"] == "true", "studies": v, "share": S.r4(v / n)}
                         for k, v in sorted(lead.items(), key=lambda x: (-x[1], x[0]))[:20]],
        "lead_type": compare(ds, lambda c: [ds.lead[c]["type"] or "unresolved"] if c in ds.lead else ["unresolved"]),
        "lead_concentration": {"topic": S.concentration(list(lead.values())),
                               "baseline": {k: v for k, v in S.concentration(list(base_lead.values())).items()
                                            if k != "lorenz"}},
        "site_ranking": [{"inst_id": k, "name": site_info[k]["name"], "type": site_info[k]["type"],
                          "network": site_info[k]["network"], "ror": ds.ror.get(k, ""), "studies": v, "share": S.r4(v / n)}
                         for k, v in sorted(site_count.items(), key=lambda x: (-x[1], x[0]))[:20]],
        "multicenter": compare(ds, lambda c: ["2+ institutions" if n_inst(c) >= 2 else "1 or none"]),
        "institutions_per_study": numeric(ds, lambda c: float(n_inst(c))),
        "corporate_network_site": compare(ds, lambda c: ["yes"] if any(s["network"] for s in ds.site_inst.get(c, []))
                                          else ["no"]),
        "countries": [{"country": k, "studies": v} for k, v in sorted(countries.items(), key=lambda x: (-x[1], x[0]))],
        "states": [{"state": k, "studies": v} for k, v in sorted(states.items(), key=lambda x: (-x[1], x[0]))],
    }


def investigators(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    prod, shown = Counter(), {}
    for c in ds.topic:
        for name in {person_key(n): n for n in ds.investigators.get(c, [])}.items():
            prod[name[0]] += 1
            shown.setdefault(name[0], name[1])
    return {
        "distinct_investigators": len(prod),
        "per_study": numeric(ds, lambda c: float(len(ds.investigators.get(c, [])))),
        "top": [{"name": shown[k], "studies": v} for k, v in sorted(prod.items(), key=lambda x: (-x[1], x[0]))[:15]],
        "lotka": S.lotka(list(prod.values())),
        "note": "Identity = name as written in the registry (no ORCID); homonyms and name variants are not resolved.",
    }


def _words(text: str) -> float:
    return float(len(re.findall(r"\w+", text or "")))


def design(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    oc = lambda c, kind: [r for r in ds.outcomes.get(c, []) if r["kind"] == kind]
    return {
        "randomized": compare(ds, flag(ds, "randomized")),
        "investigator_blinded": compare(ds, flag(ds, "investigator_blinded")),
        "owner_blinded": compare(ds, flag(ds, "owner_blinded")),
        "randomized_by_period": by_period(ds, ctx["periods"], lambda c: ds.studies[c]["randomized"] == "true"),
        "primary_outcomes": numeric(ds, lambda c: float(len(oc(c, "primary")))),
        "secondary_outcomes": numeric(ds, lambda c: float(len(oc(c, "secondary")))),
        "outcome_classes": compare(ds, lambda c: sorted({k for r in ds.outcomes.get(c, [])
                                                         for k in r["classes"].split(";") if k})),
        "inclusion_criteria_words": numeric(ds, lambda c: _words(ds.studies[c]["inclusion_criteria"]) or None),
        "exclusion_criteria_words": numeric(ds, lambda c: _words(ds.studies[c]["exclusion_criteria"]) or None),
    }


def transparency(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    results = lambda c: ds.studies[c]["has_results"] == "true" or bool(ds.studies[c]["results_text"].strip())
    completed = lambda c: ds.studies[c]["status"].startswith("COMPLETED")
    return {
        "results_posted": compare(ds, lambda c: ["yes" if results(c) else "no"]),
        "results_posted_among_completed": compare(ds, lambda c: ["yes" if results(c) else "no"], among=completed),
        "results_by_period": by_period(ds, ctx["periods"], results),
        "enrollment_finished": compare(ds, flag(ds, "enrollment_finished")),
        "note": "Publications are not tracked: transparency is measured by results posted in the registry only.",
    }


def terms(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    """Most frequent normalized terms (keywords + diagnosis) — the input of the phase-5 thematic analyses."""
    tc = Counter()
    for c in ds.topic:
        tc.update({r["term"] for r in ds.terms.get(c, [])})
    return {"distinct": len(tc), "top": [{"term": k, "studies": v} for k, v in
                                         sorted(tc.items(), key=lambda x: (-x[1], x[0]))[:30]]}


BLOCKS: dict[str, Callable[[Dataset, dict[str, Any]], dict[str, Any]]] = {
    "production": production, "profile": profile, "funding": funding, "institutions": institutions,
    "investigators": investigators, "design": design, "transparency": transparency, "terms": terms,
}


def warnings(ds: Dataset, ctx: dict[str, Any]) -> list[dict[str, str]]:
    n = len(ds.topic)
    out = []
    if n < 5:
        out.append({"code": "tiny_topic", "params": {"n": n}, "message": f"Só {n} estudos: o relatório deve ser um perfil descritivo "
                                                     "com a tabela dos estudos; comparações têm pouca informação."})
    elif n < 20:
        out.append({"code": "small_topic", "params": {"n": n}, "message": f"{n} estudos: proporções têm intervalos largos; tendências "
                                                      "e análises por período ficam limitadas."})
    cov = {
        "funding_sources": sum(1 for c in ds.topic if ds.studies[c]["funding_sources"].strip()),
        "keywords": sum(1 for c in ds.topic if ds.terms.get(c) and any(r["source"] == "keyword"
                                                                       for r in ds.terms[c])),
        "sites": sum(1 for c in ds.topic if ds.sites.get(c)),
        "outcomes": sum(1 for c in ds.topic if ds.outcomes.get(c)),
    }
    for k, v in cov.items():
        if n and v / n < 0.8:
            out.append({"code": f"coverage_{k}", "params": {"field": k, "k": v, "n": n}, "message": f"{k} preenchido em {v}/{n} estudos ({v / n:.0%})."})
    legacy = sum(1 for c in ds.topic if ds.studies[c]["legacy_ahsd"] == "true")
    if legacy:
        out.append({"code": "legacy", "params": {"k": legacy, "n": n}, "message": (
            f"{legacy} estudos ({legacy / n:.0%}) vêm da migração do antigo AVMA Animal Health Studies Database "
            "(VCT16…); o ano de registro deles não é o ano real de cadastro.")})
    out.append({"code": "not_reported", "params": {}, "message": (
        "randomized/blinded = false pode significar 'não informado'; grupo controle e tipo de estudo estão vazios "
        "no registro inteiro e não são analisados.")})
    if any(year(ds, c) == ctx["snapshot_year"] for c in ds.topic):
        out.append({"code": "incomplete_year", "params": {"year": ctx["snapshot_year"]}, "message": (
            f"{ctx['snapshot_year']} está incompleto no snapshot e fica fora das tendências.")})
    if len(ctx["periods"]) < 2:
        out.append({"code": "single_period", "params": {}, "message": "Estudos insuficientes para comparar períodos."})
    for w in ds.norm_manifest.get("warnings", []):
        out.append({"code": "normalization", "params": {}, "message": w})
    return out
