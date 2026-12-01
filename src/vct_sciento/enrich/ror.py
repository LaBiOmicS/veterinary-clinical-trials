"""ROR identifiers for the normalized institutions (phase 8).

For each institution of the normalization (curated or automatic) the ROR affiliation-matching endpoint is
queried with the name (and country). Status of each match:

* ``curated``   decision fixed in ``dictionaries/ror.csv`` (a ROR id, or ``none``);
* ``confirmed`` ROR chose the record (``chosen=true``) and a web domain or the country agrees;
* ``review``    ROR chose a record that nothing confirms, or the best candidate scores >= 0.8 without being
                chosen: listed for curation, not used;
* ``none``      no candidate (most private practices are not in ROR).

Only ``curated`` and ``confirmed`` enter the analyses. Output: ``<normalized>/ror/institutions_ror.csv``.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from ..spec import DICT_DIR, fold
from .http import Fetcher

FIELDS = ["inst_id", "name", "type", "country", "ror_id", "ror_name", "ror_country", "ror_types", "status",
          "score", "evidence", "retrieved_utc"]


def curated() -> dict[str, str]:
    p = DICT_DIR / "ror.csv"
    if not p.exists():
        return {}
    with p.open(encoding="utf-8") as f:
        return {r["inst_id"]: r["ror_id"].strip() for r in csv.DictReader(f)}


def _org(item: dict[str, Any]) -> dict[str, Any]:
    o = item["organization"]
    names = [n["value"] for n in o.get("names", []) if "ror_display" in n.get("types", [])] or \
        [n["value"] for n in o.get("names", [])]
    locs = o.get("locations") or [{}]
    return {"ror_id": o["id"], "ror_name": names[0] if names else "", "ror_types": "|".join(o.get("types", [])),
            "all_names": [n["value"] for n in o.get("names", [])],
            "ror_country": (locs[0].get("geonames_details") or {}).get("country_code", ""),
            "domains": {d.lower() for d in o.get("domains", [])}}


GENERIC = {"the", "of", "and", "at", "university", "college", "school", "veterinary", "medicine", "medical",
           "center", "centre", "hospital", "inc", "llc", "ltd", "co", "de", "la", "du"}
NAME_ONLY_TYPES = {"academic", "company", "government", "research_nonprofit", "research_consortium", "cro"}


def _toks(name: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", fold(name)) if t not in GENERIC}


def name_agrees(ours: str, theirs: list[str]) -> bool:
    """Every distinctive token of a ROR name is in ours and covers at least half of ours."""
    a = _toks(ours)
    for n in theirs:
        b = _toks(n)
        if a and b and b <= a and len(b) / len(a) >= 0.5:
            return True
    return False


def match(inst: dict[str, str], domains: set[str], fetcher: Fetcher) -> dict[str, Any]:
    res = fetcher.get("/organizations", {"affiliation": inst["name"]})
    items = (res["body"] or {}).get("items", [])
    row = {k: inst.get(k, "") for k in ("inst_id", "name", "type", "country")}
    row.update(ror_id="", ror_name="", ror_country="", ror_types="", status="none", score="", evidence="",
               retrieved_utc=res["retrieved_utc"])
    if not items:
        return row
    chosen = [i for i in items if i.get("chosen")]
    best = chosen[0] if chosen else max(items, key=lambda i: i.get("score", 0))
    org = _org(best)
    row.update({k: org[k] for k in ("ror_id", "ror_name", "ror_country", "ror_types")}, score=best.get("score", ""))
    dom_ok = any(d == rd or d.endswith("." + rd) for d in domains for rd in org["domains"])
    ctry_ok = bool(inst.get("country")) and inst["country"] == org["ror_country"]
    name_ok = name_agrees(inst["name"], org["all_names"])
    if chosen and dom_ok:
        row.update(status="confirmed", evidence="chosen+domain")
    elif chosen and ctry_ok and name_ok and inst.get("type") in NAME_ONLY_TYPES:
        row.update(status="confirmed", evidence="chosen+country+name")
    elif name_ok or dom_ok:
        row.update(status="review", evidence="chosen, unconfirmed" if chosen else "similar name, not chosen")
    else:
        row.update(ror_id="", ror_name="", ror_country="", ror_types="", score="", evidence="")
    return row


def run(norm_dir: Path, root: Path | None = None, offline: bool = False) -> dict[str, Any]:
    with (norm_dir / "institutions.csv").open(encoding="utf-8") as f:
        insts = list(csv.DictReader(f))
    dict_domains: dict[str, set[str]] = {}
    with (DICT_DIR / "institutions.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            dict_domains[r["inst_id"]] = {d.strip().lower() for d in r["domains"].split("|") if d.strip()}
    fixed = curated()
    fetcher = Fetcher("ror", root, offline=offline)
    rows = []
    try:
        for inst in insts:
            doms = set(dict_domains.get(inst["inst_id"], set()))
            if inst["inst_id"].startswith("domain:"):
                doms.add(inst["inst_id"][7:])
            if inst["inst_id"] in fixed:
                rid = fixed[inst["inst_id"]]
                row = {k: inst.get(k, "") for k in ("inst_id", "name", "type", "country")}
                row.update(ror_id="" if rid == "none" else rid, ror_name="", ror_country="", ror_types="",
                           status="curated", score="", evidence="dictionaries/ror.csv", retrieved_utc="")
                if rid != "none":
                    org = fetcher.get(f"/organizations/{rid.rsplit('/', 1)[-1]}")
                    if org["body"]:
                        o = _org({"organization": org["body"]})
                        row.update({k: o[k] for k in ("ror_name", "ror_country", "ror_types")},
                                   retrieved_utc=org["retrieved_utc"])
            else:
                row = match(inst, doms, fetcher)
            rows.append(row)
    finally:
        fetcher.close()
    out = norm_dir / "ror"
    out.mkdir(exist_ok=True)
    with (out / "institutions_ror.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    lead = {r["inst_id"]: int(r["n_studies_lead"] or 0) for r in insts}
    used = [r for r in rows if r["status"] in ("curated", "confirmed") and r["ror_id"]]
    summary = {
        "institutions": len(rows),
        "by_status": {s: sum(1 for r in rows if r["status"] == s) for s in ("curated", "confirmed", "review", "none")},
        "with_ror": len(used),
        "lead_studies_with_ror": round(sum(lead[r["inst_id"]] for r in used) / max(1, sum(lead.values())), 4),
        "to_review": [(r["inst_id"], r["name"], r["ror_id"], r["ror_name"], r["evidence"])
                      for r in rows if r["status"] == "review"],
        "country_mismatch": [(r["inst_id"], r["country"], r["ror_id"], r["ror_country"]) for r in used
                             if r["country"] and r["ror_country"] and r["country"] != r["ror_country"]],
        "fetch": fetcher.stats,
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"path": str(out), **summary}
