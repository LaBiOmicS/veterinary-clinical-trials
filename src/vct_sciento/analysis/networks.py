"""Bibliometric networks of a topic, computed the way VOSviewer does it (methodological reference only).

Pipeline for each network: co-occurrence counting (full or fractional) → node selection (minimum occurrences,
at most `max_nodes`, largest connected component) → association-strength normalization → VOS layout →
Leiden clustering (CPM on the normalized weights, as VOSviewer) → cluster sensitivity → overlays.

References:
- van Eck & Waltman (2009), How to normalize cooccurrence data? (association strength), JASIST 60:1635.
- van Eck, Waltman, Dekker & van den Berg (2010), A comparison of two techniques for bibliometric mapping:
  multidimensional scaling and VOS, JASIST 61:2405.
- Waltman, van Eck & Noyons (2010), A unified approach to mapping and clustering of bibliometric networks,
  J. Informetrics 4:629.
- Traag, Waltman & van Eck (2019), From Louvain to Leiden: guaranteeing well-connected communities, Sci. Rep. 9:5233.
- Perianes-Rodriguez, Waltman & van Eck (2016), Constructing bibliometric networks: a comparison between full
  and fractional counting, J. Informetrics 10:1178.

Needs the `[sciento]` extra (numpy, scipy, igraph). Everything is seeded and deterministic.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Callable
from itertools import combinations
from typing import Any

import igraph as ig
import numpy as np
from scipy.optimize import minimize
from threadpoolctl import threadpool_limits

from .. import normalize as norm
from ..spec import fold
from . import stats as S
from .data import Dataset

MIN_STUDIES = 20          # below this, networks are omitted (plan, section 5)
MIN_NODES = 5             # a network needs at least this many connected nodes to be shown
MIN_EDGES = 4
SPECIES_TERMS = {"canine", "feline", "equine", "dog", "cat", "horse", "veterinary", "animal", "pet"}
RESOLUTIONS = (0.5, 0.75, 1.0, 1.5, 2.0)
STABILITY_RUNS = 20
UNSTABLE_ARI = 0.8

DEFAULTS: dict[str, Any] = {
    "resolution": 1.0,              # Leiden/CPM resolution on association strength (VOSviewer default 1.0)
    "term_min_occurrences": None,   # None = rule from n: max(2, n // 75)
    "max_nodes": 100,
    "keep_search_terms": False,     # the topic's own search terms are in almost every study
    "layout_starts": 10,            # random starts of the VOS layout (best stress kept)
    "cluster_starts": 10,           # random starts of Leiden (best quality kept)
    "seed": None,                   # None = the topic spec's seed
    "max_items_per_study": 25,      # studies with more institutions are left out of the collaboration network
}                                   # (VOSviewer default: ignore documents with more than 25 authors)


def term_min_occurrences(n: int) -> int:
    return max(2, n // 75)


# --------------------------------------------------------------------------- counting
def cooccurrence(sets: dict[str, set[str]], counting: str = "full",
                 pair_ok: Callable[[str, str], bool] | None = None) -> tuple[Counter, dict[tuple[str, str], float]]:
    """Occurrences (studies per item) and link weights. Fractional counting gives each study a total weight
    shared by its pairs: 1/(n-1) per link for a study with n items (Perianes-Rodriguez et al. 2016)."""
    occ: Counter = Counter()
    links: dict[tuple[str, str], float] = defaultdict(float)
    for items in sets.values():
        its = sorted(items)
        occ.update(its)
        pairs = [(a, b) for a, b in combinations(its, 2) if pair_ok is None or pair_ok(a, b)]
        if not pairs:
            continue
        w = 1.0 if counting == "full" else 1.0 / (len(its) - 1)
        for p in pairs:
            links[p] += w
    return occ, dict(links)


def association_strength(n: int, edges: list[tuple[int, int, float]]) -> list[float]:
    """s_ij = 2m a_ij / (k_i k_j), with k_i the total link strength of i and m the total link weight."""
    k = [0.0] * n
    for i, j, a in edges:
        k[i] += a
        k[j] += a
    m = sum(a for _, _, a in edges)
    return [2 * m * a / (k[i] * k[j]) for i, j, a in edges]


def _components(n: int, edges: list[tuple[int, int, float]]) -> list[list[int]]:
    g = ig.Graph(n=n, edges=[(i, j) for i, j, _ in edges])
    return sorted((sorted(c) for c in g.connected_components()), key=lambda c: (-len(c), c[0]))


# --------------------------------------------------------------------------- VOS layout
def vos_stress(X: np.ndarray, S_: np.ndarray) -> float:
    D = X[:, None, :] - X[None, :, :]
    d = np.sqrt((D ** 2).sum(-1))
    iu = np.triu_indices(len(X), 1)
    return float((S_[iu] * d[iu] ** 2).sum() - d[iu].sum())


def vos_layout_raw(n: int, edges: list[tuple[int, int, float]], seed: int, starts: int = 10) -> tuple[np.ndarray, float]:
    """Minimize V = sum_{i<j} s_ij d_ij^2 - sum_{i<j} d_ij (VOS mapping with attraction 2 and repulsion 1,
    the VOSviewer defaults; Waltman et al. 2010). Best of `starts` seeded random starts (L-BFGS)."""
    S_ = np.zeros((n, n))
    for i, j, s in edges:
        S_[i, j] = S_[j, i] = s
    eye = np.eye(n, dtype=bool)

    def fg(x: np.ndarray) -> tuple[float, np.ndarray]:
        X = x.reshape(n, 2)
        D = X[:, None, :] - X[None, :, :]
        d = np.sqrt((D ** 2).sum(-1))
        d[eye] = 1.0
        v = 0.5 * float((S_ * d ** 2)[~eye].sum()) - 0.5 * float(d[~eye].sum())
        U = D / d[:, :, None]
        U[eye] = 0.0
        g = 2.0 * (S_[:, :, None] * D).sum(1) - U.sum(1)
        return v, g.ravel()

    rng = np.random.default_rng(seed)
    best: tuple[float, np.ndarray] | None = None
    # one BLAS thread: tiny problems gain nothing from threads, which also stall on busy machines
    with threadpool_limits(limits=1):
        for _ in range(starts):
            x0 = rng.uniform(-1.0, 1.0, 2 * n)
            res = minimize(fg, x0, jac=True, method="L-BFGS-B",
                           options={"maxiter": 5000, "gtol": 1e-10, "ftol": 1e-15})
            if best is None or res.fun < best[0] - 1e-12:
                best = (float(res.fun), res.x.reshape(n, 2))
    assert best is not None
    return best[1], best[0]


def normalize_layout(X: np.ndarray, anchor: int = 0) -> np.ndarray:
    """VOSviewer-style normalization: centre at the origin, rotate so the horizontal axis carries the most
    variance (PCA), scale so the mean distance between items is 1; reflect so that the anchor item (the most
    frequent) has non-negative coordinates (fixed convention for reproducibility)."""
    X = X - X.mean(0)
    if len(X) > 1:
        _, V = np.linalg.eigh(np.cov(X.T))
        X = X @ V[:, ::-1]
        iu = np.triu_indices(len(X), 1)
        md = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(-1))[iu].mean()
        if md > 0:
            X = X / md
        for k in range(2):
            if X[anchor, k] < -1e-9:
                X[:, k] = -X[:, k]
    return X


# --------------------------------------------------------------------------- clustering
def cpm_quality(n: int, edges: list[tuple[int, int, float]], weights: list[float], memb: list[int],
                resolution: float) -> float:
    """VOSviewer clustering quality: sum over pairs i<j in the same cluster of (s_ij - resolution)."""
    inside = sum(w for (i, j, _), w in zip(edges, weights, strict=True) if memb[i] == memb[j])
    sizes = Counter(memb)
    return inside - resolution * sum(s * (s - 1) / 2 for s in sizes.values())


def _relabel(memb: list[int]) -> list[int]:
    """Clusters numbered 1..K by decreasing size, ties by first member (deterministic)."""
    groups: dict[int, list[int]] = defaultdict(list)
    for i, c in enumerate(memb):
        groups[c].append(i)
    order = sorted(groups.values(), key=lambda g: (-len(g), g[0]))
    out = [0] * len(memb)
    for k, g in enumerate(order, 1):
        for i in g:
            out[i] = k
    return out


def leiden(n: int, edges: list[tuple[int, int, float]], weights: list[float], resolution: float, seed: int,
           starts: int = 10) -> tuple[list[int], float]:
    g = ig.Graph(n=n, edges=[(i, j) for i, j, _ in edges])
    best: tuple[float, list[int]] | None = None
    try:
        for k in range(starts):
            ig.set_random_number_generator(random.Random(seed + k))
            part = g.community_leiden(objective_function="CPM", weights=weights, resolution=resolution,
                                      n_iterations=-1)
            memb = _relabel(part.membership)
            q = cpm_quality(n, edges, weights, memb, resolution)
            if best is None or q > best[0] + 1e-12:
                best = (q, memb)
    finally:
        ig.set_random_number_generator(random)
    assert best is not None
    return best[1], best[0]


def ari(a: list[int], b: list[int]) -> float:
    """Adjusted Rand index (Hubert & Arabie 1985); 1.0 when both partitions are trivial and identical."""
    n = len(a)
    if n < 2:
        return 1.0
    comb2 = lambda x: x * (x - 1) / 2
    nij = Counter(zip(a, b, strict=True))
    sum_ij = sum(comb2(v) for v in nij.values())
    sa = sum(comb2(v) for v in Counter(a).values())
    sb = sum(comb2(v) for v in Counter(b).values())
    exp = sa * sb / comb2(n)
    mx = (sa + sb) / 2
    return 1.0 if mx == exp else (sum_ij - exp) / (mx - exp)


def sensitivity(n: int, edges: list[tuple[int, int, float]], weights: list[float], main: list[int],
                resolution: float, seed: int, starts: int) -> dict[str, Any]:
    grid = []
    for r in RESOLUTIONS:
        m, _ = leiden(n, edges, weights, r, seed, starts)
        grid.append({"resolution": r, "clusters": max(m), "ari_vs_main": S.r4(ari(m, main))})
    runs = [ari(leiden(n, edges, weights, resolution, seed + 1000 + k, 1)[0], main) for k in range(STABILITY_RUNS)]
    mean = sum(runs) / len(runs)
    return {"resolution_grid": grid,
            "single_start_runs": STABILITY_RUNS, "ari_mean": S.r4(mean), "ari_min": S.r4(min(runs)),
            "stable": mean >= UNSTABLE_ARI,
            "note": "ARI of single-start Leiden runs (other seeds) against the reported best-of-starts solution."}


# --------------------------------------------------------------------------- one network
def build(name: str, sets: dict[str, set[str]], *, labels: dict[str, str], kinds: dict[str, str] | None = None,
          counting: str, min_occ: int, params: dict[str, Any], seed: int,
          study_year: dict[str, int | None], study_industry: dict[str, bool],
          pair_ok: Callable[[str, str], bool] | None = None, description: str = "") -> dict[str, Any]:
    occ_all, _ = cooccurrence(sets, counting, pair_ok)
    kept = sorted((i for i, v in occ_all.items() if v >= min_occ), key=lambda i: (-occ_all[i], labels.get(i, i)))
    capped = len(kept) > params["max_nodes"]
    kept = kept[: params["max_nodes"]]
    keep = set(kept)
    sub = {c: {i for i in its if i in keep} for c, its in sets.items()}
    sub = {c: its for c, its in sub.items() if its}
    _, links = cooccurrence(sub, counting, pair_ok)
    idx = {item: k for k, item in enumerate(kept)}
    edges0 = [(idx[a], idx[b], w) for (a, b), w in links.items() if w > 0]
    comps = _components(len(kept), edges0) if kept else []
    lcc = comps[0] if comps else []
    meta = {"description": description, "counting": counting, "min_occurrences": min_occ,
            "studies_with_items": sum(1 for v in sets.values() if v), "candidate_items": len(occ_all),
            "items_meeting_threshold": len(keep), "capped_at_max_nodes": capped,
            "components": len([c for c in comps if len(c) > 1]),
            "isolated_items": sum(1 for c in comps if len(c) == 1)}
    lcc_edges = [e for e in edges0 if e[0] in set(lcc)]
    if len(lcc) < MIN_NODES or len(lcc_edges) < MIN_EDGES:
        return {**meta, **S.omit("small_network", f"rede pequena demais: maior componente com {len(lcc)} itens e "
                                 f"{len(lcc_edges)} ligações (mínimo {MIN_NODES} e {MIN_EDGES}).",
                                 nodes=len(lcc), edges=len(lcc_edges), min_nodes=MIN_NODES, min_edges=MIN_EDGES)}
    # re-index on the largest connected component (VOSviewer shows the largest connected set by default)
    items = [kept[i] for i in lcc]
    ridx = {kept[i]: k for k, i in enumerate(lcc)}
    edges = sorted((ridx[kept[i]], ridx[kept[j]], w) for i, j, w in lcc_edges)
    n = len(items)
    s = association_strength(n, edges)
    X, stress = vos_layout_raw(n, list(zip([e[0] for e in edges], [e[1] for e in edges], s, strict=True)), seed,
                               params["layout_starts"])
    X = normalize_layout(X, 0)
    memb, quality = leiden(n, edges, s, params["resolution"], seed, params["cluster_starts"])
    sens = sensitivity(n, edges, s, memb, params["resolution"], seed, params["cluster_starts"])
    strength = [0.0] * n
    nlinks = [0] * n
    for (i, j, w) in edges:
        strength[i] += w
        strength[j] += w
        nlinks[i] += 1
        nlinks[j] += 1
    studies_of: dict[str, list[str]] = defaultdict(list)
    for c, its in sets.items():
        for it in its:
            studies_of[it].append(c)

    def overlay(codes: list[str]) -> tuple[float | None, float | None]:
        ys = [y for c in codes if (y := study_year.get(c))]
        return (S.r4(sum(ys) / len(ys)) if ys else None,
                S.r4(sum(1 for c in codes if study_industry.get(c)) / len(codes)) if codes else None)

    nodes = []
    for k, it in enumerate(items):
        my, ind = overlay(studies_of[it])
        nodes.append({"id": it, "label": labels.get(it, it), **({"kind": kinds.get(it, "")} if kinds else {}),
                      "occurrences": occ_all[it], "links": nlinks[k], "total_link_strength": S.r4(strength[k]),
                      "cluster": memb[k], "x": S.r4(float(X[k, 0])), "y": S.r4(float(X[k, 1])),
                      "mean_start_year": my, "industry_share": ind})
    clusters = []
    for cl in range(1, max(memb) + 1):
        mem = [nd for nd in nodes if nd["cluster"] == cl]
        codes = sorted({c for nd in mem for c in studies_of[nd["id"]]})
        my, ind = overlay(codes)
        clusters.append({"cluster": cl, "size": len(mem), "studies": len(codes),
                         "top_items": [nd["label"] + (f" ({nd['kind']})" if kinds else "")
                                       for nd in sorted(mem, key=lambda d: (-d["occurrences"], d["label"]))[:5]],
                         "mean_start_year": my, "industry_share": ind})
    return {
        **meta, "nodes_in_map": n, "edges_in_map": len(edges),
        "share_of_studies_in_map": S.r4(sum(1 for c, its in sets.items() if its & set(items)) /
                                        max(1, meta["studies_with_items"])),
        "normalization": "association strength", "layout": {"method": "VOS", "attraction": 2, "repulsion": 1,
                                                          "starts": params["layout_starts"], "stress": S.r4(stress)},
        "clustering": {"method": "Leiden (CPM on association strength)", "resolution": params["resolution"],
                       "starts": params["cluster_starts"], "quality": S.r4(quality), "clusters": max(memb)},
        "sensitivity": sens,
        "nodes": nodes,
        "edges": [{"source": items[i], "target": items[j], "weight": S.r4(w), "association_strength": S.r4(sv)}
                  for (i, j, w), sv in zip(edges, s, strict=True)],
        "clusters": clusters,
    }


# --------------------------------------------------------------------------- the three networks
def excluded_terms(ds: Dataset, params: dict[str, Any]) -> set[str]:
    if params["keep_search_terms"]:
        return set()
    spec = ds.selection.get("spec", {})
    out = {norm.normalize_term(t) for t in spec.get("terms", [])} | {fold(t) for t in spec.get("terms", [])}
    return out | SPECIES_TERMS


def term_sets(ds: Dataset, codes: list[str], params: dict[str, Any]) -> dict[str, set[str]]:
    ex = excluded_terms(ds, params)
    return {c: {r["term"] for r in ds.terms.get(c, []) if r["term"] and r["term"] not in ex} for c in codes}


def resolve_params(ds: Dataset, params: dict[str, Any] | None) -> dict[str, Any]:
    p = {**DEFAULTS, **(params or {})}
    unknown = set(p) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown network parameters: {sorted(unknown)}; valid: {sorted(DEFAULTS)}")
    if p["seed"] is None:
        p["seed"] = int(ds.selection.get("spec", {}).get("seed", 42))
    if p["term_min_occurrences"] is None:
        p["term_min_occurrences"] = term_min_occurrences(len(ds.topic))
    p["resolution"] = float(p["resolution"])
    for k in ("term_min_occurrences", "max_nodes", "layout_starts", "cluster_starts", "seed", "max_items_per_study"):
        p[k] = int(p[k])
    if p["resolution"] <= 0 or p["max_nodes"] < MIN_NODES or p["term_min_occurrences"] < 1:
        raise ValueError("resolution must be > 0, max_nodes >= 5 and term_min_occurrences >= 1")
    return p


def study_overlays(ds: Dataset) -> tuple[dict[str, int | None], dict[str, bool]]:
    yr = {c: int(ds.studies[c]["start_year"]) if ds.studies[c]["start_year"] else None for c in ds.topic}
    ind = {c: "company" in ds.funding_types.get(c, set()) for c in ds.topic}
    return yr, ind


def run(ds: Dataset, ctx: dict[str, Any]) -> dict[str, Any]:
    p = ctx["network_params"]
    n = len(ds.topic)
    if n < MIN_STUDIES:
        return {**S.omit("too_few_studies", f"{n} estudos: redes exigem pelo menos {MIN_STUDIES} (omitidas, não "
                         "forçadas).", n=n, min=MIN_STUDIES), "parameters": p}
    yr, ind = study_overlays(ds)
    common = {"params": p, "seed": p["seed"], "study_year": yr, "study_industry": ind}

    inst_sets: dict[str, set[str]] = {}
    inst_labels: dict[str, str] = {}
    big: list[str] = []
    for c in ds.topic:
        ids = {s["inst_id"]: s["name"] for s in ds.site_inst.get(c, []) if s["inst_id"]}
        lead = ds.lead.get(c)
        if lead and lead["inst_id"]:
            ids[lead["inst_id"]] = lead["name"]
        if len(ids) > p["max_items_per_study"]:
            big.append(c)
            continue
        inst_sets[c] = set(ids)
        inst_labels.update(ids)

    fi_sets: dict[str, set[str]] = {}
    fi_labels: dict[str, str] = {}
    for c in ds.topic:
        fs = {"F:" + f["funder_id"]: f["name"] for f in ds.funders.get(c, [])}
        lead = ds.lead.get(c)
        if not fs or not lead or not lead["inst_id"]:
            continue
        fi_sets[c] = set(fs) | {"I:" + lead["inst_id"]}
        fi_labels.update(fs)
        fi_labels["I:" + lead["inst_id"]] = lead["name"]
    fi_kinds = {k: ("funder" if k.startswith("F:") else "institution") for k in fi_labels}

    tsets = term_sets(ds, ds.topic, p)
    collab = build("collaboration", inst_sets, labels=inst_labels, counting="fractional", min_occ=1,
                   description="Instituições que participam do mesmo estudo (responsável + centros).", **common)
    collab["studies_left_out_too_many_institutions"] = big
    return {
        "parameters": {k: v for k, v in p.items()},
        "excluded_terms": sorted(excluded_terms(ds, p)),
        "collaboration": collab,
        "funder_institution": build("funder_institution", fi_sets, labels=fi_labels, kinds=fi_kinds,
                                    counting="full", min_occ=1,
                                    pair_ok=lambda a, b: a[:2] != b[:2],
                                    description="Financiador × instituição responsável (rede bipartida).", **common),
        "terms": build("terms", tsets, labels={}, counting="full", min_occ=p["term_min_occurrences"],
                       description="Coocorrência de termos normalizados (palavras-chave + diagnóstico).", **common),
    }


def warnings(net: dict[str, Any]) -> list[dict[str, str]]:
    out = []
    if "omitted" in net and "collaboration" not in net:
        out.append({"code": "networks_omitted", "message": "Redes e análises temáticas omitidas: " + net["omitted"],
                    "params": net.get("omitted_params", {})})
        return out
    for k in ("collaboration", "funder_institution", "terms"):
        r = net.get(k, {})
        if "omitted" in r:
            out.append({"code": f"network_{k}_omitted", "message": f"Rede {k} omitida: {r['omitted']}",
                        "params": {"network": k, "reason_code": r.get("omitted_code"), **r.get("omitted_params", {})}})
        elif not r["sensitivity"]["stable"]:
            out.append({"code": f"network_{k}_unstable", "message": (
                f"Clusters da rede {k} instáveis (ARI médio {r['sensitivity']['ari_mean']} entre execuções com "
                "outras sementes); interprete os agrupamentos com cautela."),
                "params": {"network": k, "ari": r["sensitivity"]["ari_mean"]}})
    return out
