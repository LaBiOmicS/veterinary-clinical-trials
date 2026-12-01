"""Normalization of registry payloads: study cards, study pages and vocabularies."""

from __future__ import annotations

import html as html_lib
import json
import math
import re
from typing import Any

VCT_RE = re.compile(r"^VCT\d{8}$", re.IGNORECASE)

# Card ``visible_sc_items`` parent labels -> our field names.
CATEGORY_FIELDS = {
    "Species": "species",
    "Primary field": "primaryField",
    "Intervention type": "interventionType",
    "Financial incentive": "financialIncentive",
}
# Sub-fields (e.g. "Lymphoma or leukemia") have the primary field label (e.g. "Oncology") as parent.

STATUS_CODES = {
    "Recruiting": "RECRUITING",
    "Completed": "COMPLETED",
    "Completed with Results": "COMPLETED_WITH_RESULTS",
    "Suspended": "SUSPENDED",
    "Pending": "PENDING",
}
STATUS_ALIASES = {
    "RECRUITING": "RECRUITING",
    "OPEN": "RECRUITING",
    "COMPLETED": "COMPLETED",
    "COMPLETE": "COMPLETED",
    "COMPLETED_WITH_RESULTS": "COMPLETED_WITH_RESULTS",
    "WITH_RESULTS": "COMPLETED_WITH_RESULTS",
    "SUSPENDED": "SUSPENDED",
    "PENDING": "PENDING",
}

SPECIES_ALIASES = {
    "canine": "Canine", "dog": "Canine", "dogs": "Canine", "cão": "Canine", "cao": "Canine", "cães": "Canine",
    "cachorro": "Canine", "perro": "Canine",
    "feline": "Feline", "cat": "Feline", "cats": "Feline", "gato": "Feline", "gatos": "Feline",
    "equine": "Equine", "horse": "Equine", "horses": "Equine", "cavalo": "Equine", "equino": "Equine",
    "caballo": "Equine",
    "exotics/wildlife": "Exotics/Wildlife", "exotics": "Exotics/Wildlife", "exotic": "Exotics/Wildlife",
    "wildlife": "Exotics/Wildlife", "exóticos": "Exotics/Wildlife", "silvestres": "Exotics/Wildlife",
    "agricultural animal": "Agricultural animal", "livestock": "Agricultural animal",
    "bovine": "Agricultural animal", "cattle": "Agricultural animal", "production animal": "Agricultural animal",
}


def norm_status(value: str) -> str:
    key = re.sub(r"[\s,-]+", "_", value.strip()).upper()
    if key in STATUS_ALIASES:
        return STATUS_ALIASES[key]
    raise ValueError(f"unknown status {value!r}; valid: {sorted(set(STATUS_CODES.values()))}")


def norm_species(value: str) -> str:
    return SPECIES_ALIASES.get(value.strip().lower(), value.strip())


def norm_label(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def html_to_text(value: str | None) -> str:
    """Turn the registry's rich-text HTML (lists, paragraphs) into readable plain text."""
    if not value:
        return ""
    s = str(value)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
    s = re.sub(r"(?i)</(p|div|ul|ol|h\d)>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html_lib.unescape(s).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


def truncate(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# --------------------------------------------------------------------------- cards
def card_categories(card: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"species": [], "primaryField": [], "subfield": [],
                                 "interventionType": [], "financialIncentive": []}
    for item in card.get("visible_sc_items") or []:
        parent, label = item.get("parent_label") or "", item.get("label") or ""
        path = item.get("tag_path") or ""
        if parent in CATEGORY_FIELDS:
            out[CATEGORY_FIELDS[parent]].append(label)
        elif path.startswith("primary-field-"):
            out["subfield"].append(label)
    return {k: sorted(set(v)) for k, v in out.items()}


def clean_url(url: str | None) -> str:
    return re.sub(r"\?ref=gallery$", "", url or "")


def card_to_index(card: dict[str, Any], *, description_chars: int = 280) -> dict[str, Any]:
    cats = card_categories(card)
    status = card.get("status") or ""
    entry: dict[str, Any] = {
        "vctCode": card.get("vct_code"),
        "title": (card.get("name") or "").strip(),
        "status": STATUS_CODES.get(status, status.upper().replace(" ", "_") or None),
        "hasResults": status == "Completed with Results",
        **cats,
        "investigator": card.get("top_investigator") or None,
        "url": clean_url(card.get("absolute_url")),
    }
    if description_chars:
        entry["summary"] = truncate(html_to_text(card.get("description")), description_chars)
    if card.get("distance_to_location") not in (None, "", "N/A"):
        entry["distance"] = card.get("distance_to_location")
    return entry


def card_matches(card: dict[str, Any], crit: dict[str, Any]) -> bool:
    """Client-side filters applied on the full card list (exact label match, case-insensitive)."""
    cats = card_categories(card)
    status = STATUS_CODES.get(card.get("status") or "", "")
    if crit.get("status") and status not in crit["status"]:
        return False
    for field in ("species", "primaryField", "subfield", "interventionType", "financialIncentive"):
        wanted = crit.get(field)
        if wanted and not ({norm_label(v) for v in cats[field]} & wanted):
            return False
    if crit.get("vctCodes") and (card.get("vct_code") or "").upper() not in crit["vctCodes"]:
        return False
    if crit.get("investigator"):
        name = norm_label(card.get("top_investigator") or "")
        if not all(tok in name for tok in crit["investigator"]):
            return False
    return True


# --------------------------------------------------------------------------- pages
_ISLAND_RE = re.compile(r'<script id="([A-Za-z0-9_]+)" type="application/json">(.*?)</script>', re.DOTALL)


def page_islands(page_html: str) -> dict[str, Any]:
    islands: dict[str, Any] = {}
    for key, raw in _ISLAND_RE.findall(page_html):
        try:
            islands[key] = json.loads(raw)
        except ValueError:
            continue
    return islands


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DATE_RE = re.compile(r"^\s*([A-Za-z]+)\.?\s+(\d{1,2}),\s*(\d{4})\s*$")
GENERIC_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "icloud.com",
                         "comcast.net", "live.com", "msn.com", "me.com"}


def parse_date(value: str | None) -> str | None:
    """'April 1, 2016' / 'Sept. 30, 2017' (Django style) -> '2016-04-01'. None when unparseable."""
    if not value:
        return None
    m = _DATE_RE.match(str(value))
    if not m:
        return None
    month = _MONTHS.get(m.group(1)[:3].lower())
    if not month:
        return None
    day, year = int(m.group(2)), int(m.group(3))
    try:
        import datetime as _dt

        return _dt.date(year, month, day).isoformat()
    except ValueError:
        return None


_LOC_RE = re.compile(r"^(?P<city>.+?),\s*(?P<state>[A-Z]{2})\b\s*(?P<postal>[A-Z0-9][A-Z0-9 -]{2,9})?\s*$")


def parse_location_text(value: str | None) -> dict[str, str | None]:
    """'Syracuse, NY         13057' -> city / state / postal code."""
    text = re.sub(r"\s+", " ", value or "").strip()
    m = _LOC_RE.match(text)
    if not m:
        return {"city": None, "state": None, "postalCode": None}
    return {"city": m.group("city").strip(), "state": m.group("state"),
            "postalCode": (m.group("postal") or "").strip() or None}


def email_domain(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    return email.rsplit("@", 1)[1].strip().lower().rstrip(".") or None


def _haversine_mi(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.7613
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _locations(islands: dict[str, Any]) -> list[dict[str, Any]]:
    display = islands.get("d_sv_locations_display") or []
    maps = islands.get("d_sv_locations_maps") or []
    aligned = len(display) == len(maps)
    out = []
    for i, d in enumerate(display):
        loc = {
            "facility": (d.get("name") or "").strip() or None,
            "location": re.sub(r"\s+", " ", d.get("location") or "").strip() or None,
            **parse_location_text(d.get("location")),
        }
        if d.get("detailed_directions"):
            loc["directions"] = html_to_text(d["detailed_directions"])
        if aligned and maps[i].get("lat") is not None:
            loc.update(lat=maps[i]["lat"], lon=maps[i]["lng"], address=maps[i].get("address"))
        out.append(loc)
    if not display and maps:  # coordinates only
        out = [{"address": m.get("address"), "lat": m.get("lat"), "lon": m.get("lng")} for m in maps]
    return out


def _investigators(islands: dict[str, Any], base_url: str) -> list[dict[str, Any]]:
    seen, out = set(), []
    for inv in (islands.get("d_sv_investigators_list") or []) + [islands.get("d_sv_investigator_featured") or {}]:
        name = (inv.get("display_name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        out.append({
            "name": name,
            # "AVMA" is the hosting account on StudyPages, not the investigator's institution.
            "organization": None if (inv.get("organization") or "").strip() in ("", "AVMA") else inv["organization"],
            "department": inv.get("department") or None,
            "profileUrl": base_url + inv["prof_url"] if inv.get("prof_url") else None,
        })
    return out


def _outcomes(content: dict[str, Any]) -> dict[str, Any]:
    def one(prefix: str) -> dict[str, str] | None:
        o = {
            "name": html_to_text(content.get(f"{prefix}_name")),
            "measure": html_to_text(content.get(f"{prefix}_measure")),
            "endpoint": html_to_text(content.get(f"{prefix}_endpoint")),
        }
        return o if any(o.values()) else None

    secondary = []
    n = 1
    while f"sec_outcome{n}_name" in content:
        o = one(f"sec_outcome{n}")
        if o:
            secondary.append(o)
        n += 1
    return {"primary": one("pri_outcome"), "secondary": secondary}


# Islands kept in snapshots (everything the record needs; no tokens, keys or UI strings).
SNAPSHOT_ISLANDS = (
    "d_sv_content", "d_avma_study_data", "d_avma_studycontent_data", "d_sv_flags", "d_study_links",
    "d_study_keywords", "d_study_conditions", "d_sv_locations_display", "d_sv_locations_maps",
    "d_sv_investigator_featured", "d_sv_investigators_list", "d_sv_study_pdfs", "d_sv_public_irb_info",
    "d_sv_custom_study_ids", "d_sv_affiliation_data", "d_sv_sample_data", "d_sv_megastudy_locations",
)
SV_VALUES_KEYS = (
    "publicId", "studyStartDate", "studyEndDate", "iacucNumber", "avmaId", "ctgovNctId", "studyCode",
    "recruitmentTarget", "studyCategory", "studypageStatus",
)

# No personal data is kept or returned: contact name, e-mail and phone are dropped, and e-mail addresses /
# phone numbers inside free text are replaced. Only the institutional e-mail domain survives.
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)")


def redact(text: Any) -> Any:
    """Replace e-mail addresses and phone numbers in free text."""
    if not isinstance(text, str) or not text:
        return text
    return _PHONE_RE.sub("[telefone]", _EMAIL_RE.sub("[email]", text.replace("mailto:", "")))


def redact_deep(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: redact_deep(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_deep(v) for v in value]
    return redact(value)


def sanitize_islands(isl: dict[str, Any]) -> dict[str, Any]:
    """Keep only the islands the record needs, without personal contact data."""
    out = {k: isl[k] for k in SNAPSHOT_ISLANDS if k in isl}
    svv = isl.get("d_sv_values") or {}
    clean = {k: svv.get(k) for k in SV_VALUES_KEYS if k in svv}
    domain = svv.get("institutionDomain") or email_domain(svv.get("contactEmail"))
    if domain:
        clean["institutionDomain"] = domain
    out["d_sv_values"] = clean
    return redact_deep(out)


def snapshot_islands(page_html: str) -> dict[str, Any]:
    """The subset of a study page's islands stored in a snapshot (no personal data)."""
    return sanitize_islands(page_islands(page_html))


def parse_study_page(page_html: str, *, base_url: str, url: str) -> dict[str, Any]:
    return parse_islands(sanitize_islands(page_islands(page_html)), base_url=base_url, url=url)


def parse_islands(isl: dict[str, Any], *, base_url: str, url: str) -> dict[str, Any]:
    sv = isl.get("d_sv_content") or {}
    avma = isl.get("d_avma_study_data") or {}
    content = isl.get("d_avma_studycontent_data") or {}
    flags = isl.get("d_sv_flags") or {}
    if not sv and not avma:
        raise ValueError("page does not look like a registry study page")

    funding_types = [t for t in ("government", "foundation", "company", "institution")
                     if content.get(f"funding_source_{t}")]
    if content.get("funding_source_none"):
        funding_types.append("none")

    links = isl.get("d_study_links") or []
    svv = isl.get("d_sv_values") or {}
    domain = svv.get("institutionDomain") or email_domain(svv.get("contactEmail"))
    record: dict[str, Any] = {
        "vctCode": avma.get("vct_code"),
        "title": (sv.get("name") or "").strip(),
        "tagline": sv.get("tagline") or None,
        "url": clean_url(url),
        "description": html_to_text(sv.get("description")),
        "diagnosis": html_to_text(content.get("diagnosis")),
        "keywords": isl.get("d_study_keywords") or [],
        "conditions": isl.get("d_study_conditions") or [],
        "intervention": html_to_text(content.get("intervention_name")),
        "eligibility": {
            "inclusionCriteria": html_to_text(content.get("inclusion_criteria")),
            "exclusionCriteria": html_to_text(content.get("exclusion_criteria")),
            "ageRange": sv.get("ageRange") or None,
            "targetSex": sv.get("targetGender") or None,
            "requirements": html_to_text(sv.get("requirements")),
        },
        "design": {
            "studyType": sv.get("studyType") or avma.get("selection_study_type") or None,
            "randomized": bool(avma.get("patients_randomly_assigned")),
            "investigatorBlinded": bool(avma.get("investigator_aware")),
            "ownerBlinded": bool(avma.get("owners_aware")),
            "controlGroupTherapy": avma.get("selection_control_group_therapy") or None,
        },
        "outcomes": _outcomes(content),
        "potentialBenefits": html_to_text(content.get("potential_benefits")),
        "potentialRisks": html_to_text(content.get("potential_risks")),
        "ownerResponsibilities": html_to_text(sv.get("responsibilities")),
        "timeCommitment": html_to_text(sv.get("timeCommitment")),
        "compensation": html_to_text(sv.get("compensation")),
        "funding": {"sources": content.get("funding_source_names") or None, "types": funding_types},
        "studyResults": html_to_text(content.get("study_results")),
        "investigators": _investigators(isl, base_url),
        "locations": _locations(isl),
        "links": [{"name": lk.get("name"), "url": lk.get("url")} for lk in links if isinstance(lk, dict)],
        "documents": [
            {"name": d.get("name") or d.get("title"), "url": d.get("url") or d.get("file_url")}
            for d in (isl.get("d_sv_study_pdfs") or []) if isinstance(d, dict)
        ],
        "irb": isl.get("d_sv_public_irb_info") or None,
        "dates": {
            "start": parse_date(svv.get("studyStartDate")),
            "end": parse_date(svv.get("studyEndDate")),
            "startRaw": svv.get("studyStartDate") or None,
            "endRaw": svv.get("studyEndDate") or None,
        },
        "contact": {
            "institutionDomain": domain,
            "genericEmailDomain": domain in GENERIC_EMAIL_DOMAINS if domain else None,
        },
        "registryIds": {
            "studypageId": str(svv.get("publicId") or "") or None,
            "iacucNumber": (svv.get("iacucNumber") or "").strip() or None,
            "avmaId": (svv.get("avmaId") or "").strip() or None,
            "nctId": (svv.get("ctgovNctId") or "").strip() or None,
            "studyCode": (svv.get("studyCode") or "").strip() or None,
        },
        "page": {
            "active": flags.get("is_active"),
            "enrollmentFinished": flags.get("is_finished_rec"),
            "joinFormAvailable": bool(flags.get("join_button_enabled")) and not flags.get("is_finished_rec"),
        },
    }
    return record


def filter_locations_near(locations: list[dict[str, Any]], lat: float, lon: float,
                          radius_mi: float | None) -> list[dict[str, Any]]:
    out = []
    for loc in locations:
        if loc.get("lat") is None or loc.get("lon") is None:
            continue
        d = round(_haversine_mi(lat, lon, float(loc["lat"]), float(loc["lon"])), 1)
        if radius_mi is None or d <= radius_mi:
            out.append({**loc, "distanceMi": d})
    return sorted(out, key=lambda x: x["distanceMi"])


def prune(value: Any) -> Any:
    """Drop empty strings/lists/None so responses stay compact."""
    if isinstance(value, dict):
        out = {k: prune(v) for k, v in value.items()}
        return {k: v for k, v in out.items() if v not in (None, "", [], {})}
    if isinstance(value, list):
        return [prune(v) for v in value if v not in (None, "", [], {})]
    return value
