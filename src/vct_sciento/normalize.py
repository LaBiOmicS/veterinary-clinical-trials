"""Normalization of a registry snapshot: institutions, funders, outcome classes and terms.

Deterministic and auditable. Curated dictionaries (``dictionaries/*.csv``) are applied first; what they do
not cover is grouped by transparent automatic rules and flagged ``curated=false``, and the normalization
report lists it for curation. No hospital is assigned to a corporate network unless its name says so. The
output lives outside the immutable snapshot, under ``<data>/normalized/<snapshot>/<dictionaries hash>/``.
"""

from __future__ import annotations

import csv
import datetime as dt
import difflib
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from vct_mcp import parse
from vct_mcp import snapshot as snap

from .spec import DICT_DIR, fold

DICTIONARIES = ("institutions.csv", "not_institutions.csv", "funders.csv", "funding_placeholders.csv",
                "thesaurus.csv", "outcome_classes.csv")
EXTRA_GENERIC_DOMAINS = {"mindspring.com", "icloud.com", "me.com", "msn.com", "comcast.net", "att.net"}
ACADEMIC_HINT = re.compile(r"universit|college|school of veterinary|veterinary teaching hospital|\bvth\b")
FILLER = {"a", "an", "and", "the", "of", "for", "by", "in", "at", "from", "to", "with", "through", "via", "sponsored", "sponsor", "funded", "funding", "fund", "funds", "funder", "grant", "grants", "intramural", "competition", "start", "up", "startup", "support", "supported", "provided", "provide", "study", "costs", "cost", "will", "be", "covered", "all", "inc", "llc", "ltd", "co", "corp", "corporation", "research", "program", "programs", "partial", "partially", "full", "fully", "award", "awards", "gift", "gifts", "donation", "donations", "private", "internal", "departmental", "department"}

# words that, right after a matched name, still belong to it ("kansas state" + "university")
ORG_TAIL = re.compile(r"\w*(?:[ ,.-]+(?:university|college|school|of|veterinary|medicine|medical|foundation|fund|"
                      r"health|center|centre|institute|inc|llc|ltd|pharmaceuticals?|pharma|biopharma|biosciences?|"
                      r"biotherapeutics|vetmedica|animal|hospital|clinical|faculty|council|trust|research|"
                      r"program|grant|cvm|laborator\w*|industries|therapeutics?|biotechnolog\w*|corp\w*|sante|animale|"
                      r"for|the|and)\b)*")
GENERIC_ORG = {"university", "college", "school", "veterinary", "erinary", "medicine", "medical", "foundation", "fund", "health", "center", "centre", "institute", "pharmaceuticals", "pharmaceutical", "pharma", "biopharma", "biosciences", "bioscience", "biotherapeutics", "animal", "animals", "companion", "hospital", "clinical", "faculty", "council", "trust", "care", "cvm", "small", "business", "innovative", "innovation", "investigators", "primary", "investigator", "pi", "pis", "donor", "donors", "owners", "owner", "advantage", "crc", "laboratories", "laboratory", "industries", "therapeutic", "therapeutics", "biotechnologies", "corp", "company", "united", "states", "america"}

# below these the plugin warns that the dictionaries need curation (new registry data)
THRESHOLDS = {"lead_institution_curated": 0.95, "sites_resolved": 0.95, "funding_text_with_curated_funder": 0.75,
              "outcomes_classified": 0.80}

TABLES = {
    "study_institutions": ["vct_code", "role", "inst_id", "name", "type", "country", "state", "network", "source",
                           "curated"],
    "site_institutions": ["vct_code", "site_index", "facility", "site_key", "inst_id", "name", "type", "network",
                          "country", "state", "curated", "method"],
    "institutions": ["inst_id", "name", "type", "country", "state", "network", "curated", "n_studies_lead",
                     "n_studies_site", "variants"],
    "study_funders": ["vct_code", "funder_id", "name", "type", "curated", "matched_text"],
    "study_outcomes": ["vct_code", "kind", "outcome_index", "classes"],
    "study_terms": ["vct_code", "source", "raw", "term"],
}


# --------------------------------------------------------------------------- dictionaries
def _rows(name: str) -> list[dict[str, str]]:
    with (DICT_DIR / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def dictionaries_hash() -> str:
    h = hashlib.sha256()
    for name in DICTIONARIES:
        h.update(name.encode())
        h.update((DICT_DIR / name).read_bytes())
    return h.hexdigest()


@dataclass(frozen=True)
class Inst:
    inst_id: str
    name: str
    type: str
    country: str
    state: str
    network: str
    curated: bool


@cache
def _institutions() -> tuple[dict[str, Inst], dict[str, str], list[tuple[re.Pattern[str], set[str], str]]]:
    by_id, by_domain, patterns = {}, {}, []
    for r in _rows("institutions.csv"):
        inst = Inst(r["inst_id"], r["name"], r["type"], r["country"], r["state"], r["network"], True)
        by_id[inst.inst_id] = inst
        for d in filter(None, r["domains"].split("|")):
            by_domain[d.strip().lower()] = inst.inst_id
        if r["pattern"]:
            states = {s for s in r["pattern_states"].split("|") if s}
            patterns.append((re.compile(r["pattern"]), states, inst.inst_id))
    return by_id, by_domain, patterns


@cache
def _not_institutions() -> list[tuple[re.Pattern[str], str]]:
    return [(re.compile(r["pattern"]), r["reason"]) for r in _rows("not_institutions.csv")]


@cache
def _funders() -> list[tuple[re.Pattern[str], dict[str, str]]]:
    return [(re.compile(r["pattern"]), r) for r in _rows("funders.csv")]


@cache
def _placeholders() -> list[re.Pattern[str]]:
    return [re.compile(r["pattern"]) for r in _rows("funding_placeholders.csv")]


@cache
def _thesaurus() -> dict[str, str]:
    return {fold(r["variant"]): fold(r["preferred"]) for r in _rows("thesaurus.csv")}


@cache
def _outcome_classes() -> list[tuple[str, re.Pattern[str]]]:
    return [(r["class"], re.compile(r["pattern"])) for r in _rows("outcome_classes.csv")]


# --------------------------------------------------------------------------- institutions
def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60]


def clean_facility(facility: str) -> str:
    """Folded facility name without street address, quotes, leading 'the' and short branch suffixes."""
    t = fold(facility).strip(" \"'")
    t = re.sub(r"\s+\d{2,}\b.*$", "", t)                      # "... 1315 ne sunview ter, jensen beach"
    t = re.sub(r"^the\s+", "", t)
    t = t.replace("&", " and ")
    t = re.sub(r"\s*\(([a-z]{2,8})\)\s*", " ", t)              # "(case)", "(vrcco)" -> acronym alias
    t = re.sub(r"\s*[-–]+\s*[a-z .,]{2,30}$", "", t) if re.search(r"\s[-–]+\s?\S", t) else t
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _initials(key: str) -> str:
    return "".join(w[0] for w in key.split() if w not in ("and", "of", "the", "for"))


def _guess_type(key: str) -> str:
    return "academic" if ACADEMIC_HINT.search(key) else "private_practice"


def _curated_site(text: str, state: str) -> str | None:
    _, _, patterns = _institutions()
    for pat, states, inst_id in patterns:
        if (not states or state in states) and pat.search(text):
            return inst_id
    return None


class SiteResolver:
    """Resolve facility names to institutions; automatic entities are grouped per state, deterministically."""

    def __init__(self, sites: list[dict[str, str]], investigators: dict[str, set[str]]):
        self.investigators = investigators
        self.auto: dict[tuple[str, str], str] = {}               # (state, key) -> canonical key
        self.alias: dict[tuple[str, str], str] = {}              # (state, acronym) -> canonical key
        keys_by_state: dict[str, list[str]] = defaultdict(list)
        for r in sorted(sites, key=lambda r: (r["state"], fold(r["facility"]))):
            text = fold(r["facility"])
            if not text or self._skip(text, r["vct_code"]) or _curated_site(text, r["state"]):
                continue
            key = clean_facility(r["facility"])
            if not key:
                continue
            m = re.search(r"\(([a-z]{2,8})\)", text)
            if m:
                self.alias[(r["state"], m.group(1))] = key
            keys_by_state[r["state"]].append(key)
        for state, keys in keys_by_state.items():
            canon: list[str] = []
            for key in sorted(set(keys), key=lambda k: (-keys.count(k), k)):   # most frequent spelling wins
                match = difflib.get_close_matches(key, canon, n=1, cutoff=0.9)
                target = match[0] if match else key
                if not match:
                    canon.append(key)
                self.auto[(state, key)] = target
            for key in canon:   # acronyms such as WVRC / VESH resolve to a spelled-out name in the same state
                ini = _initials(key)
                if len(ini) >= 3:
                    self.alias.setdefault((state, ini), key)

    PERSON = re.compile(r"^[a-z]+ [a-z]\.? [a-z]+$")        # "alicia l bertone"; no institutional word
    ORG_WORD = re.compile(r"hospital|clinic|center|centre|veterinar|universit|college|animal|specialist|vet\b")

    def _skip(self, text: str, vct_code: str) -> str | None:
        for pat, reason in _not_institutions():
            if pat.search(text):
                return reason
        if text in self.investigators.get(vct_code, set()):
            return "investigator name"
        if self.PERSON.match(text) and not self.ORG_WORD.search(text):
            return "person name"
        return None

    def resolve(self, site: dict[str, str]) -> tuple[Inst | None, str, str]:
        """(institution, site_key, method)."""
        by_id, _, _ = _institutions()
        text, state = fold(site["facility"]), site["state"]
        if not text:
            return None, "", "empty"
        reason = self._skip(text, site["vct_code"])
        if reason:
            return None, "", f"not an institution ({reason})"
        cid = _curated_site(text, state)
        key = clean_facility(site["facility"])
        if cid:
            return by_id[cid], key, "curated pattern"
        if not key:
            return None, "", "empty after cleaning"
        method = "automatic key"
        compact = key.replace(" ", "")
        if (state, compact) in self.alias:
            key, method = self.alias[(state, compact)], "acronym alias"
            cid = _curated_site(key, state)
            if cid:
                return by_id[cid], key, "acronym alias → curated"
        canon = self.auto.get((state, key), key)
        if canon != key:
            method = "spelling variant"
        inst = Inst(f"auto:{state or 'xx'}:{_slug(canon)}", canon.title(), _guess_type(canon),
                    parse_country(state), state, "", False)
        return inst, key, method


def parse_country(state: str) -> str:
    if state in snap.US_STATES:
        return "US"
    if state in snap.CA_PROVINCES:
        return "CA"
    return ""


def lead_institution(study: dict[str, str], first_site: Inst | None) -> tuple[Inst | None, str]:
    by_id, by_domain, _ = _institutions()
    dom = (study.get("institution_domain") or "").lower()
    generic = study.get("generic_email_domain") == "true" or dom in EXTRA_GENERIC_DOMAINS
    if dom and not generic:
        if dom in by_domain:
            return by_id[by_domain[dom]], "e-mail domain"
        parts = dom.split(".")
        for i in range(1, len(parts) - 1):                      # vet.k-state.edu -> k-state.edu
            if ".".join(parts[i:]) in by_domain:
                return by_id[by_domain[".".join(parts[i:])]], "e-mail domain (parent)"
        return Inst(f"domain:{dom}", dom, "unknown", "", "", "", False), "e-mail domain (not curated)"
    if first_site:
        return first_site, "first site (generic e-mail domain)" if generic else "first site (no domain)"
    return None, "unresolved"


# --------------------------------------------------------------------------- funders, outcomes, terms
def funders_of(text: str) -> list[dict[str, Any]]:
    folded = fold(text)
    if not folded or any(p.search(folded) for p in _placeholders()):
        return []
    out: dict[str, dict[str, Any]] = {}
    spans = []
    def span(m: re.Match[str]) -> tuple[int, int]:
        tail = ORG_TAIL.match(folded, m.end())
        return m.start(), tail.end() if tail else m.end()

    for pat, row in _funders():
        for m in pat.finditer(folded):
            if any(a <= m.start() < b for a, b in spans):
                continue
            a, b = span(m)
            out.setdefault(row["funder_id"], {"funder_id": row["funder_id"], "name": row["name"],
                                              "type": row["type"], "curated": True, "matched_text": folded[a:b]})
            spans.append((a, b))
    by_id, _, patterns = _institutions()
    for pat, _states, inst_id in patterns:
        for m in pat.finditer(folded):
            if any(a <= m.start() < b for a, b in spans):
                continue
            inst = by_id[inst_id]
            a, b = span(m)
            out.setdefault(f"inst:{inst_id}", {"funder_id": f"inst:{inst_id}", "name": inst.name,
                                               "type": "institution" if inst.type == "academic" else inst.type,
                                               "curated": True, "matched_text": folded[a:b]})
            spans.append((a, b))
    rest = list(folded)
    for a, b in spans:
        rest[a:b] = " " * (b - a)
    for frag in re.split(r"[;,/()+]|\band\b|&|\.\s", "".join(rest)):
        words = [w for w in re.findall(r"[a-z0-9']+", frag) if w not in FILLER and not re.fullmatch(r"[rku]\d\d", w)]
        if not words or not any(len(w) >= 3 and not w.isdigit() for w in words) or set(words) <= GENERIC_ORG:
            continue
        name = " ".join(words)
        if any(p.search(name) for p in _placeholders()) or len(words) > 6:   # long fragment = a sentence, not a name
            continue
        fid = f"unmapped:{_slug(name)}"
        out.setdefault(fid, {"funder_id": fid, "name": name, "type": "unknown", "curated": False,
                             "matched_text": frag.strip()})
    return [out[k] for k in sorted(out)]


def outcome_classes(text: str) -> list[str]:
    t = fold(text)
    found = [c for c, p in _outcome_classes() if p.search(t)]
    if len(found) > 1 and "efficacy_generic" in found:
        found.remove("efficacy_generic")
    return found or ["other"]


_SINGULAR_KEEP = re.compile(r"(?:ss|is|us|os|as|ys|ics|ies)$")


def normalize_term(raw: str) -> str:
    t = fold(raw).replace("&", " and ").replace("-", " ")   # hyphen = space ("b-cell" = "b cell")
    t = re.sub(r"^[^a-z0-9]+|[^a-z0-9)]+$", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    th = _thesaurus()
    if t in th:
        return th[t]
    words = t.split()
    if words and len(words[-1]) > 4 and words[-1].endswith("s") and not _SINGULAR_KEEP.search(words[-1]):
        cand = " ".join([*words[:-1], words[-1][:-1]])
        return th.get(cand, cand)
    return t


def diagnosis_terms(diagnosis: str) -> list[str]:
    parts = re.split(r"[;,/]|\bor\b|\band\b|\(|\)", diagnosis or "")
    out = []
    for p in parts:
        term = normalize_term(p)
        if term and len(term) >= 3 and len(term.split()) <= 6:
            out.append(term)
    return list(dict.fromkeys(out))


# --------------------------------------------------------------------------- run
def _read(sdir: Path, table: str) -> list[dict[str, str]]:
    with (sdir / "tables" / f"{table}.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def version_hash() -> str:
    """Dictionaries + this module: any change in either produces a new output directory."""
    return hashlib.sha256((dictionaries_hash() + hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
                          .encode()).hexdigest()


def output_dir(sdir: Path, root: Path | None = None) -> Path:
    return (root or snap.data_dir()) / "normalized" / sdir.name / version_hash()[:12]


def run(sdir: Path, root: Path | None = None) -> dict[str, Any]:
    manifest_in = json.loads((sdir / "manifest.json").read_text(encoding="utf-8"))
    if not manifest_in.get("complete"):
        raise ValueError(f"snapshot {sdir.name} is incomplete")
    studies = sorted(_read(sdir, "studies"), key=lambda r: r["vct_code"])
    sites = _read(sdir, "sites")
    invs: dict[str, set[str]] = defaultdict(set)
    for r in _read(sdir, "investigators"):
        invs[r["vct_code"]].add(fold((r["name"] or "").splitlines()[0] if r["name"] else ""))
    resolver = SiteResolver(sites, invs)

    site_rows, first_site, site_inst_studies = [], {}, defaultdict(set)
    variants: dict[str, Counter[str]] = defaultdict(Counter)
    insts: dict[str, Inst] = {}
    for r in sorted(sites, key=lambda r: (r["vct_code"], int(r["site_index"] or 0))):
        inst, key, method = resolver.resolve(r)
        site_rows.append({"vct_code": r["vct_code"], "site_index": r["site_index"], "facility": r["facility"],
                          "site_key": key, "inst_id": inst.inst_id if inst else "", "name": inst.name if inst else "",
                          "type": inst.type if inst else "", "network": inst.network if inst else "",
                          "country": (inst.country or r["country"]) if inst else r["country"],
                          "state": r["state"], "curated": str(bool(inst and inst.curated)).lower(),
                          "method": method})
        if inst:
            insts[inst.inst_id] = inst
            variants[inst.inst_id][r["facility"].strip()] += 1
            site_inst_studies[inst.inst_id].add(r["vct_code"])
            first_site.setdefault(r["vct_code"], inst)

    lead_rows, lead_studies = [], defaultdict(set)
    for st in studies:
        inst, source = lead_institution(st, first_site.get(st["vct_code"]))
        lead_rows.append({"vct_code": st["vct_code"], "role": "lead", "inst_id": inst.inst_id if inst else "",
                          "name": inst.name if inst else "", "type": inst.type if inst else "",
                          "country": inst.country if inst else "", "state": inst.state if inst else "",
                          "network": inst.network if inst else "", "source": source,
                          "curated": str(bool(inst and inst.curated)).lower()})
        if inst:
            insts[inst.inst_id] = inst
            lead_studies[inst.inst_id].add(st["vct_code"])
            if st.get("institution_domain"):
                variants[inst.inst_id][st["institution_domain"]] += 1

    inst_rows = [{"inst_id": i.inst_id, "name": i.name, "type": i.type, "country": i.country, "state": i.state,
                  "network": i.network, "curated": str(i.curated).lower(),
                  "n_studies_lead": len(lead_studies[i.inst_id]), "n_studies_site": len(site_inst_studies[i.inst_id]),
                  "variants": " | ".join(v for v, _ in sorted(variants[i.inst_id].items(),
                                                              key=lambda x: (-x[1], x[0]))[:12])}
                 for i in sorted(insts.values(), key=lambda i: i.inst_id)]

    funder_rows = []
    for st in studies:
        for f in funders_of(st["funding_sources"]):
            funder_rows.append({"vct_code": st["vct_code"], **f, "curated": str(f["curated"]).lower(),
                                "matched_text": parse.redact(f["matched_text"])})

    outcome_rows = [{"vct_code": r["vct_code"], "kind": r["kind"], "outcome_index": r["outcome_index"],
                     "classes": ";".join(outcome_classes(f"{r['name']} {r['measure']}"))}
                    for r in sorted(_read(sdir, "outcomes"),
                                    key=lambda r: (r["vct_code"], r["kind"], int(r["outcome_index"] or 0)))]

    term_rows = []
    for r in sorted(_read(sdir, "keywords"), key=lambda r: (r["vct_code"], r["keyword"])):
        term = normalize_term(r["keyword"])
        if term:
            term_rows.append({"vct_code": r["vct_code"], "source": "keyword", "raw": r["keyword"], "term": term})
    for st in studies:
        term_rows += [{"vct_code": st["vct_code"], "source": "diagnosis", "raw": st["diagnosis"], "term": t}
                      for t in diagnosis_terms(st["diagnosis"])]

    out = output_dir(sdir, root)
    out.mkdir(parents=True, exist_ok=True)
    tables = {"study_institutions": lead_rows, "site_institutions": site_rows, "institutions": inst_rows,
              "study_funders": funder_rows, "study_outcomes": outcome_rows, "study_terms": term_rows}
    files = {}
    for name, rows in tables.items():
        p = out / f"{name}.csv"
        with p.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=TABLES[name], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        files[f"{name}.csv"] = {"rows": len(rows), "sha256": snap._sha256(p)}

    n = len(studies)
    with_sites = {r["vct_code"] for r in site_rows}
    funded_text = [s for s in studies if fold(s["funding_sources"])]
    funder_studies = {r["vct_code"] for r in funder_rows}
    curated_funder_studies = {r["vct_code"] for r in funder_rows if r["curated"] == "true"}
    unmapped_funders = Counter(r["name"] for r in funder_rows if r["curated"] == "false")
    auto_insts = Counter()
    for r in site_rows:
        if r["curated"] == "false" and r["inst_id"]:
            auto_insts[r["name"]] += 1
    lead_by_source = Counter(r["source"] for r in lead_rows)
    oc = Counter(c for r in outcome_rows for c in r["classes"].split(";"))
    coverage = {
        "lead_institution_resolved": round(sum(1 for r in lead_rows if r["inst_id"]) / n, 4),
        "lead_institution_curated": round(sum(1 for r in lead_rows if r["curated"] == "true") / n, 4),
        "lead_institution_by_source": dict(sorted(lead_by_source.items())),
        "sites_resolved": round(sum(1 for r in site_rows if r["inst_id"]) / len(site_rows), 4) if site_rows else None,
        "sites_curated": round(sum(1 for r in site_rows if r["curated"] == "true") / len(site_rows), 4)
        if site_rows else None,
        "studies_with_sites": len(with_sites),
        "studies_with_funding_text": len(funded_text),
        "funding_text_with_any_funder": round(len(funder_studies) / len(funded_text), 4) if funded_text else None,
        "funding_text_with_curated_funder": round(len(curated_funder_studies) / len(funded_text), 4)
        if funded_text else None,
        "outcomes_classified": round(sum(1 for r in outcome_rows if r["classes"] != "other") / len(outcome_rows), 4)
        if outcome_rows else None,
        "outcome_classes": dict(sorted(oc.items())),
        "distinct_institutions": len(inst_rows),
        "distinct_curated_institutions": sum(1 for r in inst_rows if r["curated"] == "true"),
        "distinct_terms": len({r["term"] for r in term_rows}),
        "distinct_raw_keywords": len({fold(r["raw"]) for r in term_rows if r["source"] == "keyword"}),
    }
    manifest = {
        "snapshot_id": sdir.name, "snapshot_studies_sha256": manifest_in["files"]["tables/studies.csv"]["sha256"],
        "dictionaries_sha256": dictionaries_hash(), "version_sha256": version_hash(),
        "dictionaries": {d: snap._sha256(DICT_DIR / d) for d in DICTIONARIES},
        "created_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "files": files, "coverage": coverage,
        "warnings": [f"{k} = {coverage[k]:.1%} < {v:.0%}: curate the dictionaries (see to_curate)"
                     for k, v in THRESHOLDS.items() if coverage.get(k) is not None and coverage[k] < v],
        "to_curate": {"unmapped_funders": unmapped_funders.most_common(40),
                      "automatic_institutions": auto_insts.most_common(40),
                      "uncurated_domains": sorted({r["inst_id"][7:] for r in lead_rows
                                                   if r["inst_id"].startswith("domain:")})},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    _write_report(out, manifest, site_rows)
    return {"path": str(out), **manifest}


def _write_report(out: Path, man: dict[str, Any], site_rows: list[dict[str, str]]) -> None:
    c = man["coverage"]
    pct = lambda x: "—" if x is None else f"{100 * x:.1f}%"
    methods = Counter(r["method"] for r in site_rows)
    L = [f"# Normalização — snapshot {man['snapshot_id']}", "",
         f"Dicionários: sha256 `{man['dictionaries_sha256'][:16]}`. Gerado em {man['created_utc']}.", "",
         *(["## Atenção", "", *[f"- {w}" for w in man["warnings"]], ""] if man["warnings"] else []),
         "## Cobertura", "", "| Item | Valor |", "|---|---:|",
         f"| Instituição responsável resolvida | {pct(c['lead_institution_resolved'])} |",
         f"| Instituição responsável por dicionário curado | {pct(c['lead_institution_curated'])} |",
         f"| Locais resolvidos | {pct(c['sites_resolved'])} |",
         f"| Locais por dicionário curado | {pct(c['sites_curated'])} |",
         f"| Estudos com texto de financiamento | {c['studies_with_funding_text']} |",
         f"| — com algum financiador identificado | {pct(c['funding_text_with_any_funder'])} |",
         f"| — com financiador curado | {pct(c['funding_text_with_curated_funder'])} |",
         f"| Desfechos classificados | {pct(c['outcomes_classified'])} |",
         f"| Instituições distintas (curadas) | {c['distinct_institutions']} ({c['distinct_curated_institutions']}) |",
         f"| Termos distintos (palavras-chave brutas) | {c['distinct_terms']} ({c['distinct_raw_keywords']}) |", "",
         "Origem da instituição responsável: "
         + ", ".join(f"{k} {v}" for k, v in c["lead_institution_by_source"].items()) + ".", "",
         "Método de resolução dos locais: " + ", ".join(f"{k} {v}" for k, v in sorted(methods.items())) + ".", "",
         "## Classes de desfecho", "", "| Classe | Desfechos |", "|---|---:|"]
    L += [f"| {k} | {v} |" for k, v in c["outcome_classes"].items()]
    tc = man["to_curate"]
    L += ["", "## Para curadoria", "", "### Financiadores não mapeados", ""]
    L += [f"- {n} × {name}" for name, n in tc["unmapped_funders"]] or ["- nenhum"]
    L += ["", "### Instituições automáticas mais frequentes (não curadas)", ""]
    L += [f"- {n} × {name}" for name, n in tc["automatic_institutions"]] or ["- nenhuma"]
    L += ["", "### Domínios não curados", ""]
    L += [f"- {d}" for d in tc["uncurated_domains"]] or ["- nenhum"]
    (out / "normalization_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def latest(root: Path | None = None) -> Path | None:
    """Normalized dir for the latest snapshot and the current dictionaries, if it exists."""
    sdir = snap.latest_snapshot(root)
    if not sdir:
        return None
    out = output_dir(sdir, root)
    return out if (out / "manifest.json").exists() else None
