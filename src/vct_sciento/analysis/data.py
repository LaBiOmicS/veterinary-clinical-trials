"""Analysis dataset: the topic's final study set and the rest of the registry (baseline), joined with the
snapshot tables and the normalized tables."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import normalize as norm
from ..spec import fold


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


@dataclass
class Dataset:
    selection: dict[str, Any]
    snapshot_dir: Path
    norm_dir: Path
    norm_manifest: dict[str, Any]
    snapshot_manifest: dict[str, Any]
    studies: dict[str, dict[str, str]]
    topic: list[str]
    baseline: list[str]
    cats: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    funding_types: dict[str, set[str]] = field(default_factory=dict)
    sites: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    site_inst: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    lead: dict[str, dict[str, str]] = field(default_factory=dict)
    ror: dict[str, str] = field(default_factory=dict)
    funders: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    investigators: dict[str, list[str]] = field(default_factory=dict)
    outcomes: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    terms: dict[str, list[dict[str, str]]] = field(default_factory=dict)

    @property
    def registry(self) -> list[str]:
        return sorted(self.studies)

    def labels(self, code: str, fld: str) -> list[str]:
        return self.cats.get(code, {}).get(fld, [])

    def fingerprint(self) -> dict[str, str]:
        codes = ",".join(self.topic)
        return {"snapshot_id": self.snapshot_dir.name,
                "snapshot_studies_sha256": self.snapshot_manifest["files"]["tables/studies.csv"]["sha256"],
                "normalization_version": self.norm_manifest["version_sha256"],
                "selection_spec_hash": self.selection["spec_hash"],
                "topic_codes_sha256": hashlib.sha256(codes.encode()).hexdigest(),
                "ror_sha256": hashlib.sha256(json.dumps(sorted(self.ror.items())).encode()).hexdigest()}


def load(selection_dir: Path, root: Path | None = None) -> Dataset:
    sel = json.loads((selection_dir / "selection.json").read_text(encoding="utf-8"))
    sdir = Path(sel["snapshot"]["path"])
    sman = json.loads((sdir / "manifest.json").read_text(encoding="utf-8"))
    if sman["files"]["tables/studies.csv"]["sha256"] != sel["snapshot"]["studies_sha256"]:
        raise ValueError("the snapshot tables changed since this selection was made; run the selection again")
    ndir = norm.output_dir(sdir, root)
    if not (ndir / "manifest.json").exists():
        norm.run(sdir, root)
    nman = json.loads((ndir / "manifest.json").read_text(encoding="utf-8"))
    t = sdir / "tables"
    studies = {r["vct_code"]: r for r in _read(t / "studies.csv")}
    topic = sorted(sel["final"]["vct_codes"])
    missing = sorted(set(topic) - set(studies))
    if missing:
        raise ValueError(f"selected studies not in the snapshot: {missing[:5]}")
    ds = Dataset(sel, sdir, ndir, nman, sman, studies, topic, sorted(set(studies) - set(topic)))

    cats: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for r in _read(t / "categories.csv"):
        cats[r["vct_code"]][r["field"]].append(r["label"])
    ds.cats = {k: dict(v) for k, v in cats.items()}
    ft: dict[str, set[str]] = defaultdict(set)
    for r in _read(t / "funding_types.csv"):
        ft[r["vct_code"]].add(r["funding_type"])
    ds.funding_types = dict(ft)
    group = lambda rows: _group(rows)
    ds.sites = group(_read(t / "sites.csv"))
    inv: dict[str, list[str]] = defaultdict(list)
    for r in _read(t / "investigators.csv"):
        name = (r["name"] or "").splitlines()[0].strip() if r["name"] else ""
        if name:
            inv[r["vct_code"]].append(name)
    ds.investigators = dict(inv)
    ds.site_inst = group(_read(ndir / "site_institutions.csv"))
    ds.lead = {r["vct_code"]: r for r in _read(ndir / "study_institutions.csv")}
    rp = ndir / "ror" / "institutions_ror.csv"  # phase 8 (vct-sciento enrich ror); optional
    ds.ror = {r["inst_id"]: r["ror_id"] for r in _read(rp) if r["status"] in ("curated", "confirmed")
              and r["ror_id"]} if rp.exists() else {}
    ds.funders = group(_read(ndir / "study_funders.csv"))
    ds.outcomes = group(_read(ndir / "study_outcomes.csv"))
    ds.terms = group(_read(ndir / "study_terms.csv"))
    return ds


def _group(rows: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    out: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        out[r["vct_code"]].append(r)
    return dict(out)


def person_key(name: str) -> str:
    """Investigator identity key: folded name without credentials (no other disambiguation is possible)."""
    base = fold(name.split(",")[0])
    return " ".join(w for w in base.replace(".", " ").split()
                    if w not in {"dr", "prof", "dvm", "phd", "ms", "msc", "dacvim", "dacvr", "dacvs", "dacvo", "vmd",
                                 "bvsc", "mrcvs", "dacvd", "dacvecc", "dacvaa", "dacvim(oncology)", "dacvp"})
