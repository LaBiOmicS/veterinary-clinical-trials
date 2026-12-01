"""MCP server for the AVMA Veterinary Clinical Trials Registry (veterinaryclinicaltrials.org).

Tool surface mirrors the ClinicalTrials.gov MCP (search / count / field definitions / field values /
record / results / eligibility), adapted to the veterinary registry's data model.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter
from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from . import parse, snapshot
from .client import BASE_URL, RegistryClient, RegistryError

INSTRUCTIONS = """\
Use the vct_* tools to access the AVMA Veterinary Clinical Trials Registry (veterinaryclinicaltrials.org, \
formerly the AVMA Animal Health Studies Database) — public, read-only, ~860 veterinary studies in dogs, cats, \
horses and exotics/wildlife, mostly at North American veterinary schools and specialty hospitals. Studies are \
addressed by VCT code (VCT followed by 8 digits, e.g. VCT16000283); a study page URL also works. \
Typical workflow: vct_search_studies (compact index; filters on species, primaryField, subfield, \
interventionType, financialIncentive and status are exact category labels — discover them with \
vct_get_field_values) → vct_get_study_record (eligibility criteria, outcomes, funding, investigators, sites) → \
vct_get_study_results (posted results text and documents). Use vct_get_study_count with groupBy for cheap \
breakdowns and vct_find_eligible to match an animal patient (species + conditions + location) to recruiting \
studies. Status vocabulary: RECRUITING, COMPLETED, COMPLETED_WITH_RESULTS, SUSPENDED, PENDING. Records carry the \
planned start and end dates declared by the registrant (dates.start / dates.end; less reliable for VCT16 \
studies migrated from the old database); there are no trial phases, enrollment counts or completion dates. Geographic search uses a US ZIP code or \
lat/lon with a radius in miles. Inclusion/exclusion criteria are free text and are never machine-checked: \
read them before calling a study a match, and always tell owners to talk to their veterinarian and the \
study contact. The vct-guide skill carries the details. \
Scientometrics of a topic (the plugin computes every number; never compute them yourself): vct_topic_select → \
screening with vct_topic_adjudicate/vct_topic_review → vct_analyze → vct_report (HTML/DOCX/PDF in PT/EN/ES); \
vct_run does select + analyze + report in one call; vct_report_query reads any value of the results. \
Monitoring: vct_monitor (registry changes between snapshots; topic update on a newer snapshot keeping the \
screening)."""

mcp = _Server("veterinary-clinical-trials", instructions=INSTRUCTIONS)
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
_client: RegistryClient | None = None
_client_loop: asyncio.AbstractEventLoop | None = None


def client() -> RegistryClient:
    """Shared registry client, bound to the running event loop (httpx clients cannot cross loops)."""
    global _client, _client_loop
    loop = asyncio.get_running_loop()
    if _client is None or _client_loop is not loop:
        _client, _client_loop = RegistryClient(), loop
    return _client


StatusName = Literal["RECRUITING", "COMPLETED", "COMPLETED_WITH_RESULTS", "SUSPENDED", "PENDING"]
FieldName = Literal["species", "primaryField", "subfield", "interventionType", "financialIncentive", "status"]
SortName = Literal["relevance", "newest", "oldest"]

SPECIES_DESC = (
    "Species labels: Canine, Feline, Equine, Exotics/Wildlife, Agricultural animal (dog/cat/horse and "
    "Portuguese/Spanish names are accepted). A study matches when it lists any of the given species."
)
LABELS_DESC = (
    "Exact category labels, case-insensitive; a study matches when it carries any of them. Get valid labels "
    "with vct_get_field_values."
)


# --------------------------------------------------------------------------- helpers
def _as_list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    return [str(x) for x in v]


LOCATION_ALIASES = {"radiusmi": "radiusMi", "radius": "radiusMi", "radiusmiles": "radiusMi", "radius_mi": "radiusMi",
                    "distance": "radiusMi", "miles": "radiusMi", "zip": "zip", "zipcode": "zip", "zip_code": "zip",
                    "postalcode": "zip", "postal_code": "zip", "lat": "lat", "latitude": "lat", "lon": "lon",
                    "lng": "lon", "long": "lon", "longitude": "lon"}


def norm_location(loc: dict[str, Any] | None, name: str = "near") -> dict[str, Any] | None:
    """Canonical {zip | lat, lon, radiusMi}; common synonyms accepted, any other key rejected (never ignored)."""
    if not loc:
        return None
    out: dict[str, Any] = {}
    for k, v in loc.items():
        canon = LOCATION_ALIASES.get(str(k).lower())
        if canon is None:
            raise ValueError(f"{name}: unknown key {k!r}; use zip or lat+lon, plus radiusMi (miles)")
        out[canon] = v
    return out


def _geo_filter(near: dict[str, Any] | None) -> tuple[str, str, str] | None:
    near = norm_location(near)
    if not near:
        return None
    radius = near.get("radiusMi", 100)
    try:
        radius = round(float(radius))
    except (TypeError, ValueError) as exc:
        raise ValueError("near.radiusMi must be a number of miles") from exc
    if radius <= 0:
        raise ValueError("near.radiusMi must be positive")
    if near.get("zip"):
        z = str(near["zip"]).strip()
        if not re.fullmatch(r"\d{5}", z):
            raise ValueError("near.zip must be a 5-digit US ZIP code")
        return ("geoDistance", "locations", f"zip:{z}_{radius}")
    if near.get("lat") is not None and near.get("lon") is not None:
        lat, lon = float(near["lat"]), float(near["lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("near.lat/lon out of range")
        return ("geoDistance", "locations", f"{lat}_{lon}_{radius}")
    raise ValueError("near needs either zip or lat+lon (plus optional radiusMi)")


def _criteria(
    species: list[str] | None = None,
    primaryField: list[str] | None = None,
    subfield: list[str] | None = None,
    interventionType: list[str] | None = None,
    financialIncentive: list[str] | None = None,
    statusFilter: list[str] | None = None,
    vctCodes: list[str] | None = None,
    investigator: str | None = None,
) -> dict[str, Any]:
    crit: dict[str, Any] = {}
    if species:
        crit["species"] = {parse.norm_label(parse.norm_species(s)) for s in _as_list(species)}
    for name, val in (("primaryField", primaryField), ("subfield", subfield),
                      ("interventionType", interventionType), ("financialIncentive", financialIncentive)):
        if val:
            crit[name] = {parse.norm_label(x) for x in _as_list(val)}
    if statusFilter:
        crit["status"] = {parse.norm_status(s) for s in _as_list(statusFilter)}
    if vctCodes:
        codes = [c.strip().upper() for c in _as_list(vctCodes)]
        bad = [c for c in codes if not parse.VCT_RE.match(c)]
        if bad:
            raise ValueError(f"invalid VCT code(s): {bad} — expected VCT followed by 8 digits")
        crit["vctCodes"] = set(codes)
    if investigator:
        crit["investigator"] = parse.norm_label(investigator).split()
    return crit


async def _matching_cards(query: str | None, near: dict[str, Any] | None, sort: SortName,
                          crit: dict[str, Any]) -> list[dict[str, Any]]:
    filters = []
    geo = _geo_filter(near)
    if geo:
        filters.append(geo)
    # Narrow server-side when only recruiting studies are wanted (the site's own toggle).
    if crit.get("status") == {"RECRUITING"}:
        filters.append(("term", "studypage_status", "R"))
    sort_by, sort_dir = {"relevance": (None, None), "newest": ("date", "desc"), "oldest": ("date", "asc")}[sort]
    data = await client().search(query=(query or "").strip(), filters=filters, sort_by=sort_by,
                                 sort_direction=sort_dir)
    cards = [c for c in data["studies"] if not c.get("is_similar")]
    return [c for c in cards if parse.card_matches(c, crit)]


async def _resolve(identifier: str) -> tuple[str, str | None]:
    """Return (page_url, vct_code) for a VCT code or a study page URL."""
    ident = identifier.strip()
    if parse.VCT_RE.match(ident):
        code = ident.upper()
        try:
            url = await client().resolve_vct_code(code)
        except RegistryError:
            url = None
        if not url:
            raise RegistryError(f"{code} is not in the registry")
        return url, code
    if ident.startswith(("http://", "https://")):
        if "veterinaryclinicaltrials.org/" not in ident:
            raise ValueError("only veterinaryclinicaltrials.org study URLs are supported")
        return ident, None
    if ident.startswith("/s/"):
        return BASE_URL + ident, None
    raise ValueError("identifier must be a VCT code (VCT + 8 digits) or a veterinaryclinicaltrials.org study URL")


async def _card_index() -> dict[str, dict[str, Any]]:
    return {(c.get("vct_code") or "").upper(): c for c in await client().all_cards()}


async def _record(identifier: str) -> dict[str, Any]:
    url, code = await _resolve(identifier)
    page = await client().study_page(url)
    rec = parse.parse_study_page(page, base_url=BASE_URL, url=url)
    card = (await _card_index()).get((rec.get("vctCode") or code or "").upper())
    if card:
        idx = parse.card_to_index(card, description_chars=0)
        rec = {
            "vctCode": rec.get("vctCode") or idx["vctCode"],
            "title": rec["title"] or idx["title"],
            "status": idx["status"],
            "hasResults": idx["hasResults"],
            "species": idx["species"],
            "primaryField": idx["primaryField"],
            "subfield": idx["subfield"],
            "interventionType": idx["interventionType"],
            "financialIncentive": idx["financialIncentive"],
            **{k: v for k, v in rec.items() if k not in ("vctCode", "title")},
        }
    return rec


def _error(exc: Exception) -> dict[str, Any]:
    return {"error": str(exc)}


# --------------------------------------------------------------------------- tools
@mcp.tool(annotations=READ_ONLY)
async def vct_search_studies(
    query: Annotated[str | None, Field(description=(
        "Free-text search across title, description, diagnosis, keywords, intervention and investigator, using "
        "the registry's own relevance ranking. E.g. 'lymphoma', 'osteoarthritis', 'CHOP', 'hemangiosarcoma'."
    ))] = None,
    species: Annotated[list[str] | None, Field(description=SPECIES_DESC)] = None,
    primaryField: Annotated[list[str] | None, Field(description=(
        "Primary clinical field, e.g. Oncology, Cardiology, Internal medicine, Neurology/Neurosurgery, "
        "Orthopedics, Dermatology. " + LABELS_DESC))] = None,
    subfield: Annotated[list[str] | None, Field(description=(
        "Sub-field under a primary field, e.g. 'Lymphoma or leukemia', 'Osteosarcoma'. " + LABELS_DESC))] = None,
    interventionType: Annotated[list[str] | None, Field(description=(
        "E.g. Drug, Biologic/Vaccine, Device, Diagnostic, Radiation, Surgery/Other procedure, "
        "Dietary/Nutraceutical, 'None - sample collection only'. " + LABELS_DESC))] = None,
    financialIncentive: Annotated[list[str] | None, Field(description=(
        "Who pays, e.g. 'Fully funded including initial screening', 'Partially funded', 'Unfunded'. "
        + LABELS_DESC))] = None,
    statusFilter: Annotated[list[StatusName] | None, Field(description=(
        "Study status(es). Omit for all. RECRUITING = open to enrolment."))] = None,
    near: Annotated[dict[str, Any] | None, Field(description=(
        "Geographic filter on study sites: {zip: '43210', radiusMi: 100} for a US ZIP code, or "
        "{lat, lon, radiusMi}. radiusMi defaults to 100."))] = None,
    investigator: Annotated[str | None, Field(description=(
        "Filter by lead investigator name (all given name tokens must appear)."))] = None,
    vctCodes: Annotated[list[str] | None, Field(description="Restrict to these VCT codes (batch lookup).")] = None,
    sort: Annotated[SortName, Field(description=(
        "relevance (default; registry ranking), newest or oldest (registry posting date)."))] = "relevance",
    pageSize: Annotated[int, Field(ge=1, le=100, description="Results per page (1-100, default 10).")] = 10,
    pageToken: Annotated[str | None, Field(description=(
        "Pagination cursor: a previous response's nextPageToken, passed back with the same criteria."))] = None,
    includeDescription: Annotated[bool, Field(description=(
        "Return each study's full description instead of a ~280-character summary."))] = False,
) -> dict[str, Any]:
    """Search veterinary clinical studies in the AVMA Veterinary Clinical Trials Registry.

    Combines the registry's full-text relevance search and location search with exact filters on species,
    clinical field, sub-field, intervention type, financial incentive, status and investigator. Returns a
    compact per-study index (VCT code, title, status, categories, lead investigator, URL, summary) with
    totalCount and a nextPageToken. Fetch full protocol details with vct_get_study_record.
    """
    try:
        crit = _criteria(species, primaryField, subfield, interventionType, financialIncentive,
                         statusFilter, vctCodes, investigator)
        cards = await _matching_cards(query, near, sort, crit)
        offset = int(pageToken) if pageToken else 0
        if offset < 0:
            raise ValueError("invalid pageToken")
        page = cards[offset: offset + pageSize]
        desc_chars = 100_000 if includeDescription else 280
        out: dict[str, Any] = {
            "totalCount": len(cards),
            "shown": len(page),
            "offset": offset,
            "studies": [parse.card_to_index(c, description_chars=desc_chars) for c in page],
        }
        if offset + pageSize < len(cards):
            out["nextPageToken"] = str(offset + pageSize)
        if near:
            out["note"] = ("Location filtering is done by the registry on study sites; call vct_get_study_record "
                           "with nearLocation for per-site distances.")
        return parse.prune(out)
    except (RegistryError, ValueError) as exc:
        return _error(exc)


@mcp.tool(annotations=READ_ONLY)
async def vct_get_study_count(
    query: Annotated[str | None, Field(description="Free-text search, as in vct_search_studies.")] = None,
    species: Annotated[list[str] | None, Field(description=SPECIES_DESC)] = None,
    primaryField: Annotated[list[str] | None, Field(description=LABELS_DESC)] = None,
    subfield: Annotated[list[str] | None, Field(description=LABELS_DESC)] = None,
    interventionType: Annotated[list[str] | None, Field(description=LABELS_DESC)] = None,
    financialIncentive: Annotated[list[str] | None, Field(description=LABELS_DESC)] = None,
    statusFilter: Annotated[list[StatusName] | None, Field(description="Study status(es). Omit for all.")] = None,
    near: Annotated[dict[str, Any] | None, Field(description="{zip, radiusMi} or {lat, lon, radiusMi}.")] = None,
    investigator: Annotated[str | None, Field(description="Lead investigator name filter.")] = None,
    groupBy: Annotated[list[FieldName] | None, Field(description=(
        "Optional breakdown(s) of the matching studies by field, e.g. ['status'] or ['species', "
        "'primaryField']. A study with several labels in a field counts once under each."))] = None,
) -> dict[str, Any]:
    """Count registry studies matching the criteria without fetching study data, with optional breakdowns.

    Use for quick statistics, e.g. how many recruiting oncology studies in cats, or the status distribution
    of osteosarcoma studies (groupBy=['status']).
    """
    try:
        crit = _criteria(species, primaryField, subfield, interventionType, financialIncentive,
                         statusFilter, None, investigator)
        cards = await _matching_cards(query, near, "relevance", crit)
        out: dict[str, Any] = {"totalCount": len(cards)}
        if groupBy:
            breakdown: dict[str, dict[str, int]] = {}
            for field in groupBy:
                counter: Counter[str] = Counter()
                for c in cards:
                    idx = parse.card_to_index(c, description_chars=0)
                    vals = [idx["status"]] if field == "status" else idx.get(field) or ["(none)"]
                    counter.update(vals)
                breakdown[field] = dict(counter.most_common())
            out["breakdown"] = breakdown
        return out
    except (RegistryError, ValueError) as exc:
        return _error(exc)


FIELD_DEFINITIONS: list[dict[str, str]] = [
    {"field": "vctCode", "type": "string", "where": "index, record",
     "description": "Registry identifier: VCT + 8 digits; the 2 digits after VCT are the registration year."},
    {"field": "title", "type": "string", "where": "index, record", "description": "Study title."},
    {"field": "status", "type": "enum", "where": "index, record, filter, groupBy",
     "description": "RECRUITING, COMPLETED, COMPLETED_WITH_RESULTS, SUSPENDED, PENDING."},
    {"field": "hasResults", "type": "boolean", "where": "index, record",
     "description": "True when status is COMPLETED_WITH_RESULTS."},
    {"field": "species", "type": "label[]", "where": "index, record, filter, groupBy",
     "description": "Canine, Feline, Equine, Exotics/Wildlife."},
    {"field": "primaryField", "type": "label[]", "where": "index, record, filter, groupBy",
     "description": "Clinical specialty (Oncology, Cardiology, Internal medicine, ...)."},
    {"field": "subfield", "type": "label[]", "where": "index, record, filter, groupBy",
     "description": "Sub-specialty under a primary field (e.g. Lymphoma or leukemia)."},
    {"field": "interventionType", "type": "label[]", "where": "index, record, filter, groupBy",
     "description": "Drug, Biologic/Vaccine, Device, Diagnostic, Radiation, Surgery/Other procedure, ..."},
    {"field": "financialIncentive", "type": "label[]", "where": "index, record, filter, groupBy",
     "description": "Cost coverage for owners (fully/partially funded, unfunded, ...)."},
    {"field": "investigator", "type": "string", "where": "index, filter", "description": "Lead investigator."},
    {"field": "url", "type": "string", "where": "index, record", "description": "Public study page (owner sign-up)."},
    {"field": "description", "type": "text", "where": "record (summary in index)", "description": "Lay summary."},
    {"field": "diagnosis", "type": "text", "where": "record", "description": "Target diagnosis/condition."},
    {"field": "keywords", "type": "string[]", "where": "record", "description": "Registrant keywords."},
    {"field": "intervention", "type": "text", "where": "record", "description": "Intervention name."},
    {"field": "eligibility.inclusionCriteria", "type": "text", "where": "record",
     "description": "Free-text inclusion criteria (not machine-checked)."},
    {"field": "eligibility.exclusionCriteria", "type": "text", "where": "record",
     "description": "Free-text exclusion criteria (not machine-checked)."},
    {"field": "design.randomized / investigatorBlinded / ownerBlinded", "type": "boolean", "where": "record",
     "description": "Randomisation and masking as declared by the registrant (often left unset = false)."},
    {"field": "outcomes.primary / outcomes.secondary[]", "type": "object", "where": "record, results",
     "description": "Outcome name, how it is measured, and its endpoint."},
    {"field": "potentialBenefits / potentialRisks", "type": "text", "where": "record",
     "description": "Benefits and risks to the animal as stated for owners."},
    {"field": "dates.start / dates.end", "type": "date", "where": "record",
     "description": "Planned study start and end declared by the registrant (VCT16 migrated studies: less "
                    "reliable). Not an actual completion date."},
    {"field": "registryIds", "type": "object", "where": "record",
     "description": "StudyPages id, IACUC number, AVMA id, NCT id and study code, when declared."},
    {"field": "funding.sources / funding.types", "type": "text / enum[]", "where": "record",
     "description": "Funder names; types among government, foundation, company, institution, none."},
    {"field": "studyResults", "type": "text", "where": "record, results",
     "description": "Results text posted by the registrant (often empty)."},
    {"field": "investigators[]", "type": "object", "where": "record",
     "description": "Name, organization, department and profile URL."},
    {"field": "locations[]", "type": "object", "where": "record",
     "description": "Facility, city/state/ZIP, lat/lon; distanceMi when nearLocation is given."},
    {"field": "links[] / documents[]", "type": "object", "where": "record, results",
     "description": "Contact/investigator URLs, legacy AVMA record link, attached PDFs."},
]


@mcp.tool(annotations=READ_ONLY)
async def vct_get_field_definitions() -> dict[str, Any]:
    """Describe the fields returned and filterable by the vct_* tools (the registry's data model).

    The registry has no phases, enrollment counts or actual completion dates (only the planned start/end dates
    declared by the registrant); categorical filters use exact labels
    listed by vct_get_field_values.
    """
    return {"fields": FIELD_DEFINITIONS}


@mcp.tool(annotations=READ_ONLY)
async def vct_get_field_values(
    fields: Annotated[list[FieldName], Field(min_length=1, description=(
        "Field(s) to list valid values for, with study counts across the whole registry."))],
    statusFilter: Annotated[list[StatusName] | None, Field(description=(
        "Optionally count only studies with these statuses (e.g. ['RECRUITING'])."))] = None,
) -> dict[str, Any]:
    """List the valid labels of categorical fields (species, primaryField, subfield, interventionType,
    financialIncentive, status) with the number of studies carrying each. Use before filtering."""
    try:
        crit = _criteria(statusFilter=statusFilter)
        cards = [c for c in await client().all_cards() if parse.card_matches(c, crit)]
        out: dict[str, Any] = {"studiesCounted": len(cards), "values": {}}
        for field in fields:
            if field == "subfield":  # same label (e.g. "Other") can sit under several primary fields
                pairs: Counter[tuple[str, str]] = Counter()
                for c in cards:
                    for item in c.get("visible_sc_items") or []:
                        if (item.get("tag_path") or "").startswith("primary-field-") and \
                                item.get("parent_label") not in parse.CATEGORY_FIELDS:
                            pairs[(item["label"], item.get("parent_label") or "")] += 1
                out["values"][field] = [{"value": lab, "primaryField": par, "count": n}
                                        for (lab, par), n in pairs.most_common()]
                continue
            counter: Counter[str] = Counter()
            for c in cards:
                idx = parse.card_to_index(c, description_chars=0)
                counter.update([idx["status"]] if field == "status" else idx.get(field) or [])
            out["values"][field] = [{"value": k, "count": v} for k, v in counter.most_common()]
        return out
    except (RegistryError, ValueError) as exc:
        return _error(exc)


@mcp.tool(annotations=READ_ONLY)
async def vct_get_study_record(
    identifier: Annotated[str, Field(description=(
        "VCT code (e.g. VCT16000283) or a veterinaryclinicaltrials.org study page URL."))],
    locationLimit: Annotated[int | None, Field(ge=0, description=(
        "Optional cap on returned sites; 0 leaves them out. Omit for all."))] = None,
    nearLocation: Annotated[dict[str, Any] | None, Field(description=(
        "{lat, lon, radiusMi?}: keep sites within radiusMi (all sites when omitted), nearest first, each with "
        "distanceMi. Sites without coordinates are dropped."))] = None,
) -> dict[str, Any]:
    """Fetch one study's full record: description, diagnosis, intervention, inclusion/exclusion criteria,
    design (randomisation, masking), primary/secondary outcomes, benefits and risks, funding,
    investigators, study sites with coordinates, contact links and posted results."""
    try:
        rec = await _record(identifier)
        locs = rec.get("locations") or []
        total = len(locs)
        filters: dict[str, Any] = {}
        nearLocation = norm_location(nearLocation, "nearLocation")
        if nearLocation:
            if nearLocation.get("lat") is None or nearLocation.get("lon") is None:
                raise ValueError("nearLocation needs lat and lon")
            radius = nearLocation.get("radiusMi")
            locs = parse.filter_locations_near(locs, float(nearLocation["lat"]), float(nearLocation["lon"]),
                                               float(radius) if radius is not None else None)
            filters["nearLocation"] = nearLocation
        if locationLimit is not None:
            locs = locs[:locationLimit]
        if len(locs) != total:
            filters["locationsTotal"] = total
        rec["locations"] = locs
        if filters:
            rec["filtersApplied"] = filters
        return parse.prune(rec)
    except (RegistryError, ValueError) as exc:
        return _error(exc)


@mcp.tool(annotations=READ_ONLY)
async def vct_get_study_results(
    identifiers: Annotated[list[str], Field(min_length=1, description=(
        "VCT codes or study URLs; up to 20 per call, further ones come back in deferred."))],
) -> dict[str, Any]:
    """Fetch posted results for one or more studies: the results text, the outcomes the study declared,
    attached documents and external links (e.g. the legacy AVMA record or a publication). Results are posted
    for few studies (hasResults=true means status COMPLETED_WITH_RESULTS); when none are posted the entry says
    so and lists the declared outcomes and links where results may be found."""
    ids = list(dict.fromkeys(i.strip() for i in identifiers if i and i.strip()))
    batch, deferred = ids[:20], ids[20:]

    async def one(ident: str) -> dict[str, Any]:
        try:
            rec = await _record(ident)
        except (RegistryError, ValueError) as exc:
            return {"identifier": ident, "error": str(exc)}
        posted = bool(rec.get("studyResults")) or bool(rec.get("documents"))
        entry = {
            "vctCode": rec.get("vctCode"),
            "title": rec.get("title"),
            "status": rec.get("status"),
            "hasResults": rec.get("hasResults", False),
            "resultsPosted": posted,
            "studyResults": rec.get("studyResults"),
            "outcomes": rec.get("outcomes"),
            "documents": rec.get("documents"),
            "links": rec.get("links"),
            "url": rec.get("url"),
        }
        if not posted:
            entry["note"] = ("No results text or documents are posted on the registry for this study; check the "
                             "links and the literature (e.g. search the title or investigator on PubMed).")
        return parse.prune(entry)

    results = await asyncio.gather(*(one(i) for i in batch))
    out: dict[str, Any] = {"studies": list(results)}
    if deferred:
        out["deferred"] = deferred
    return out


@mcp.tool(annotations=READ_ONLY)
async def vct_find_eligible(
    species: Annotated[str, Field(description="Animal species: Canine, Feline, Equine or Exotics/Wildlife "
                                              "(dog, cat, horse, cão, gato... accepted).")],
    conditions: Annotated[list[str], Field(min_length=1, description=(
        "Diagnoses or problems, e.g. ['lymphoma'], ['osteoarthritis', 'hip dysplasia'], ['chronic kidney "
        "disease']. Each is run through the registry's full-text search."))],
    location: Annotated[dict[str, Any] | None, Field(description=(
        "Where the owner can travel: {zip: '80523', radiusMi: 200} or {lat, lon, radiusMi}. With lat/lon each "
        "candidate gets its sites within the radius, nearest first, with distanceMi. Omit to search everywhere."
    ))] = None,
    recruitingOnly: Annotated[bool, Field(description="Only studies currently recruiting (default true).")] = True,
    breed: Annotated[str | None, Field(description=(
        "Optional breed, used only to flag candidates whose text mentions it (breed-specific studies)."))] = None,
    maxResults: Annotated[int, Field(ge=1, le=30, description="Maximum candidates (default 10, max 30).")] = 10,
    locationLimit: Annotated[int, Field(ge=0, le=50, description="Max sites returned per candidate.")] = 5,
) -> dict[str, Any]:
    """Find candidate veterinary studies for an animal patient.

    Matches species, status and location exactly and conditions through the registry's full-text search,
    then ranks studies whose title or diagnosis mention a requested condition first. Each candidate returns
    its diagnosis, inclusion and exclusion criteria, cost coverage, investigators, contact links, sites and
    the sign-up page. Inclusion/exclusion criteria are NOT checked: review each candidate's criteria before
    presenting it as a match, and advise the owner to discuss it with their veterinarian.
    """
    try:
        sp = parse.norm_species(species)
        crit = _criteria(species=[sp], statusFilter=["RECRUITING"] if recruitingOnly else None)
        near = norm_location(location, "location")
        if near is not None and "radiusMi" not in near:
            near["radiusMi"] = 100

        hits: dict[str, dict[str, Any]] = {}
        matched_by: dict[str, set[str]] = {}
        order: dict[str, int] = {}
        for cond in conditions:
            for rank, card in enumerate(await _matching_cards(cond, near, "relevance", crit)):
                code = card.get("vct_code")
                hits[code] = card
                matched_by.setdefault(code, set()).add(cond)
                order[code] = min(order.get(code, 10**6), rank)

        def score(code: str) -> tuple[int, int, int]:
            card = hits[code]
            title = parse.norm_label(card.get("name") or "")
            direct = sum(1 for c in matched_by[code] if parse.norm_label(c) in title)
            return (-direct, -len(matched_by[code]), order[code])

        ranked = sorted(hits, key=score)
        shown = ranked[:maxResults]

        async def candidate(code: str) -> dict[str, Any]:
            idx = parse.card_to_index(hits[code], description_chars=400)
            try:
                rec = await _record(code)
            except (RegistryError, ValueError) as exc:
                return {**idx, "matchedConditions": sorted(matched_by[code]), "recordError": str(exc)}
            locs = rec.get("locations") or []
            if near and near.get("lat") is not None and near.get("lon") is not None:
                locs = parse.filter_locations_near(locs, float(near["lat"]), float(near["lon"]),
                                                   float(near["radiusMi"]))
            text = parse.norm_label(" ".join([rec.get("title", ""), rec.get("description", ""),
                                              rec.get("diagnosis", ""),
                                              (rec.get("eligibility") or {}).get("inclusionCriteria", "")]))
            head = parse.norm_label(rec.get("title", "") + " " + rec.get("diagnosis", ""))
            cand = {
                **idx,
                "matchedConditions": sorted(matched_by[code]),
                "conditionInDiagnosisOrTitle": any(parse.norm_label(c) in head for c in matched_by[code]),
                "diagnosis": rec.get("diagnosis"),
                "intervention": rec.get("intervention"),
                "eligibility": rec.get("eligibility"),
                "potentialBenefits": rec.get("potentialBenefits"),
                "potentialRisks": rec.get("potentialRisks"),
                "investigators": rec.get("investigators"),
                "links": rec.get("links"),
                "sites": locs[:locationLimit],
                "sitesTotal": len(rec.get("locations") or []),
                "signUpPage": rec.get("url"),
            }
            if breed:
                cand["breedMentioned"] = parse.norm_label(breed) in text
            return cand

        candidates = await asyncio.gather(*(candidate(c) for c in shown))
        out: dict[str, Any] = {
            "searchCriteria": {"species": sp, "conditions": conditions, "location": near,
                               "recruitingOnly": recruitingOnly},
            "totalMatches": len(ranked),
            "shown": len(candidates),
            "candidates": list(candidates),
            "caveat": ("Candidates match species, status, location and a full-text condition search only. "
                       "Inclusion/exclusion criteria were not evaluated: read them, and have the owner contact "
                       "the study team through the sign-up page or links together with their veterinarian."),
        }
        if len(ranked) > len(candidates):
            out["truncated"] = True
        return parse.prune(out)
    except (RegistryError, ValueError) as exc:
        return _error(exc)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                                      openWorldHint=True))
async def vct_snapshot(
    action: Annotated[Literal["list", "create", "build", "normalize"], Field(description=(
        "list: existing snapshots. create: harvest the whole registry (every study page, ~5-10 min, resumable: "
        "run again to continue an interrupted harvest) and build the analysis tables. build: rebuild the "
        "tables of an existing snapshot from its stored raw pages, without network access. normalize: "
        "institutions, funders, outcome classes and terms for a snapshot (create/build also run it); returns "
        "coverage, warnings and what needs curation."))] = "list",
    snapshotId: Annotated[str | None, Field(description=(
        "Snapshot id, YYYY-MM-DD or YYYY-MM-DD_label. Default: today's UTC date (create) or the latest "
        "complete snapshot (build)."))] = None,
) -> dict[str, Any]:
    """Create and list dated snapshots of the full AVMA registry for scientometric analysis.

    A snapshot stores every study's page data plus tables (studies, categories, funding types, sites,
    investigators, outcomes, keywords, links) and a manifest with counts, SHA-256 and field coverage, so any
    analysis can cite exactly which registry state it used. Complete snapshots are immutable.
    """
    try:
        if action == "list":
            return {"dataDir": str(snapshot.data_dir()), "snapshots": snapshot.list_snapshots()}
        from vct_sciento import normalize as normmod

        if action == "normalize":
            sdir = (snapshot.snapshots_dir() / snapshotId) if snapshotId else snapshot.latest_snapshot()
            if not sdir or not (sdir / "manifest.json").exists():
                raise ValueError("snapshot not found; create one first")
            res = await asyncio.to_thread(normmod.run, sdir)
            return {k: res[k] for k in ("path", "snapshot_id", "coverage", "warnings", "to_curate")}
        if action == "create":
            sdir = await snapshot.harvest(snapshotId, client=client())
        else:
            sdir = (snapshot.snapshots_dir() / snapshotId) if snapshotId else snapshot.latest_snapshot()
            if not sdir or not sdir.exists():
                raise ValueError("snapshot not found; create one first")
        man = await asyncio.to_thread(snapshot.build_tables, sdir)
        out = {"path": str(sdir), **{k: man[k] for k in ("snapshot_id", "complete", "counts", "field_coverage",
                                                         "drift")}, "errors": man["errors"][:20]}
        if man["complete"]:
            res = await asyncio.to_thread(normmod.run, sdir)
            out["normalization"] = {k: res[k] for k in ("path", "coverage", "warnings")}
        return out
    except (RegistryError, ValueError, FileExistsError) as exc:
        return _error(exc)


LOCAL_WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)


@mcp.tool(annotations=LOCAL_WRITE)
async def vct_topic_select(
    topic: Annotated[str, Field(description=(
        "The research topic in free text, any of PT/EN/ES (e.g. 'osteossarcoma canino', 'feline CKD'). With no "
        "'terms', it is mapped to English registry terms and species through the plugin's dictionaries."))],
    terms: Annotated[list[str] | None, Field(description=(
        "English phrases to match (whole phrase, accent/case-insensitive, simple plurals). Overrides the "
        "dictionary draft. Refine with the returned 'suggested_terms'."))] = None,
    excludeTerms: Annotated[list[str] | None, Field(description=(
        "Phrases that exclude a study when found in its title/diagnosis/keywords/sub-field."))] = None,
    species: Annotated[list[str] | None, Field(description=(
        "Restrict to: Canine, Feline, Equine, Exotics/Wildlife, Agricultural animal."))] = None,
    categories: Annotated[dict[str, list[str]] | None, Field(description=(
        "Exact registry labels that also count as a strong signal, e.g. {'subfield': ['Epilepsy']}. Keys: "
        "species, primaryField, subfield, interventionType, financialIncentive."))] = None,
    status: Annotated[list[str] | None, Field(description="Restrict to these statuses.")] = None,
    startYears: Annotated[list[int] | None, Field(description="[first, last] start year.")] = None,
    snapshotId: Annotated[str, Field(description="Snapshot to use (default: latest complete).")] = "latest",
) -> dict[str, Any]:
    """Select the AVMA registry studies of a topic, deterministically, from a local snapshot.

    Every candidate gets a decision with its reason: included (term in title/diagnosis, or two strong
    signals), review (term only in weak fields or a single strong signal), excluded (term only in exclusion
    criteria, exclusion term, or outside species/status/years). Results are written to the data directory
    (selection.json + revisao.csv for manual review); the response is a summary. Do not edit counts by hand:
    change the spec and run again, or record manual decisions with vct_topic_review.
    """
    from vct_sciento import select as selmod
    from vct_sciento import spec as specmod

    try:
        spec = specmod.draft_from_topic(topic)
        draft = spec.pop("_draft")
        for key, value in (("terms", terms), ("exclude_terms", excludeTerms), ("species", species),
                           ("categories", categories), ("status", status), ("start_years", startYears)):
            if value is not None:
                spec[key] = value
        spec["snapshot"] = snapshotId
        result = await asyncio.to_thread(selmod.select, spec)
        out = await asyncio.to_thread(selmod.write, result)
        return {**selmod.summary(result), "dictionary": draft, "selectionDir": str(out),
                "reviewSheet": str(out / "revisao.csv")}
    except (specmod.SpecError, FileNotFoundError, KeyError) as exc:
        return _error(exc)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                                      openWorldHint=False))
async def vct_topic_adjudicate(
    selectionDir: Annotated[str, Field(description="The 'selectionDir' returned by vct_topic_select.")],
    which: Annotated[Literal["pending", "review", "sample", "all"], Field(description=(
        "pending (default): candidates the agent has not screened yet. review: rule 'review' only. sample: the "
        "random audit sample (for human checking). all: every candidate."))]
    = "pending",
    limit: Annotated[int, Field(ge=1, le=50)] = 25,
    offset: Annotated[int, Field(ge=0)] = 0,
) -> dict[str, Any]:
    """Evidence packet for screening EVERY candidate of a topic against the spec's eligibility criteria.

    Returns the inclusion (I*) and exclusion (E*) criteria, the guide, and per study: automatic decision and
    reason, title, diagnosis, species, sub-fields, keywords and the snippets where the terms occur ([[term]]
    marks the hit). Screen all candidates (including those the rule excluded): for each, check every
    criterion using only this text, then record with vct_topic_review(reviewer='agente', decisions,
    justifications, criteria). Page with offset/next_offset until 'pending' returns total 0. The plugin then
    writes the screening report (triagem.md / triagem.csv).
    """
    from pathlib import Path

    from vct_sciento import select as selmod

    try:
        return await asyncio.to_thread(selmod.adjudication_packet, Path(selectionDir).expanduser(), which,
                                       limit, offset)
    except (FileNotFoundError, KeyError, ValueError) as exc:
        return _error(exc)


@mcp.tool(annotations=LOCAL_WRITE)
async def vct_topic_review(
    selectionDir: Annotated[str, Field(description="The 'selectionDir' returned by vct_topic_select.")],
    reviewer: Annotated[Literal["agente", "humano"], Field(description=(
        "agente: your own adjudication from vct_topic_adjudicate (values incluir/excluir/incerto, justification "
        "required). humano: decisions the user stated or explicitly approved (incluir/excluir). Never record "
        "your own judgement as 'humano'."))] = "agente",
    decisions: Annotated[dict[str, str] | None, Field(description=(
        "VCT code → decision. '' clears one. Omit to just re-apply the sheet as the user filled it."))] = None,
    justifications: Annotated[dict[str, str] | None, Field(description=(
        "VCT code → short justification (agent; required for each agent decision) or note (human)."))] = None,
    criteria: Annotated[dict[str, dict[str, list[str]]] | None, Field(description=(
        "Agent only. VCT code → {'inclusion_met': ['I1', ...], 'exclusion_applied': ['E2', ...]}, using the "
        "criteria ids from vct_topic_adjudicate. Required for incluir/excluir and checked for consistency: "
        "incluir = all inclusion met and no exclusion applied; excluir = some inclusion not met or some "
        "exclusion applied. A batch with any inconsistent decision is rejected whole."))] = None,
) -> dict[str, Any]:
    """Record agent or human review decisions on a topic selection and return the final set and fidelity metrics.

    Precedence in the final set: human > agent > automatic rule; 'incerto' stays pending for the user. Metrics
    (computed by the plugin): precision of the automatic inclusion on the random audit sample, as judged by the
    agent and by the human (with Wilson 95% CI), and agent-human agreement and Cohen's kappa.
    """
    from pathlib import Path

    from vct_sciento import select as selmod

    try:
        sdir = Path(selectionDir).expanduser()
        if decisions or justifications:
            result = await asyncio.to_thread(selmod.record_decisions, sdir, decisions or {}, reviewer,
                                             justifications, criteria)
        else:
            result = await asyncio.to_thread(selmod.apply_review, sdir)
        f = result["final"]
        return {"final": {k: f[k] for k in ("n", "pending_review", "included_by_source")},
                "pendingCodes": f["pending_codes"][:50], "review": result["review"], "selectionDir": str(sdir),
                "screeningReport": str(sdir / "triagem.md"), "screeningTable": str(sdir / "triagem.csv")}
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return _error(exc)


@mcp.tool(annotations=LOCAL_WRITE)
async def vct_analyze(
    selectionDir: Annotated[str, Field(description="The 'selectionDir' of a screened topic selection.")],
    params: Annotated[dict[str, Any] | None, Field(description=(
        "Optional network parameters (unset = size rules): resolution (Leiden/CPM, default 1.0), "
        "term_min_occurrences, max_nodes (100), keep_search_terms (false), layout_starts, cluster_starts, seed, "
        "max_items_per_study (25). Change them only when the user asks, and say so in the answer."))] = None,
) -> dict[str, Any]:
    """Run the plugin's scientometric analyses of a topic, compared with the rest of the registry.

    Descriptive blocks: production (by start year, trend, duration, status), profile (species, field,
    sub-field, intervention, owner cost coverage), funding, institutions and geography (rankings,
    concentration, multicenter, states), investigators (Lotka), design, transparency and terms.
    Networks (VOSviewer method: association strength, VOS layout, Leiden clusters, sensitivity, overlays):
    institution collaboration, funder × institution, term co-occurrence. Thematic structure: thematic map
    (Callon centrality × density), themes by period, trend topics, conceptual structure (MCA + k-means),
    three-field flows. Analyses that the topic size cannot support are omitted with a warning.
    Returns headline numbers and warnings; the full output is results.json and tables/ under the returned
    path. Report the plugin's numbers as they are; never compute or adjust numbers yourself.
    """
    from pathlib import Path

    from vct_sciento import analysis as anmod

    try:
        res = await asyncio.to_thread(anmod.analyze, Path(selectionDir).expanduser(), params=params)
        return anmod.summary(res)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return _error(exc)


@mcp.tool(annotations=LOCAL_WRITE)
async def vct_report(
    selectionDir: Annotated[str, Field(description="The 'selectionDir' of a screened topic selection.")],
    language: Annotated[str | None, Field(description="pt, en or es (default: the spec's language).")] = None,
    formats: Annotated[list[str] | None, Field(description="Any of html, docx, pdf (default: all three).")] = None,
    params: Annotated[dict[str, Any] | None, Field(description="Network parameters, as in vct_analyze.")] = None,
) -> dict[str, Any]:
    """Write the topic report: summary, selection, production, profile, comparisons with the rest of the
    registry (effect sizes with 95% CI; p/q only in Supplementary Table S1), funding, institutions, investigators,
    design, transparency, networks, thematic structure, warnings, methods, annex of included studies.
    Text is template-generated from the computed results; figures come as PNG (300 dpi) and SVG for the article.
    Topics with no studies get a report with the closest studies and suggested terms. Returns file paths;
    give them to the user and do not rewrite the report's numbers.
    """
    from pathlib import Path

    from vct_sciento import report as repmod

    try:
        return await asyncio.to_thread(repmod.build, Path(selectionDir).expanduser(), language=language,
                                       formats=formats or list(repmod.FORMATS), params=params)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return _error(exc)


@mcp.tool(annotations=LOCAL_WRITE)
async def vct_run(
    specPath: Annotated[str | None, Field(description="A topic.yaml/.json specification (preferred: reproducible).")]
    = None,
    topic: Annotated[str | None, Field(description="Free-text topic, drafted from the dictionaries, when there is "
                                                   "no specPath.")] = None,
    language: Annotated[str | None, Field(description="pt, en or es for the report.")] = None,
    formats: Annotated[list[str] | None, Field(description="Any of html, docx, pdf (default: all).")] = None,
) -> dict[str, Any]:
    """Full flow in one call: select the topic's studies, analyze and write the report. Screening decisions
    already recorded for the same selection are kept; studies still pending stay out of the analysis and are
    listed in the warnings — screen them (vct_topic_adjudicate/vct_topic_review) and run again for the final report.
    """
    from pathlib import Path

    from vct_sciento import report as repmod
    from vct_sciento import select as selmod
    from vct_sciento import spec as specmod

    try:
        if specPath:
            spec = specmod.load(Path(specPath).expanduser())
        elif topic:
            spec = specmod.draft_from_topic(topic)
            spec.pop("_draft")
        else:
            return {"error": "give specPath or topic"}
        result = await asyncio.to_thread(selmod.select, spec)
        out = await asyncio.to_thread(selmod.write, result)
        await asyncio.to_thread(selmod.reapply_screening, out)
        final = json.loads((out / "selection.json").read_text(encoding="utf-8"))["final"]
        rep = await asyncio.to_thread(repmod.build, out, language=language,
                                      formats=formats or list(repmod.FORMATS))
        return {"selectionDir": str(out), "pending_review": final.get("pending_review", 0), **rep}
    except (specmod.SpecError, FileNotFoundError, ValueError, KeyError) as exc:
        return _error(exc)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                                      openWorldHint=False))
async def vct_report_query(
    selectionDir: Annotated[str, Field(description="The 'selectionDir' of an analyzed selection.")],
    path: Annotated[str, Field(description=(
        "Dotted path in results.json, e.g. 'blocks.funding.top_funders', 'blocks.networks.terms.clusters', "
        "'blocks.profile.species.rows.0', 'warnings'. Empty lists the top-level keys."))] = "",
    limit: Annotated[int, Field(description="Maximum list items returned.", ge=1, le=500)] = 50,
) -> dict[str, Any]:
    """Read numbers and tables of an existing analysis (the latest results.json of the selection) to answer
    questions about the report. Quote the values as returned."""
    from pathlib import Path

    from vct_sciento import report as repmod

    try:
        return repmod.query(Path(selectionDir).expanduser(), path, limit)
    except (FileNotFoundError, KeyError, ValueError) as exc:
        return _error(exc)


@mcp.tool(annotations=LOCAL_WRITE)
async def vct_monitor(
    action: Annotated[Literal["diff", "topic"], Field(description=(
        "diff: what changed in the registry between two snapshots (new/removed studies, status transitions, "
        "results posted, changed text, sites, funding). topic: re-run a topic selection on a newer snapshot: "
        "screening carried over by VCT code, new candidates to screen, studies whose text changed, headline "
        "numbers before × after, the new report and a 'what changed' report."))] = "diff",
    oldSnapshot: Annotated[str | None, Field(description="diff: older snapshot id (default: the one before "
                                                         "newSnapshot).")] = None,
    newSnapshot: Annotated[str | None, Field(description="Newer snapshot id (default: the latest complete).")] = None,
    selectionDir: Annotated[str | None, Field(description="topic: the selection to update.")] = None,
    language: Annotated[str | None, Field(description="pt, en or es for the reports.")] = None,
    formats: Annotated[list[str] | None, Field(description="Any of html, docx, pdf (default: html).")] = None,
) -> dict[str, Any]:
    """Monitor the registry over time. Create the newer snapshot first with vct_snapshot(action='create').
    After a topic update, screen the new candidates and the 're-check' studies (vct_topic_adjudicate /
    vct_topic_review on the new selectionDir) and run vct_report again. Quote numbers as returned."""
    from pathlib import Path

    from vct_sciento import monitor
    from vct_sciento.report import diffreport

    fmts = formats or ["html"]
    try:
        if action == "diff":
            d = await asyncio.to_thread(monitor.registry_diff, oldSnapshot, newSnapshot or "latest")
            d["report"] = await asyncio.to_thread(diffreport.build_registry, d, Path(d["path"]), language or "pt",
                                                  fmts)
            return {**monitor.summary(d, limit=30), "report": d["report"]}
        if not selectionDir:
            return {"error": "topic needs selectionDir"}
        td = await asyncio.to_thread(monitor.topic_update, Path(selectionDir).expanduser(), newSnapshot or "latest",
                                     language=language, formats=fmts)
        return monitor.topic_summary(td, limit=30)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return _error(exc)


def main() -> None:
    import logging

    logging.getLogger("httpx").setLevel(logging.WARNING)
    mcp.run()


if __name__ == "__main__":
    main()
