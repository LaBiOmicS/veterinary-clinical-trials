"""Topic specification (`topic.yaml`): validation, defaults, drafting from a free-text topic, hashing."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import unicodedata
from functools import cache
from pathlib import Path
from typing import Any

DICT_DIR = Path(__file__).parent / "dictionaries"

FIELD_WEIGHTS = {  # where a term hit counts, and how strongly
    "title": 3, "diagnosis": 3, "keywords": 2, "subfield": 3,
    "intervention": 1, "description": 1, "inclusion_criteria": 1, "outcomes": 1, "exclusion_criteria": 0,
}
STRONG_FIELDS = ("title", "diagnosis", "keywords", "subfield")
DECISIVE_FIELDS = ("title", "diagnosis")  # one hit here is enough; other strong signals need a second one
DEFAULT_FIELDS = list(FIELD_WEIGHTS)
SPECIES_LABELS = ("Canine", "Feline", "Equine", "Exotics/Wildlife", "Agricultural animal")
STATUS = ("RECRUITING", "COMPLETED", "COMPLETED_WITH_RESULTS", "SUSPENDED", "PENDING")
CATEGORY_KEYS = ("species", "primaryField", "subfield", "interventionType", "financialIncentive")
LANGS = ("pt", "en", "es")


class SpecError(ValueError):
    pass


CRITERIA_TEMPLATES = {
    "pt": {
        "I1": "O objeto principal do estudo é {topic}: os animais estudados têm a condição, ou a intervenção, o "
              "diagnóstico ou o desfecho principal é dirigido a ela.",
        "I2": "A espécie estudada inclui: {species}.",
        "E1": "O tema aparece só como critério de elegibilidade, comorbidade, sinal clínico, complicação possível "
              "ou desfecho secundário de outro problema.",
        "E2": "O tema é citado só como contexto, exemplo, histórico ou aplicação futura (ex.: estudo em animais "
              "saudáveis para um ensaio posterior).",
        "E3": "A menção ao tema é negada ou excluída (ex.: 'exceto', 'sem', 'não').",
    },
    "en": {
        "I1": "The main object of the study is {topic}: the animals studied have the condition, or the "
              "intervention, diagnosis or primary outcome is aimed at it.",
        "I2": "The species studied include: {species}.",
        "E1": "The topic appears only as an eligibility criterion, comorbidity, clinical sign, possible "
              "complication or secondary outcome of another problem.",
        "E2": "The topic is cited only as context, example, background or future application (e.g. a study in "
              "healthy animals for a later trial).",
        "E3": "The mention of the topic is negated or excluded (e.g. 'except', 'without', 'not').",
    },
    "es": {
        "I1": "El objeto principal del estudio es {topic}: los animales estudiados tienen la condición, o la "
              "intervención, el diagnóstico o el desenlace principal se dirige a ella.",
        "I2": "La especie estudiada incluye: {species}.",
        "E1": "El tema aparece solo como criterio de elegibilidad, comorbilidad, signo clínico, complicación "
              "posible o desenlace secundario de otro problema.",
        "E2": "El tema se cita solo como contexto, ejemplo, antecedente o aplicación futura (p. ej. estudio en "
              "animales sanos para un ensayo posterior).",
        "E3": "La mención del tema está negada o excluida (p. ej. 'excepto', 'sin', 'no').",
    },
}


def default_criteria(topic: str, species: list[str], language: str = "pt") -> dict[str, list[dict[str, str]]]:
    t = CRITERIA_TEMPLATES.get(language, CRITERIA_TEMPLATES["pt"])
    inc = [{"id": "I1", "text": t["I1"].format(topic=topic)}]
    if species:
        inc.append({"id": "I2", "text": t["I2"].format(species=", ".join(species))})
    exc = [{"id": k, "text": t[k]} for k in ("E1", "E2", "E3")]
    return {"inclusion": inc, "exclusion": exc}


def _criteria(raw: Any, topic: str, species: list[str], lang: str) -> dict[str, list[dict[str, str]]]:
    if not raw:
        return default_criteria(topic, species, lang)
    if not isinstance(raw, dict):
        raise SpecError("criteria must be {inclusion: [...], exclusion: [...]}")
    out: dict[str, list[dict[str, str]]] = {}
    seen: set[str] = set()
    for kind, prefix in (("inclusion", "I"), ("exclusion", "E")):
        items = []
        for n, it in enumerate(raw.get(kind) or [], 1):
            item = {"id": f"{prefix}{n}", "text": it} if isinstance(it, str) else dict(it)
            cid, text = str(item.get("id") or "").strip(), str(item.get("text") or "").strip()
            if not cid.startswith(prefix) or not text:
                raise SpecError(f"{kind} criteria need an id starting with {prefix} and a text: {it!r}")
            if cid in seen:
                raise SpecError(f"duplicated criterion id {cid}")
            seen.add(cid)
            items.append({"id": cid, "text": text})
        out[kind] = items
    if not out["inclusion"]:
        raise SpecError("give at least one inclusion criterion")
    return out


def fold(text: str) -> str:
    """Lowercase, strip accents and collapse whitespace (used for every comparison)."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().casefold()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(text)).strip("-")[:60] or "tema"


@cache
def _topic_dictionary() -> list[dict[str, Any]]:
    rows = []
    with (DICT_DIR / "topic_terms.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            words = {fold(w) for col in ("pt", "es", "en_terms") for w in r[col].split("|") if w.strip()}
            words.add(fold(r["key"]))
            rows.append({"key": r["key"], "aliases": sorted(words, key=len, reverse=True),
                         "en_terms": [t.strip() for t in r["en_terms"].split("|") if t.strip()],
                         "exclude_terms": [t.strip() for t in (r.get("exclude_terms") or "").split("|") if t.strip()]})
    return rows


@cache
def _species_dictionary() -> dict[str, str]:
    out = {}
    with (DICT_DIR / "species.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for w in r["words"].split("|"):
                out[fold(w)] = r["label"]
    return out


def draft_from_topic(topic: str, language: str = "pt") -> dict[str, Any]:
    """Turn a free-text topic ('osteossarcoma canino') into a draft spec using the bundled dictionaries."""
    if not topic or not topic.strip():
        raise SpecError("topic is empty")
    text = fold(topic)
    species = sorted({lab for w, lab in _species_dictionary().items() if re.search(rf"\b{re.escape(w)}\b", text)})
    rest = text
    for w in sorted(_species_dictionary(), key=len, reverse=True):
        rest = re.sub(rf"\b{re.escape(w)}\b", " ", rest)
    with_stopwords = re.sub(r"\s+", " ", rest).strip()  # dictionary aliases may contain "de", "of"...
    rest = re.sub(r"\b(em|de|do|da|dos|das|in|of|the|en|del|y|e|and)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()

    terms: list[str] = []
    excludes: list[str] = []
    matched: list[str] = []
    for entry in _topic_dictionary():
        if any(re.search(rf"\b{re.escape(a)}\b", t) for a in entry["aliases"] for t in (rest, with_stopwords)):
            matched.append(entry["key"])
            terms += entry["en_terms"]
            excludes += entry["exclude_terms"]
    if not terms and rest:
        terms = [rest]  # unknown topic: use the text itself; the user/agent should refine it
    spec = {
        "topic": topic.strip(),
        "terms": list(dict.fromkeys(terms)),
        "exclude_terms": list(dict.fromkeys(excludes)),
        "fields": DEFAULT_FIELDS,
        "categories": {},
        "species": species,
        "status": [],
        "start_years": None,
        "snapshot": "latest",
        "language": language,
        "seed": 42,
        "criteria": default_criteria(topic.strip(), species, language),
        "_draft": {"dictionary_entries": matched, "unmatched_text": rest if not matched else ""},
    }
    return spec


def load(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        import yaml

        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    return validate(data)


def dump_yaml(spec: dict[str, Any], path: str | Path) -> None:
    import yaml

    Path(path).write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")


def validate(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise SpecError("spec must be a mapping")
    spec = {k: v for k, v in data.items() if not k.startswith("_")}
    if not str(spec.get("topic") or "").strip():
        raise SpecError("'topic' is required")
    terms = [str(t).strip() for t in spec.get("terms") or [] if str(t).strip()]
    cats = spec.get("categories") or {}
    if not terms and not cats:
        raise SpecError("give at least one term or one category label")
    unknown_cat = set(cats) - set(CATEGORY_KEYS)
    if unknown_cat:
        raise SpecError(f"unknown categories {sorted(unknown_cat)}; valid: {list(CATEGORY_KEYS)}")
    fields = spec.get("fields") or DEFAULT_FIELDS
    bad = set(fields) - set(FIELD_WEIGHTS)
    if bad:
        raise SpecError(f"unknown fields {sorted(bad)}; valid: {list(FIELD_WEIGHTS)}")
    # labels are checked against the snapshot's own vocabulary in select(), so new registry labels work
    species = [str(s) for s in spec.get("species") or []]
    status = [str(s).upper() for s in spec.get("status") or []]
    years = spec.get("start_years")
    if years is not None and not (isinstance(years, list) and len(years) == 2
                                  and all(isinstance(y, int) for y in years) and years[0] <= years[1]):
        raise SpecError("start_years must be [first, last] integers")
    lang = spec.get("language") or "pt"
    if lang not in LANGS:
        raise SpecError(f"language must be one of {LANGS}")
    return {
        "topic": str(spec["topic"]).strip(),
        "terms": terms,
        "exclude_terms": [str(t).strip() for t in spec.get("exclude_terms") or [] if str(t).strip()],
        "fields": list(fields),
        "categories": {k: [str(x) for x in (v if isinstance(v, list) else [v])] for k, v in cats.items()},
        "species": species,
        "status": status,
        "start_years": years,
        "snapshot": str(spec.get("snapshot") or "latest"),
        "language": lang,
        "seed": int(spec.get("seed", 42)),
        "criteria": _criteria(spec.get("criteria"), str(spec["topic"]).strip(), species, lang),
    }


def spec_hash(spec: dict[str, Any]) -> str:
    canon = json.dumps(validate(spec), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()
