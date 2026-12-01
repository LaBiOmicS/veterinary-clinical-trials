"""Full-registry snapshots: harvest every study page, then build analysis tables.

Layout of a snapshot directory (``<data_dir>/snapshots/<id>/``)::

    raw/cards.json          every search card (registry categories, status)
    raw/pages/<VCT>.json    the study page's JSON islands (see parse.SNAPSHOT_ISLANDS)
    tables/*.csv            analysis tables (UTF-8, one header row)
    manifest.json           provenance: dates, versions, counts, SHA-256, field coverage, errors

No personal data is stored anywhere (raw/ included): contact name, e-mail and phone are dropped at harvest,
keeping only the institutional e-mail domain; e-mails and phone numbers inside free text are replaced.
Only the standard library is used, so the search MCP stays lightweight.
"""

from __future__ import annotations

import asyncio
import csv
import datetime as dt
import hashlib
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import __version__, parse
from .client import BASE_URL, RegistryClient, RegistryError

SNAPSHOT_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[._-][A-Za-z0-9]+)?$")
CATEGORY_FIELDS = ("species", "primaryField", "subfield", "interventionType", "financialIncentive")

TABLES: dict[str, list[str]] = {
    "studies": [
        "vct_code", "studypage_id", "title", "url", "status", "has_results", "start_date", "end_date",
        "date_issue",
        "start_year", "end_year", "duration_days", "legacy_ahsd", "institution_domain", "generic_email_domain",
        "iacuc_number", "avma_id", "nct_id", "randomized", "investigator_blinded", "owner_blinded",
        "control_group_therapy", "study_type", "diagnosis", "intervention", "description",
        "inclusion_criteria", "exclusion_criteria", "potential_benefits", "potential_risks",
        "funding_sources", "results_text", "n_sites", "n_investigators", "n_keywords",
        "n_secondary_outcomes", "page_active", "enrollment_finished",
    ],
    "categories": ["vct_code", "field", "label", "parent_label", "tag_path"],
    "funding_types": ["vct_code", "funding_type"],
    "sites": ["vct_code", "site_index", "facility", "city", "state", "country", "postal_code", "address",
              "lat", "lon"],
    "investigators": ["vct_code", "investigator_index", "name", "organization", "profile_url"],
    "outcomes": ["vct_code", "kind", "outcome_index", "name", "measure", "endpoint"],
    "keywords": ["vct_code", "keyword"],
    "links": ["vct_code", "name", "url"],
}

# Columns whose non-empty share is reported in the manifest (used later for report warnings).
COVERAGE_COLUMNS = (
    "start_date", "end_date", "institution_domain", "diagnosis", "intervention", "inclusion_criteria",
    "exclusion_criteria", "funding_sources", "results_text", "iacuc_number", "nct_id",
)


US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico",
}
CA_PROVINCES = {
    "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories", "NU": "Nunavut",
    "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec", "SK": "Saskatchewan", "YT": "Yukon",
}
_REGION_BY_NAME = {v.lower(): (k, "United States") for k, v in US_STATES.items()}
_REGION_BY_NAME.update({v.lower(): (k, "Canada") for k, v in CA_PROVINCES.items()})
_COUNTRY_ALIASES = {"united states": "United States", "usa": "United States", "us": "United States",
                    "u.s.a.": "United States", "canada": "Canada", "uk": "United Kingdom",
                    "united kingdom": "United Kingdom"}

redact = parse.redact  # kept for callers; the patterns live in parse
PLAUSIBLE_YEARS = (1990, dt.date.today().year + 10)


def site_region(state: str | None, address: str | None) -> tuple[str | None, str | None]:
    """(state/province code, country) from the parsed state code and the geocoded address."""
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    country = _COUNTRY_ALIASES.get(parts[-1].lower()) if parts else None
    if state in US_STATES:
        return state, country or "United States"
    if state in CA_PROVINCES:
        return state, country or "Canada"
    for part in parts:
        hit = _REGION_BY_NAME.get(part.lower())
        if hit:
            return hit[0], country or hit[1]
        code = part.split()[0] if part.split() else ""
        if re.fullmatch(r"[A-Z]{2}", code) and (len(part) == 2 or re.fullmatch(r"[A-Z]{2} [A-Z0-9 -]{3,10}", part)):
            if code in US_STATES:
                return code, country or "United States"
            if code in CA_PROVINCES:
                return code, country or "Canada"
    return state, country


def plausible_date(iso: str | None) -> str | None:
    return iso if iso and PLAUSIBLE_YEARS[0] <= int(iso[:4]) <= PLAUSIBLE_YEARS[1] else None


# --------------------------------------------------------------------------- locations
def data_dir() -> Path:
    """Persistent data directory: VCT_DATA_DIR, the host's plugin data dir, or the XDG data home."""
    for var in ("VCT_DATA_DIR", "PLUGIN_DATA", "CLAUDE_PLUGIN_DATA"):
        if os.environ.get(var):
            return Path(os.environ[var]).expanduser()
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "veterinary-clinical-trials"


def snapshots_dir(root: Path | None = None) -> Path:
    return (root or data_dir()) / "snapshots"


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def list_snapshots(root: Path | None = None) -> list[dict[str, Any]]:
    out = []
    base = snapshots_dir(root)
    if not base.exists():
        return out
    for d in sorted(p for p in base.iterdir() if p.is_dir()):
        m = d / "manifest.json"
        info: dict[str, Any] = {"id": d.name, "path": str(d)}
        if m.exists():
            man = json.loads(m.read_text(encoding="utf-8"))
            info.update(complete=man.get("complete", False), created=man.get("created_utc"),
                        studies=man.get("counts", {}).get("studies"), errors=len(man.get("errors", [])))
        else:
            info["complete"] = False
        out.append(info)
    return out


def latest_snapshot(root: Path | None = None) -> Path | None:
    done = [s for s in list_snapshots(root) if s.get("complete")]
    return Path(done[-1]["path"]) if done else None


# --------------------------------------------------------------------------- harvest
async def harvest(
    snapshot_id: str | None = None,
    *,
    root: Path | None = None,
    resume: bool = True,
    concurrency: int = 4,
    progress: Callable[[int, int], None] | None = None,
    client: RegistryClient | None = None,
) -> Path:
    """Fetch every card and study page into ``raw/``. Resumable: existing pages are kept."""
    sid = snapshot_id or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    if not SNAPSHOT_ID_RE.match(sid):
        raise ValueError("snapshot id must look like YYYY-MM-DD or YYYY-MM-DD_label")
    sdir = snapshots_dir(root) / sid
    manifest_path = sdir / "manifest.json"
    if manifest_path.exists() and json.loads(manifest_path.read_text(encoding="utf-8")).get("complete"):
        raise FileExistsError(f"snapshot {sid} is complete and immutable; use another id")
    pages_dir = sdir / "raw" / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    own_client = client is None
    client = client or RegistryClient()
    started = _now()
    try:
        cards_path = sdir / "raw" / "cards.json"
        if resume and cards_path.exists():
            cards = json.loads(cards_path.read_text(encoding="utf-8"))
        else:
            cards = parse.redact_deep([c for c in await client.all_cards() if not c.get("is_similar")])
            _write_json(cards_path, cards)

        todo = [c for c in cards
                if c.get("vct_code") and not (resume and (pages_dir / f"{c['vct_code']}.json").exists())]
        errors: list[dict[str, str]] = []
        done = len(cards) - len(todo)
        sem = asyncio.Semaphore(concurrency)

        async def fetch(card: dict[str, Any]) -> None:
            nonlocal done
            code = card["vct_code"]
            async with sem:
                try:
                    html = await client.study_page(card["absolute_url"])
                    _write_json(pages_dir / f"{code}.json", {
                        "vct_code": code,
                        "url": parse.clean_url(card.get("absolute_url")),
                        "fetched_utc": _now(),
                        "islands": parse.snapshot_islands(html),
                    })
                except (RegistryError, ValueError, KeyError, OSError) as exc:  # recorded, not fatal
                    errors.append({"vct_code": code, "error": f"{type(exc).__name__}: {exc}"})
            done += 1
            if progress:
                progress(done, len(cards))

        await asyncio.gather(*(fetch(c) for c in todo))
        _write_json(sdir / "raw" / "harvest_log.json",
                    {"started_utc": started, "finished_utc": _now(), "fetched": len(todo) - len(errors),
                     "skipped_existing": len(cards) - len(todo), "errors": errors})
    finally:
        if own_client:
            await client.aclose()
    return sdir


# --------------------------------------------------------------------------- tables
def _b(v: Any) -> str:
    return "" if v is None else ("true" if v is True else "false" if v is False else str(v))


def _year(iso: str | None) -> str:
    return iso[:4] if iso else ""


def _duration(start: str | None, end: str | None) -> str:
    if not (start and end):
        return ""
    return str((dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days)


def build_tables(sdir: Path) -> dict[str, Any]:
    """Turn ``raw/`` into ``tables/*.csv`` and write ``manifest.json``. Deterministic for a given raw/."""
    cards_path = sdir / "raw" / "cards.json"
    raw_cards = json.loads(cards_path.read_text(encoding="utf-8"))
    cards = parse.redact_deep(raw_cards)
    if cards != raw_cards:  # older snapshots: scrub personal data in place
        _write_json(cards_path, cards)
    pages_dir = sdir / "raw" / "pages"
    rows: dict[str, list[dict[str, Any]]] = {t: [] for t in TABLES}
    missing: list[str] = []

    for card in sorted(cards, key=lambda c: c.get("vct_code") or ""):
        code = card.get("vct_code")
        page_file = pages_dir / f"{code}.json"
        if not code or not page_file.exists():
            missing.append(code or f"id:{card.get('id')}")
            continue
        page = json.loads(page_file.read_text(encoding="utf-8"))
        clean = parse.sanitize_islands(page["islands"])
        if clean != page["islands"]:  # older snapshots: scrub personal data in place
            page["islands"] = clean
            _write_json(page_file, page)
        rec = parse.parse_islands(page["islands"], base_url=BASE_URL, url=page["url"])
        idx = parse.card_to_index(card, description_chars=0)
        dates, contact, ids = rec["dates"], rec["contact"], rec["registryIds"]
        design, elig = rec["design"], rec["eligibility"]
        start, end = plausible_date(dates["start"]), plausible_date(dates["end"])
        issues = []
        if dates["startRaw"] and not start:
            issues.append(f"start date not usable: {dates['startRaw']!r}")
        if dates["endRaw"] and not end:
            issues.append(f"end date not usable: {dates['endRaw']!r}")
        if start and end and end < start:
            issues.append("end before start")
            end = None

        rows["studies"].append({
            "vct_code": code, "studypage_id": ids["studypageId"], "title": rec["title"] or idx["title"],
            "url": page["url"], "status": idx["status"], "has_results": idx["hasResults"],
            "start_date": start, "end_date": end, "date_issue": "; ".join(issues),
            "start_year": _year(start), "end_year": _year(end), "duration_days": _duration(start, end),
            "legacy_ahsd": code.upper().startswith("VCT16"),
            "institution_domain": contact["institutionDomain"],
            "generic_email_domain": contact["genericEmailDomain"],
            "iacuc_number": ids["iacucNumber"], "avma_id": ids["avmaId"], "nct_id": ids["nctId"],
            "randomized": design["randomized"], "investigator_blinded": design["investigatorBlinded"],
            "owner_blinded": design["ownerBlinded"], "control_group_therapy": design["controlGroupTherapy"],
            "study_type": design["studyType"], "diagnosis": rec["diagnosis"], "intervention": rec["intervention"],
            "description": rec["description"], "inclusion_criteria": elig["inclusionCriteria"],
            "exclusion_criteria": elig["exclusionCriteria"], "potential_benefits": rec["potentialBenefits"],
            "potential_risks": rec["potentialRisks"], "funding_sources": rec["funding"]["sources"],
            "results_text": rec["studyResults"], "n_sites": len(rec["locations"]),
            "n_investigators": len(rec["investigators"]), "n_keywords": len(rec["keywords"]),
            "n_secondary_outcomes": len(rec["outcomes"]["secondary"]),
            "page_active": rec["page"]["active"], "enrollment_finished": rec["page"]["enrollmentFinished"],
        })
        for item in card.get("visible_sc_items") or []:
            parent, path = item.get("parent_label") or "", item.get("tag_path") or ""
            field = parse.CATEGORY_FIELDS.get(parent) or ("subfield" if path.startswith("primary-field-") else None)
            if field:
                rows["categories"].append({"vct_code": code, "field": field, "label": item.get("label"),
                                           "parent_label": parent, "tag_path": path})
        for t in rec["funding"]["types"]:
            rows["funding_types"].append({"vct_code": code, "funding_type": t})
        for i, loc in enumerate(rec["locations"]):
            state, country = site_region(loc.get("state"), loc.get("address"))
            rows["sites"].append({"vct_code": code, "site_index": i, "facility": loc.get("facility"),
                                  "city": loc.get("city"), "state": state, "country": country,
                                  "postal_code": loc.get("postalCode"), "address": loc.get("address"),
                                  "lat": loc.get("lat"), "lon": loc.get("lon")})
        for i, inv in enumerate(rec["investigators"]):
            rows["investigators"].append({"vct_code": code, "investigator_index": i, "name": inv["name"],
                                          "organization": inv["organization"], "profile_url": inv["profileUrl"]})
        prim = rec["outcomes"]["primary"]
        if prim:
            rows["outcomes"].append({"vct_code": code, "kind": "primary", "outcome_index": 0, **prim})
        for i, o in enumerate(rec["outcomes"]["secondary"], start=1):
            rows["outcomes"].append({"vct_code": code, "kind": "secondary", "outcome_index": i, **o})
        for kw in dict.fromkeys(k.strip() for k in rec["keywords"] if isinstance(k, str) and k.strip()):
            rows["keywords"].append({"vct_code": code, "keyword": kw})
        for lk in rec["links"]:
            rows["links"].append({"vct_code": code, **lk})

    redact_cols = {"studies": ("title", "diagnosis", "intervention", "description", "inclusion_criteria",
                               "exclusion_criteria", "potential_benefits", "potential_risks", "funding_sources",
                               "results_text"),
                   "outcomes": ("name", "measure", "endpoint"), "keywords": ("keyword",)}
    for table, cols in redact_cols.items():
        for r in rows[table]:
            for c in cols:
                r[c] = redact(r.get(c))

    tdir = sdir / "tables"
    tdir.mkdir(exist_ok=True)
    files: dict[str, Any] = {}
    for name, cols in TABLES.items():
        path = tdir / f"{name}.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            for r in rows[name]:
                w.writerow({k: _b(r.get(k)) for k in cols})
        files[f"tables/{name}.csv"] = {"rows": len(rows[name]), "sha256": _sha256(path)}

    studies = rows["studies"]
    n = len(studies) or 1
    coverage = {c: round(sum(1 for r in studies if r.get(c) not in (None, "")) / n, 4) for c in COVERAGE_COLUMNS}
    coverage["keywords_any"] = round(sum(1 for r in studies if r["n_keywords"]) / n, 4)
    coverage["sites_any"] = round(sum(1 for r in studies if r["n_sites"]) / n, 4)
    coverage["randomized_true"] = round(sum(1 for r in studies if r["randomized"]) / n, 4)

    log_path = sdir / "raw" / "harvest_log.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    errors = log.get("errors", []) + [{"vct_code": m, "error": "page missing from raw/"} for m in missing
                                      if m not in {e["vct_code"] for e in log.get("errors", [])}]
    manifest = {
        "snapshot_id": sdir.name,
        "complete": not missing,
        "source": BASE_URL,
        "plugin": {"name": "veterinary-clinical-trials", "version": __version__},
        "created_utc": log.get("started_utc"),
        "harvest_finished_utc": log.get("finished_utc"),
        "tables_built_utc": _now(),
        "counts": {"cards": len(cards), "studies": len(studies), "missing_pages": len(missing)},
        "field_coverage": coverage,
        "files": files,
        "errors": errors,
        "vocabulary": _vocabulary(rows),
        "notes": [
            ("No personal data is stored: contact name, e-mail and phone are dropped at harvest (only the "
             "institutional e-mail domain is kept), and e-mails/phones in free text become [email] / [telefone]."),
            "start/end dates outside the plausible range are blanked and explained in date_issue.",
            "legacy_ahsd = VCT16* codes migrated from the former AVMA Animal Health Studies Database.",
            "randomized/blinded=false can mean 'not reported'.",
        ],
    }
    manifest["drift"] = drift_against_previous(sdir, manifest)
    _write_json(sdir / "manifest.json", manifest)
    return manifest


def _vocabulary(rows: dict[str, list[dict[str, Any]]]) -> dict[str, list[str]]:
    """Registry vocabularies (category labels, statuses) — compared between snapshots to detect changes."""
    vocab: dict[str, set[str]] = {}
    for r in rows["categories"]:
        vocab.setdefault(r["field"], set()).add(r["label"])
    vocab["status"] = {r["status"] for r in rows["studies"] if r.get("status")}
    return {k: sorted(v) for k, v in sorted(vocab.items())}


DRIFT_COVERAGE_DROP = 0.10   # absolute drop in a field's coverage that signals a parsing/site change
DRIFT_STUDIES_DROP = 0.05


def drift_against_previous(sdir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Compare with the previous complete snapshot: lost studies, coverage drops, new or vanished labels.

    New labels are expected as the registry grows; coverage drops usually mean the site changed its page
    format and the parser needs attention, so they are reported as warnings.
    """
    prev = [s for s in list_snapshots(sdir.parent.parent) if s.get("complete") and s["id"] < sdir.name]
    if not prev:
        return {"previous": None, "warnings": [], "changes": {}}
    pman = json.loads((Path(prev[-1]["path"]) / "manifest.json").read_text(encoding="utf-8"))
    warnings, changes = [], {}
    n0, n1 = pman["counts"]["studies"], manifest["counts"]["studies"]
    changes["studies"] = {"previous": n0, "current": n1}
    if n0 and (n0 - n1) / n0 > DRIFT_STUDIES_DROP:
        warnings.append(f"studies dropped from {n0} to {n1}")
    for field, cov in manifest["field_coverage"].items():
        before = pman.get("field_coverage", {}).get(field)
        if before is not None and before - cov > DRIFT_COVERAGE_DROP:
            warnings.append(f"coverage of {field} fell from {before:.0%} to {cov:.0%} (site format change?)")
    pv, cv = pman.get("vocabulary", {}), manifest.get("vocabulary", {})
    for field in sorted(set(pv) | set(cv)):
        added, removed = sorted(set(cv.get(field, [])) - set(pv.get(field, []))), \
            sorted(set(pv.get(field, [])) - set(cv.get(field, [])))
        if added or removed:
            changes[field] = {"added": added, "removed": removed}
        if field in ("species", "status") and added:
            warnings.append(f"new {field} labels: {added} (check topic specs and dictionaries)")
    return {"previous": prev[-1]["id"], "warnings": warnings, "changes": changes}


async def create_snapshot(snapshot_id: str | None = None, **kwargs: Any) -> dict[str, Any]:
    sdir = await harvest(snapshot_id, **kwargs)
    return build_tables(sdir)
