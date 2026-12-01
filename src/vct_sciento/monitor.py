"""Phase 7: monitoring. Study-by-study diff between two registry snapshots, topic update on a newer snapshot
(screening carried over by VCT code, new candidates flagged for screening, headline numbers before × after) and
the update routine (harvest → tables → normalization → diff → topics → reports)."""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from vct_mcp import snapshot

from . import select as selmod

CONTENT = ("title", "diagnosis", "intervention", "description", "inclusion_criteria", "exclusion_criteria")
EVENT_OF = {
    "status": "status", "has_results": "results", "results_text": "results",
    "start_date": "dates", "end_date": "dates",
    **{f: "content" for f in CONTENT},
    "funding_sources": "funding", "randomized": "design", "investigator_blinded": "design",
    "owner_blinded": "design", "enrollment_finished": "enrollment", "page_active": "other",
    "institution_domain": "other", "n_investigators": "other",
}
EVENTS = ("new_study", "removed_study", "status", "results", "dates", "sites", "categories", "funding", "content",
          "design", "enrollment", "other")
TEXT_MAX = 160


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _norm(v: str | None) -> str:
    return re.sub(r"\s+", " ", (v or "").strip())


def _short(v: str) -> str:
    return v if len(v) <= TEXT_MAX else v[: TEXT_MAX - 1] + "…"


class Snap:
    """The parts of a snapshot the diff compares, indexed by VCT code."""

    def __init__(self, sdir: Path):
        man = json.loads((sdir / "manifest.json").read_text(encoding="utf-8"))
        if not man.get("complete"):
            raise ValueError(f"snapshot {sdir.name} is not complete")
        t = sdir / "tables"
        self.id = sdir.name
        self.dir = sdir
        self.manifest = man
        self.studies = {r["vct_code"]: r for r in _read(t / "studies.csv")}
        self.cats: dict[str, set[str]] = defaultdict(set)
        for r in _read(t / "categories.csv"):
            self.cats[r["vct_code"]].add(f"{r['field']}: {r['label']}")
        self.funding: dict[str, set[str]] = defaultdict(set)
        for r in _read(t / "funding_types.csv"):
            self.funding[r["vct_code"]].add(r["funding_type"])
        self.sites: dict[str, set[str]] = defaultdict(set)
        for r in _read(t / "sites.csv"):
            self.sites[r["vct_code"]].add(_norm(f"{r['facility']} ({r['state']})"))

    def species(self, code: str) -> list[str]:
        return sorted(c.split(": ", 1)[1] for c in self.cats.get(code, ()) if c.startswith("species: "))


def resolve(snapshot_id: str | None, root: Path | None = None) -> Path:
    if not snapshot_id or snapshot_id == "latest":
        p = snapshot.latest_snapshot(root)
        if not p:
            raise FileNotFoundError("no complete snapshot")
        return p
    p = snapshot.snapshots_dir(root) / snapshot_id
    if not (p / "manifest.json").exists():
        raise FileNotFoundError(f"snapshot {snapshot_id} not found")
    return p


def previous_snapshot(sdir: Path) -> Path | None:
    prev = [s for s in snapshot.list_snapshots(sdir.parent.parent) if s.get("complete") and s["id"] < sdir.name]
    return Path(prev[-1]["path"]) if prev else None


# --------------------------------------------------------------------------- registry diff
def diff_snapshots(old: Snap, new: Snap) -> dict[str, Any]:
    added = sorted(set(new.studies) - set(old.studies))
    removed = sorted(set(old.studies) - set(new.studies))
    changes: list[dict[str, str]] = []
    for code in sorted(set(old.studies) & set(new.studies)):
        a, b = old.studies[code], new.studies[code]
        for f, ev in EVENT_OF.items():
            va, vb = _norm(a.get(f)), _norm(b.get(f))
            if va != vb:
                if f == "results_text" and bool(va) == bool(vb):
                    ev = "content"
                changes.append({"vct_code": code, "event": ev, "field": f, "old": _short(va), "new": _short(vb)})
        for name, sa, sb in (("categories", old.cats.get(code, set()), new.cats.get(code, set())),
                             ("funding", old.funding.get(code, set()), new.funding.get(code, set())),
                             ("sites", old.sites.get(code, set()), new.sites.get(code, set()))):
            if sa != sb:
                changes.append({"vct_code": code, "event": name, "field": name,
                                "old": _short("; ".join(sorted(sa - sb))), "new": _short("; ".join(sorted(sb - sa)))})
    transitions = Counter((c["old"], c["new"]) for c in changes if c["field"] == "status")
    results_posted = sorted({c["vct_code"] for c in changes if c["event"] == "results" and c["new"]
                             and c["new"] not in ("false", "0")})
    by_event = Counter(c["event"] for c in changes)
    studies_changed = Counter()
    for ev in EVENTS:
        studies_changed[ev] = len({c["vct_code"] for c in changes if c["event"] == ev})
    studies_changed["new_study"], studies_changed["removed_study"] = len(added), len(removed)

    def card(s: Snap, code: str) -> dict[str, Any]:
        st = s.studies[code]
        return {"vct_code": code, "title": st["title"], "status": st["status"], "start_year": st["start_year"],
                "species": s.species(code), "url": st["url"]}

    return {
        "old": old.id, "new": new.id,
        "studies": {"old": len(old.studies), "new": len(new.studies), "added": len(added), "removed": len(removed),
                    "changed": len({c["vct_code"] for c in changes})},
        "studies_by_event": {k: studies_changed[k] for k in EVENTS},
        "changes_by_event": dict(sorted(by_event.items())),
        "status_transitions": [{"from": a, "to": b, "studies": n}
                               for (a, b), n in sorted(transitions.items(), key=lambda x: (-x[1], x[0]))],
        "results_posted": results_posted,
        "added": [card(new, c) for c in added],
        "removed": [card(old, c) for c in removed],
        "changes": changes,
        "titles": {c: new.studies[c]["title"] for c in {x["vct_code"] for x in changes}},
        "urls": {c: new.studies[c]["url"] for c in {x["vct_code"] for x in changes}},
        "drift": new.manifest.get("drift", {}),
    }


def diff_dir(old_id: str, new_id: str, root: Path | None = None) -> Path:
    return snapshot.data_dir() / "diffs" / f"{old_id}__{new_id}" if root is None else \
        root / "diffs" / f"{old_id}__{new_id}"


def registry_diff(old_id: str | None = None, new_id: str | None = "latest", root: Path | None = None,
                  write: bool = True) -> dict[str, Any]:
    """Diff two snapshots (default: the latest against the previous complete one)."""
    new_dir = resolve(new_id, root)
    old_dir = resolve(old_id, root) if old_id else previous_snapshot(new_dir)
    if old_dir is None:
        raise FileNotFoundError(f"no complete snapshot before {new_dir.name} to compare with")
    if old_dir.name >= new_dir.name:
        raise ValueError("the old snapshot must come before the new one")
    d = diff_snapshots(Snap(old_dir), Snap(new_dir))
    d["created_utc"] = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    if write:
        out = diff_dir(d["old"], d["new"], root)
        out.mkdir(parents=True, exist_ok=True)
        (out / "diff.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        _csv(out / "changes.csv", d["changes"], ["vct_code", "event", "field", "old", "new"])
        _csv(out / "added.csv", [{**a, "species": "; ".join(a["species"])} for a in d["added"]],
             ["vct_code", "title", "status", "start_year", "species", "url"])
        _csv(out / "removed.csv", [{**a, "species": "; ".join(a["species"])} for a in d["removed"]],
             ["vct_code", "title", "status", "start_year", "species", "url"])
        d["path"] = str(out)
    return d


def _csv(path: Path, rows: list[dict[str, Any]], cols: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def summary(d: dict[str, Any], limit: int = 10) -> dict[str, Any]:
    return {"old": d["old"], "new": d["new"], "path": d.get("path"), "studies": d["studies"],
            "studies_by_event": {k: v for k, v in d["studies_by_event"].items() if v},
            "status_transitions": d["status_transitions"][:limit], "results_posted": d["results_posted"][:limit],
            "added": [(a["vct_code"], a["title"]) for a in d["added"][:limit]],
            "removed": [(a["vct_code"], a["title"]) for a in d["removed"][:limit]],
            "drift_warnings": d["drift"].get("warnings", [])}


# --------------------------------------------------------------------------- topic update
CARRY = ("decisao_agente", "inclusao_atendida", "exclusao_aplicada", "justificativa_agente", "decisao_manual",
         "observacao")


def carry_screening(old_sel: Path, new_sel: Path, content_changed: set[str]) -> dict[str, Any]:
    """Copy agent/human decisions of the old selection into the new sheet, by VCT code. Studies whose text
    changed keep their decision but are listed for re-checking. Never overwrites a decision already in the new
    sheet."""
    old_rows = {r["vct_code"]: r for r in selmod._read_sheet(old_sel / "revisao.csv")}
    sheet = new_sel / "revisao.csv"
    rows = selmod._read_sheet(sheet)
    carried, recheck = [], []
    for r in rows:
        o = old_rows.get(r["vct_code"])
        if not o or not (o["decisao_agente"].strip() or o["decisao_manual"].strip()):
            continue
        if r["decisao_agente"].strip() or r["decisao_manual"].strip():
            continue
        for k in CARRY:
            r[k] = o[k]
        carried.append(r["vct_code"])
        if r["vct_code"] in content_changed:
            recheck.append(r["vct_code"])
    selmod._write_sheet(sheet, rows)
    if carried:
        selmod.apply_review(new_sel)
    return {"carried": carried, "recheck": recheck}


def topic_update(selection_dir: Path, new_snapshot: str = "latest", *, root: Path | None = None,
                 language: str | None = None, formats: list[str] | None = None, out: Path | None = None
                 ) -> dict[str, Any]:
    """Re-run a topic on a newer snapshot: new selection (same spec), screening carried over, the new report,
    and a 'what changed' report comparing the two selections and their headline numbers."""
    from . import analysis as anmod
    from . import report as repmod
    from .report import diffreport

    selection_dir = Path(selection_dir)
    old = json.loads((selection_dir / "selection.json").read_text(encoding="utf-8"))
    new_dir = resolve(new_snapshot, root)
    if new_dir.name <= old["snapshot"]["id"]:
        raise ValueError(f"snapshot {new_dir.name} is not newer than the selection's ({old['snapshot']['id']})")
    spec = {**old["spec"], "snapshot": new_dir.name}
    result = selmod.select(spec, root=root)
    new_sel = selmod.write(result, out, root=root)
    rd = registry_diff(old["snapshot"]["id"], new_dir.name, root=root)
    content_changed = {c["vct_code"] for c in rd["changes"] if c["event"] == "content"}
    carry = carry_screening(selection_dir, new_sel, content_changed)
    new = json.loads((new_sel / "selection.json").read_text(encoding="utf-8"))
    old_set, new_set = set(old["final"]["vct_codes"]), set(new["final"]["vct_codes"])
    old_cand = {s["vct_code"] for s in old["studies"]}
    pending = set(new["final"].get("pending_codes", []))
    topic_changes = [c for c in rd["changes"] if c["vct_code"] in (old_set | new_set)]
    td: dict[str, Any] = {
        "topic": old["topic"], "old_snapshot": old["snapshot"]["id"], "new_snapshot": new_dir.name,
        "old_selection": str(selection_dir), "new_selection": str(new_sel),
        "n": {"old": len(old_set), "new": len(new_set)},
        "entered": sorted(new_set - old_set), "left": sorted(old_set - new_set),
        "new_candidates_to_screen": sorted(pending - old_cand),
        "pending": sorted(pending),
        "carried": len(carry["carried"]), "recheck": carry["recheck"],
        "left_registry": sorted((old_set - new_set) & {r["vct_code"] for r in rd["removed"]}),
        "status_transitions": [{"from": a, "to": b, "studies": n} for (a, b), n in sorted(
            Counter((c["old"], c["new"]) for c in topic_changes if c["field"] == "status").items(),
            key=lambda x: (-x[1], x[0]))],
        "results_posted": sorted({c["vct_code"] for c in topic_changes if c["event"] == "results"}),
        "changes": topic_changes,
        "titles": {s["vct_code"]: s["title"] for s in new["studies"] + old["studies"]},
        "urls": {s["vct_code"]: s["url"] for s in new["studies"] + old["studies"]},
    }
    headline: dict[str, Any] = {}
    for key, sdir, sel in (("old", selection_dir, old), ("new", new_sel, new)):
        if sel["final"]["n"]:
            headline[key] = anmod.summary(anmod.analyze(sdir, root=root))
    td["headline"] = headline
    udir = new_sel / f"update_from_{td['old_snapshot']}"
    udir.mkdir(parents=True, exist_ok=True)
    (udir / "topic_diff.json").write_text(json.dumps(td, ensure_ascii=False, indent=1), encoding="utf-8")
    _csv(udir / "changes.csv", topic_changes, ["vct_code", "event", "field", "old", "new"])
    lang = language or spec.get("language") or "pt"
    fmts = formats or ["html", "docx", "pdf"]
    td["report"] = repmod.build(new_sel, language=lang, formats=fmts, root=root)
    td["diff_report"] = diffreport.build_topic(td, udir, lang, fmts)
    td["path"] = str(udir)
    return td


def topic_summary(td: dict[str, Any], limit: int = 10) -> dict[str, Any]:
    keys = ("topic", "old_snapshot", "new_snapshot", "new_selection", "n", "carried", "path")
    out = {k: td[k] for k in keys if k in td}
    for k in ("entered", "left", "new_candidates_to_screen", "recheck", "results_posted"):
        out[k] = td[k][:limit]
        out[f"{k}_count"] = len(td[k])
    out["status_transitions"] = td["status_transitions"][:limit]
    out["files"] = {"report": (td.get("report") or {}).get("files"), "what_changed": td.get("diff_report")}
    return out


# --------------------------------------------------------------------------- update routine
def update(selection_dirs: list[Path], *, root: Path | None = None, harvest: bool = True,
           language: str | None = None, formats: list[str] | None = None,
           progress: Any = None) -> dict[str, Any]:
    """The periodic routine: harvest today's snapshot (if not there yet), build tables and normalization, diff
    against the previous snapshot, update each topic and write the reports. Safe to schedule (cron/systemd)."""
    import asyncio

    from . import normalize as normmod
    from .report import diffreport

    out: dict[str, Any] = {"harvested": None}
    if harvest:
        sid = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        sdir = snapshot.snapshots_dir(root) / sid
        man_path = sdir / "manifest.json"
        if not (man_path.exists() and json.loads(man_path.read_text(encoding="utf-8")).get("complete")):
            asyncio.run(snapshot.harvest(sid, root=root, progress=progress))
            man = snapshot.build_tables(sdir)
            if not man["complete"]:
                raise RuntimeError(f"snapshot {sid} incomplete ({len(man['errors'])} errors); run update again")
            out["harvested"] = sid
        normmod.run(sdir, root)
    latest = resolve("latest", root)
    prev = previous_snapshot(latest)
    if prev:
        d = registry_diff(prev.name, latest.name, root=root)
        d["report"] = diffreport.build_registry(d, Path(d["path"]), language or "pt", formats or ["html"])
        out["registry"] = summary(d)
        out["registry"]["report"] = d["report"]
    out["topics"] = []
    for sel in selection_dirs:
        s = json.loads((Path(sel) / "selection.json").read_text(encoding="utf-8"))
        if s["snapshot"]["id"] >= latest.name:
            out["topics"].append({"selection": str(sel), "skipped": f"already on snapshot {latest.name}"})
            continue
        out["topics"].append(topic_summary(topic_update(Path(sel), latest.name, root=root, language=language,
                                                        formats=formats)))
    return out
