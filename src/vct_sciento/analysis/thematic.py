"""Thematic structure of a topic (methodological reference: Bibliometrix, VOSviewer; no export to them).

- Thematic map: themes = Leiden clusters of the term co-occurrence network; Callon centrality and density on the
  equivalence index e_ij = c_ij^2 / (c_i c_j) (Callon et al. 1991; Cobo et al. 2011; Aria & Cuccurullo 2017):
  centrality = 10 * sum of e_ij to terms outside the theme, density = 100 * sum of e_ij inside / theme size.
  Quadrants split at the median of the themes: motor (high, high), niche (low centrality, high density),
  emerging or declining (low, low), basic (high centrality, low density).
- Thematic evolution: one thematic map per period, themes of consecutive periods linked by the inclusion index
  |A ∩ B| / min(|A|, |B|) (Cobo et al. 2011) and Jaccard.
- Trend topics: first quartile, median and third quartile of the start years of each term's studies.
- Conceptual structure: multiple correspondence analysis of the study × term presence table, then k-means on
  the term coordinates (2 dimensions), k chosen by mean silhouette.
- Three-field: flows between the top items of three fields (funder → lead institution → sub-field;
  intervention type → outcome class → species), counted in studies.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from itertools import combinations, pairwise
from typing import Any

import numpy as np

from . import networks as N
from . import stats as S
from .data import Dataset

MIN_THEMES = 3
MIN_MCA_TERMS = 8
MIN_THREE_FIELD = 5
THREE_FIELD_TOP = 10
KMEANS_MAX_K = 6


# --------------------------------------------------------------------------- thematic map
def theme_map(sets: dict[str, set[str]], net: dict[str, Any]) -> dict[str, Any]:
    items = [nd["id"] for nd in net["nodes"]]
    cl = {nd["id"]: nd["cluster"] for nd in net["nodes"]}
    keep = set(items)
    occ: Counter = Counter()
    co: Counter = Counter()
    for its in sets.values():
        its = sorted(its & keep)
        occ.update(its)
        co.update(combinations(its, 2))
    e = {p: c * c / (occ[p[0]] * occ[p[1]]) for p, c in co.items()}
    themes = []
    for k in range(1, max(cl.values()) + 1):
        mem = sorted((i for i in items if cl[i] == k), key=lambda i: (-occ[i], i))
        inside = sum(v for (a, b), v in e.items() if cl[a] == k and cl[b] == k)
        outside = sum(v for (a, b), v in e.items() if (cl[a] == k) != (cl[b] == k))
        studies = sum(1 for its in sets.values() if its & set(mem))
        themes.append({"theme": k, "label": " / ".join(mem[:3]), "terms": mem, "size": len(mem),
                       "studies": studies, "occurrences": sum(occ[i] for i in mem),
                       "centrality": S.r4(10 * outside), "density": S.r4(100 * inside / len(mem))})
    if len(themes) < MIN_THEMES:
        return S.omit("few_themes", f"só {len(themes)} temas (mínimo {MIN_THEMES}) para posicionar no mapa.",
                      themes=len(themes), min=MIN_THEMES)
    mc = float(np.median([t["centrality"] for t in themes]))
    md = float(np.median([t["density"] for t in themes]))
    for t in themes:
        hc, hd = t["centrality"] >= mc, t["density"] >= md
        t["quadrant"] = {(True, True): "motor", (False, True): "niche", (False, False): "emerging_or_declining",
                         (True, False): "basic"}[(hc, hd)]
    return {"themes": themes, "median_centrality": S.r4(mc), "median_density": S.r4(md),
            "note": "Temas = clusters Leiden da rede de termos; limites dos quadrantes = medianas dos temas."}


# --------------------------------------------------------------------------- evolution
def themes_by_period(ds: Dataset, ctx: dict[str, Any], net: dict[str, Any]) -> list[dict[str, Any]]:
    """Share of each period's studies that carry a term of each global theme (cluster of the whole-topic term
    network): robust to sparse keywords, where per-period maps are not viable."""
    yr, _ = N.study_overlays(ds)
    sets = N.term_sets(ds, ds.topic, ctx["network_params"])
    out = []
    for cl in net["clusters"]:
        terms = {nd["id"] for nd in net["nodes"] if nd["cluster"] == cl["cluster"]}
        row: dict[str, Any] = {"theme": cl["cluster"], "label": " / ".join(cl["top_items"][:3]), "periods": []}
        for lo, hi in ctx["periods"]:
            codes = [c for c in ds.topic if (y := yr.get(c)) and lo <= y <= hi]
            k = sum(1 for c in codes if sets[c] & terms)
            row["periods"].append({"period": f"{lo}–{hi}", "n": len(codes), "k": k,
                                   "pct": S.r4(k / len(codes)) if codes else None, "ci95": S.wilson(k, len(codes))})
        out.append(row)
    return out


def evolution(ds: Dataset, ctx: dict[str, Any], net: dict[str, Any]) -> dict[str, Any]:
    p = ctx["network_params"]
    yr, ind = N.study_overlays(ds)
    periods = ctx["periods"]
    if len(periods) < 2:
        return S.omit("few_periods", "menos de 2 períodos com estudos suficientes.", periods=len(periods))
    global_themes = themes_by_period(ds, ctx, net) if "nodes" in net else None
    maps = []
    for lo, hi in periods:
        codes = [c for c in ds.topic if (y := yr.get(c)) and lo <= y <= hi]
        sets = N.term_sets(ds, codes, p)
        net = N.build("terms", sets, labels={}, counting="full", min_occ=2, params=p, seed=p["seed"],
                      study_year=yr, study_industry=ind)
        entry: dict[str, Any] = {"period": f"{lo}–{hi}", "studies": len(codes)}
        if "omitted" in net:
            entry.update({k: v for k, v in net.items() if k.startswith("omitted")})
        else:
            tm = theme_map(sets, net)
            entry.update(tm)
            if "omitted" in tm:  # still keep the clusters as themes for the evolution links
                entry["themes_for_links"] = [{"theme": c["cluster"], "label": " / ".join(c["top_items"][:3]),
                                              "terms": [nd["id"] for nd in net["nodes"] if nd["cluster"] == c["cluster"]]}
                                             for c in net["clusters"]]
        maps.append(entry)
    usable = [m for m in maps if m.get("themes") or m.get("themes_for_links")]
    if len(usable) < 2:
        return {"global_themes_by_period": global_themes, "periods": maps,
                "period_maps_omitted": "menos de 2 períodos com rede de termos viável; mostrada só a "
                                       "distribuição dos temas globais por período."}
    links = []
    for a, b in pairwise(maps):
        ta, tb = a.get("themes") or a.get("themes_for_links") or [], b.get("themes") or b.get("themes_for_links") or []
        for x in ta:
            for y in tb:
                inter = set(x["terms"]) & set(y["terms"])
                if inter:
                    links.append({"from_period": a["period"], "from_theme": x["label"], "to_period": b["period"],
                                  "to_theme": y["label"], "shared_terms": sorted(inter),
                                  "inclusion": S.r4(len(inter) / min(len(x["terms"]), len(y["terms"]))),
                                  "jaccard": S.r4(len(inter) / len(set(x["terms"]) | set(y["terms"])))})
    return {"global_themes_by_period": global_themes, "periods": maps, "links": links,
            "min_occurrences_per_period": 2}


# --------------------------------------------------------------------------- trend topics
def trend_topics(ds: Dataset, ctx: dict[str, Any], per_year: int = 3) -> dict[str, Any]:
    p = ctx["network_params"]
    sets = N.term_sets(ds, ds.topic, p)
    yr, _ = N.study_overlays(ds)
    years_of: dict[str, list[int]] = {}
    for c, its in sets.items():
        if (y := yr.get(c)) is None:
            continue
        for t in its:
            years_of.setdefault(t, []).append(y)
    rows = []
    for t, ys in years_of.items():
        if len(ys) >= p["term_min_occurrences"]:
            q = S.quantiles(ys)
            rows.append({"term": t, "studies": len(ys), "year_q1": S.r4(q["q1"]), "year_median": S.r4(q["median"]),
                         "year_q3": S.r4(q["q3"])})
    if len({int(r["year_median"]) for r in rows}) < 3:
        return S.omit("few_median_years", "menos de 3 anos medianos distintos entre os termos frequentes.")
    rows.sort(key=lambda r: (r["year_median"], -r["studies"], r["term"]))
    by_year: dict[int, list[dict[str, Any]]] = {}
    for r in sorted(rows, key=lambda r: (-r["studies"], r["term"])):
        lst = by_year.setdefault(int(r["year_median"]), [])
        if len(lst) < per_year:
            lst.append(r)
    return {"terms": rows, "top_by_median_year": [{"year": y, "terms": [r["term"] for r in v]}
                                                  for y, v in sorted(by_year.items())],
            "min_occurrences": p["term_min_occurrences"]}


# --------------------------------------------------------------------------- conceptual structure
def mca(B: np.ndarray) -> dict[str, Any]:
    """MCA of J binary variables = correspondence analysis of the complete disjunctive table [B, 1-B]."""
    J = B.shape[1]
    Z = np.hstack([B, 1 - B]).astype(float)
    mask = Z.sum(0) > 0
    Z = Z[:, mask]
    P = Z / Z.sum()
    r, c = P.sum(1), P.sum(0)
    Sm = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    _, sv, Vt = np.linalg.svd(Sm, full_matrices=False)
    eig = sv ** 2
    cols = (Vt.T * sv) / np.sqrt(c)[:, None]
    present = cols[:J, :2].copy()          # 'present' categories come first and all have mass > 0
    for k in range(2):
        j = int(np.argmax(np.abs(present[:, k])))
        if present[j, k] < 0:
            present[:, k] = -present[:, k]
    raw = eig[:2] / eig.sum()
    benz = np.array([((J / (J - 1)) * (v - 1 / J)) ** 2 if v > 1 / J else 0.0 for v in eig])
    bz = benz[:2] / benz.sum() if benz.sum() > 0 else np.zeros(2)
    return {"coords": present, "inertia_raw": [S.r4(float(x)) for x in raw],
            "inertia_benzecri": [S.r4(float(x)) for x in bz]}


def kmeans(X: np.ndarray, k: int, seed: int, inits: int = 20, iters: int = 300) -> tuple[np.ndarray, float]:
    rng = np.random.default_rng(seed)
    best: tuple[float, np.ndarray] | None = None
    for _ in range(inits):
        C = [X[rng.integers(len(X))]]
        for _ in range(1, k):            # k-means++ seeding
            d2 = np.min(((X[:, None, :] - np.array(C)[None]) ** 2).sum(-1), 1)
            C.append(X[rng.choice(len(X), p=d2 / d2.sum())] if d2.sum() > 0 else X[rng.integers(len(X))])
        C = np.array(C)
        for _ in range(iters):
            lab = np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), 1)
            newC = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
            if np.allclose(newC, C):
                break
            C = newC
        lab = np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), 1)
        sse = float(((X - C[lab]) ** 2).sum())
        if best is None or sse < best[0] - 1e-12:
            best = (sse, lab)
    assert best is not None
    return best[1], best[0]


def silhouette(X: np.ndarray, lab: np.ndarray) -> float:
    D = np.sqrt(((X[:, None, :] - X[None]) ** 2).sum(-1))
    s = []
    for i in range(len(X)):
        own = lab == lab[i]
        if own.sum() <= 1:
            s.append(0.0)
            continue
        a = D[i, own].sum() / (own.sum() - 1)
        b = min(D[i, lab == j].mean() for j in set(lab.tolist()) if j != lab[i])
        s.append((b - a) / max(a, b) if max(a, b) > 0 else 0.0)
    return float(np.mean(s))


def conceptual_structure(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    p = ctx["network_params"]
    sets = N.term_sets(ds, ds.topic, p)
    occ = Counter(t for its in sets.values() for t in its)
    terms = sorted((t for t, v in occ.items() if v >= p["term_min_occurrences"]), key=lambda t: (-occ[t], t))
    terms = [t for t in terms if occ[t] < sum(1 for v in sets.values() if v)][: p["max_nodes"]]
    rows = [c for c in ds.topic if sets[c] & set(terms)]
    if len(terms) < MIN_MCA_TERMS or len(rows) < N.MIN_STUDIES:
        return S.omit("few_terms", f"{len(terms)} termos frequentes em {len(rows)} estudos (mínimo {MIN_MCA_TERMS} "
                      f"termos e {N.MIN_STUDIES} estudos).", terms=len(terms), studies=len(rows),
                      min_terms=MIN_MCA_TERMS, min_studies=N.MIN_STUDIES)
    B = np.array([[1 if t in sets[c] else 0 for t in terms] for c in rows])
    m = mca(B)
    X = m["coords"]
    cands = []
    for k in range(2, min(KMEANS_MAX_K, len(terms) - 1) + 1):
        lab, _ = kmeans(X, k, p["seed"])
        cands.append((round(silhouette(X, lab), 6), -k, lab))
    sil, negk, lab = max(cands, key=lambda c: (c[0], c[1]))
    relab = N._relabel(lab.tolist())
    return {"studies": len(rows), "terms": len(terms), "inertia_dim1_dim2_raw": m["inertia_raw"],
            "inertia_dim1_dim2_benzecri": m["inertia_benzecri"], "k": -negk, "silhouette": S.r4(sil),
            "silhouette_by_k": [{"k": -c[1], "silhouette": S.r4(c[0])} for c in cands],
            "coordinates": [{"term": t, "occurrences": occ[t], "dim1": S.r4(float(X[i, 0])),
                             "dim2": S.r4(float(X[i, 1])), "cluster": relab[i]} for i, t in enumerate(terms)]}


# --------------------------------------------------------------------------- three-field
Getter = Callable[[str], list[str]]


def three_field(ds: Dataset, fields: list[tuple[str, Getter]], top: int = THREE_FIELD_TOP) -> dict[str, Any]:
    vals = {name: {c: sorted(set(g(c))) for c in ds.topic} for name, g in fields}
    tops = {}
    for name, _ in fields:
        cnt = Counter(v for vs in vals[name].values() for v in vs)
        tops[name] = [v for v, _ in sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[:top]]
    nodes = [{"field": name, "label": v, "studies": sum(1 for c in ds.topic if v in vals[name][c])}
             for name, _ in fields for v in tops[name]]
    links = []
    for (a, _), (b, _) in pairwise(fields):
        cnt: Counter = Counter()
        for c in ds.topic:
            for x in vals[a][c]:
                if x in tops[a]:
                    for y in vals[b][c]:
                        if y in tops[b]:
                            cnt[(x, y)] += 1
        links += [{"from_field": a, "from": x, "to_field": b, "to": y, "studies": v}
                  for (x, y), v in sorted(cnt.items(), key=lambda z: (-z[1], z[0]))]
    cover = {name: sum(1 for c in ds.topic if vals[name][c]) for name, _ in fields}
    return {"fields": [f for f, _ in fields], "top_per_field": top, "studies_with_value": cover,
            "nodes": nodes, "links": links}


def run(ds: Dataset, ctx: dict[str, Any], net: dict[str, Any]) -> dict[str, Any]:
    n = len(ds.topic)
    out: dict[str, Any] = {}
    if n >= MIN_THREE_FIELD:
        lead = lambda c: [ds.lead[c]["name"]] if c in ds.lead and ds.lead[c]["inst_id"] else []
        out["three_field"] = {
            "funding": three_field(ds, [("funder", lambda c: [f["name"] for f in ds.funders.get(c, [])]),
                                        ("lead_institution", lead),
                                        ("subfield", lambda c: ds.labels(c, "subfield"))]),
            "clinical": three_field(ds, [("intervention", lambda c: ds.labels(c, "interventionType")),
                                         ("outcome_class", lambda c: sorted({k for r in ds.outcomes.get(c, [])
                                                                             for k in r["classes"].split(";") if k})),
                                         ("species", lambda c: ds.labels(c, "species"))]),
        }
    else:
        out["three_field"] = S.omit("too_few_studies", f"{n} estudos (mínimo {MIN_THREE_FIELD}).", n=n,
                                    min=MIN_THREE_FIELD)
    if "collaboration" not in net:
        for k in ("thematic_map", "evolution", "trend_topics", "conceptual_structure"):
            out[k] = {k2: v for k2, v in net.items() if k2.startswith("omitted")}
        return out
    terms = net["terms"]
    sets = N.term_sets(ds, ds.topic, ctx["network_params"])
    out["thematic_map"] = ({k: v for k, v in terms.items() if k.startswith("omitted")} if "omitted" in terms
                           else theme_map(sets, terms))
    out["evolution"] = evolution(ds, ctx, terms)
    out["trend_topics"] = trend_topics(ds, ctx)
    out["conceptual_structure"] = conceptual_structure(ds, ctx)
    return out


def warnings(th: dict[str, Any]) -> list[dict[str, str]]:
    out = []
    ev = th.get("evolution", {})
    if "period_maps_omitted" in ev:
        out.append({"code": "evolution_period_maps_omitted", "message": "Mapas temáticos por período omitidos: "
                    + ev["period_maps_omitted"], "params": {}})
    for k in ("thematic_map", "evolution", "trend_topics", "conceptual_structure"):
        r = th.get(k, {})
        if "omitted" in r and "Redes" not in r["omitted"] and "redes exigem" not in r["omitted"]:
            out.append({"code": f"{k}_omitted", "message": f"{k} omitido: {r['omitted']}",
                        "params": {"analysis": k, "reason_code": r.get("omitted_code"), **r.get("omitted_params", {})}})
    return out
