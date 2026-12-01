"""Scientometric analyses of a topic selection: descriptive blocks with registry baseline (phase 4), networks and
thematic structure (phase 5, needs the `[sciento]` extra)."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

from vct_mcp import __version__

from . import descriptive as D
from . import stats as S
from .data import Dataset, load

ANALYSIS_VERSION = "5.0"


def _code_hash() -> str:
    h = hashlib.sha256()
    for f in sorted(Path(__file__).parent.glob("*.py")):
        h.update(f.read_bytes())
    return h.hexdigest()


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _structure(ds: Dataset, ctx: dict[str, Any], params: dict[str, Any] | None) -> tuple[dict, dict, list, dict]:
    """Networks and thematic blocks; omitted with a warning when the `[sciento]` extra is missing."""
    try:
        from . import networks as N
        from . import thematic as T
    except ImportError as exc:
        msg = f"dependências do extra [sciento] ausentes ({exc.name}): instale com `uv sync --extra sciento`."
        om = S.omit("extra_missing", msg, module=exc.name)
        return (om, om, [{"code": "sciento_extra_missing", "message": msg, "params": {"module": exc.name}}],
                dict(params or {}))
    ctx["network_params"] = N.resolve_params(ds, params)
    net = N.run(ds, ctx)
    th = T.run(ds, ctx, net)
    return net, th, N.warnings(net) + T.warnings(th), ctx["network_params"]


def analyze(selection_dir: Path, *, root: Path | None = None, write: bool = True,
            params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run every analysis block. `params` tunes the networks (see `networks.DEFAULTS`); unset values follow
    the size rules and are recorded in results.json."""
    ds = load(selection_dir, root)
    if not ds.topic:
        raise ValueError("the selection has no included studies; refine the topic first")
    snap_year = int(ds.snapshot_dir.name[:4])
    ctx: dict[str, Any] = {
        "snapshot_year": snap_year,
        "periods": S.periods([y for c in ds.topic if (y := D.year(ds, c)) and y < snap_year] or
                             [y for c in ds.topic if (y := D.year(ds, c))])}
    blocks = {name: fn(ds, ctx) for name, fn in D.BLOCKS.items()}
    net, th, net_warns, net_params = _structure(ds, ctx, params)
    blocks["networks"], blocks["thematic"] = net, th
    warns = D.warnings(ds, ctx) + net_warns
    sel = ds.selection
    if sel["final"].get("pending_review"):
        warns.insert(0, {"code": "pending_review", "message": (
            f"{sel['final']['pending_review']} estudos ainda sem decisão na triagem; ficaram fora da análise."), "params": {"n": sel["final"]["pending_review"]}})
    content = {
        "topic": sel["topic"],
        "inputs": {**ds.fingerprint(), "plugin_version": __version__, "analysis_version": ANALYSIS_VERSION,
                   "analysis_code_sha256": _code_hash()},
        "selection": {"n_final": len(ds.topic), "counts": sel["counts"],
                      "included_by_source": sel["final"].get("included_by_source", {}),
                      "screening": (sel.get("review") or {}).get("screening")},
        "parameters": {"periods": ctx["periods"], "baseline": "all other studies of the same snapshot",
                       "effect_sizes": ("primary: difference in percentage points with Newcombe hybrid score 95% "
                                        "CI; Hodges-Lehmann shift with 95% CI; Sen slope with 95% CI (Gilbert)"),
                       "tests": ("secondary (tables/supplement): Fisher exact (2x2), Mann-Whitney U, Mann-Kendall; "
                                 "BH within tables"),
                       "interpretation": "census of the registry; intervals under a superpopulation view",
                       "intervals": "Wilson 95% for single proportions", "snapshot_year_excluded_from_trends": snap_year,
                       "networks": net_params},
        "warnings": warns,
        "blocks": blocks,
    }
    content["results_sha256"] = hashlib.sha256(_canon(content).encode()).hexdigest()
    result = {**content, "created_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}
    if write:
        out = output_dir(selection_dir, ds, net_params)
        result["path"] = str(out)
        _write(out, result, ds)
    return result


def output_dir(selection_dir: Path, ds: Dataset, params: dict[str, Any] | None = None) -> Path:
    key = hashlib.sha256(_canon({**ds.fingerprint(), "code": _code_hash(), "params": params or {}}
                                ).encode()).hexdigest()[:12]
    return selection_dir / "analysis" / key


def _csv(path: Path, rows: list[dict[str, Any]], cols: list[str] | None = None) -> None:
    cols = cols or (list(rows[0]) if rows else ["empty"])
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in r.items()})


def _comparisons(blocks: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []

    def walk(block: str, name: str, obj: Any) -> None:
        if isinstance(obj, dict) and "rows" in obj and "topic_n_studies" in obj:
            rows.extend({"block": block, "analysis": name, **r} for r in obj["rows"])
        elif isinstance(obj, dict):
            for k, v in obj.items():
                walk(block, f"{name}.{k}" if name else k, v)

    for b, v in blocks.items():
        walk(b, "", v)
    return rows


def _write(out: Path, result: dict[str, Any], ds: Dataset) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    t = out / "tables"
    t.mkdir(exist_ok=True)
    b = result["blocks"]
    _csv(t / "comparisons.csv", _comparisons(b),
         ["block", "analysis", "label", "topic_n", "topic_pct", "topic_ci95", "baseline_n", "baseline_pct",
          "diff_pp", "diff_pp_ci95", "p", "q_bh"])
    _csv(t / "production_by_year.csv", b["production"]["by_start_year"])
    _csv(t / "lead_institutions.csv", b["institutions"]["lead_ranking"])
    _csv(t / "site_institutions.csv", b["institutions"]["site_ranking"])
    _csv(t / "states.csv", b["institutions"]["states"])
    _csv(t / "top_funders.csv", b["funding"]["top_funders"])
    _csv(t / "investigators_top.csv", b["investigators"]["top"])
    _csv(t / "lotka.csv", b["investigators"]["lotka"]["distribution"])
    _csv(t / "terms_top.csv", b["terms"]["top"])
    _write_structure(t, b["networks"], b["thematic"])
    rows = []
    for c in ds.topic:
        st = ds.studies[c]
        rows.append({"vct_code": c, "title": st["title"], "start_year": st["start_year"], "status": st["status"],
                     "species": "; ".join(ds.labels(c, "species")),
                     "primary_field": "; ".join(ds.labels(c, "primaryField")),
                     "subfield": "; ".join(ds.labels(c, "subfield")),
                     "intervention": "; ".join(ds.labels(c, "interventionType")),
                     "lead_institution": (ds.lead.get(c) or {}).get("name", ""),
                     "funders": "; ".join(sorted({f["name"] for f in ds.funders.get(c, [])})),
                     "randomized": st["randomized"], "url": st["url"]})
    _csv(out / "estudos_incluidos.csv", rows)


def _write_structure(t: Path, net: dict[str, Any], th: dict[str, Any]) -> None:
    for name in ("collaboration", "funder_institution", "terms"):
        r = net.get(name, {})
        if "nodes" not in r:
            continue
        _csv(t / f"network_{name}_nodes.csv", r["nodes"])
        _csv(t / f"network_{name}_edges.csv", r["edges"])
        _csv(t / f"network_{name}_clusters.csv", r["clusters"])
    if "themes" in th.get("thematic_map", {}):
        _csv(t / "thematic_map.csv", th["thematic_map"]["themes"])
    ev = th.get("evolution", {})
    if ev.get("global_themes_by_period"):
        _csv(t / "themes_by_period.csv", [{"theme": g["theme"], "label": g["label"], **x}
                                          for g in ev["global_themes_by_period"] for x in g["periods"]])
    if "links" in ev:
        _csv(t / "thematic_evolution_themes.csv",
             [{"period": m["period"], **x} for m in ev["periods"] for x in (m.get("themes") or [])],
             ["period", "theme", "label", "terms", "size", "studies", "occurrences", "centrality", "density",
              "quadrant"])
        _csv(t / "thematic_evolution_links.csv", ev["links"])
    if "terms" in th.get("trend_topics", {}):
        _csv(t / "trend_topics.csv", th["trend_topics"]["terms"])
    if "coordinates" in th.get("conceptual_structure", {}):
        _csv(t / "conceptual_structure.csv", th["conceptual_structure"]["coordinates"])
    for name, r in (th.get("three_field") or {}).items():
        if isinstance(r, dict) and "links" in r:
            _csv(t / f"three_field_{name}.csv", r["links"])


def _net_summary(net: dict[str, Any], th: dict[str, Any]) -> dict[str, Any]:
    if "collaboration" not in net:
        return {"omitted": net.get("omitted")}
    out: dict[str, Any] = {}
    for k in ("collaboration", "funder_institution", "terms"):
        r = net[k]
        out[k] = ({"omitted": r["omitted"]} if "omitted" in r else
                  {"nodes": r["nodes_in_map"], "edges": r["edges_in_map"], "clusters": r["clustering"]["clusters"],
                   "stable": r["sensitivity"]["stable"],
                   "largest_clusters": [c["top_items"][:3] for c in r["clusters"][:3]]})
    tm = th.get("thematic_map", {})
    out["themes"] = ([(t["label"], t["quadrant"]) for t in tm["themes"]] if "themes" in tm
                     else {"omitted": tm.get("omitted")})
    return out


def summary(result: dict[str, Any]) -> dict[str, Any]:
    """Compact view for tool output: headline numbers only (full results in results.json)."""
    b = result["blocks"]
    p, f, i, d = b["production"], b["funding"], b["institutions"], b["design"]

    def row(tab: dict[str, Any], label: str) -> dict[str, Any] | None:
        return next(({k: r[k] for k in ("topic_n", "topic_pct", "baseline_pct", "diff_pp", "diff_pp_ci95", "q_bh")}
                     for r in tab["rows"] if r["label"] == label), None)

    return {
        "topic": result["topic"], "path": result.get("path"), "results_sha256": result["results_sha256"][:16],
        "n": p["n_topic"], "share_of_registry": p["topic_share_of_registry"],
        "years": [p["first_start_year"], p["last_start_year"]], "trend_counts": p["trend_counts"],
        "recruiting_now": p["recruiting_now"],
        "species": [(r["label"], r["topic_n"]) for r in b["profile"]["species"]["rows"] if r["topic_n"]],
        "industry_funding": row(f["registry_funding_types"], "company"),
        "top_funders": [(x["name"], x["studies"]) for x in f["top_funders"][:5]],
        "top_lead_institutions": [(x["name"], x["studies"]) for x in i["lead_ranking"][:5]],
        "lead_gini": i["lead_concentration"]["topic"]["gini"],
        "multicenter": row(i["multicenter"], "2+ institutions"),
        "randomized": row(d["randomized"], "yes"),
        "results_posted": row(b["transparency"]["results_posted"], "yes"),
        "networks": _net_summary(b.get("networks", {}), b.get("thematic", {})),
        "warnings": result["warnings"],
    }
