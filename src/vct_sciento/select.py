"""Topic selection on a registry snapshot: auditable phrase/category rules, review sheet, manual decisions.

Every study that matches anything gets a decision (included / review / excluded) and the reason. Rules:

* a term in the title or diagnosis, or two independent strong signals (keywords, sub-field label, a
  requested category label) → **included**;
* a single strong signal alone (only a keyword, or only the sub-field label) → **review**;
* a term found only in weak fields (description, intervention, inclusion criteria, outcomes) → **review**;
* a term found only in the exclusion criteria → **excluded** (the study is about something else);
* an exclusion term in a strong field, or a study outside the requested species / status / years →
  **excluded**, with the reason.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

from vct_mcp import snapshot as snap

from . import spec as specmod
from .spec import DECISIVE_FIELDS, FIELD_WEIGHTS, STRONG_FIELDS, fold

DECISIONS = ("included", "review", "excluded")
MANUAL_INCLUDE = {"incluir", "include", "incluido", "incluído", "sim", "yes", "i", "1"}
MANUAL_EXCLUDE = {"excluir", "exclude", "excluido", "excluído", "nao", "não", "no", "e", "0"}
REVIEW_COLUMNS = ["vct_code", "decisao_automatica", "motivo", "amostra_auditoria", "decisao_agente",
                  "inclusao_atendida", "exclusao_aplicada", "justificativa_agente", "decisao_manual", "observacao", "titulo", "diagnostico", "especies",
                  "status", "ano_inicio", "url"]
AUDIT_SAMPLE = 20  # candidates drawn at random (seeded) for the human audit of the agent's screening


# --------------------------------------------------------------------------- snapshot loading
def resolve_snapshot(snapshot_id: str = "latest", root: Path | None = None) -> Path:
    if snapshot_id in ("", "latest", None):
        sdir = snap.latest_snapshot(root)
        if not sdir:
            raise FileNotFoundError("no complete snapshot; run `vct-sciento snapshot create` first")
        return sdir
    sdir = snap.snapshots_dir(root) / snapshot_id
    if not (sdir / "manifest.json").exists():
        raise FileNotFoundError(f"snapshot {snapshot_id} not found")
    return sdir


def _read(sdir: Path, table: str) -> list[dict[str, str]]:
    with (sdir / "tables" / f"{table}.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_studies(sdir: Path) -> dict[str, dict[str, Any]]:
    studies = {r["vct_code"]: {**r, "keywords": [], "cats": {}, "outcomes": []} for r in _read(sdir, "studies")}
    for r in _read(sdir, "keywords"):
        studies[r["vct_code"]]["keywords"].append(r["keyword"])
    for r in _read(sdir, "categories"):
        studies[r["vct_code"]]["cats"].setdefault(r["field"], []).append(r["label"])
    for r in _read(sdir, "outcomes"):
        studies[r["vct_code"]]["outcomes"].append(" ".join(filter(None, (r["name"], r["measure"], r["endpoint"]))))
    return studies


# --------------------------------------------------------------------------- matching
def term_pattern(term: str) -> re.Pattern[str]:
    """Whole-phrase match on folded text; words may be joined by space, hyphen or slash; simple plurals."""
    words = [re.escape(w) for w in re.split(r"[\s\-/]+", fold(term)) if w]
    body = r"[\s\-/]+".join(words)
    # negated mentions ("non-lymphoma solid tumor", "non lymphoma") do not count
    return re.compile(rf"(?<![a-z0-9])(?<!non-)(?<!non ){body}(?:s|es)?(?![a-z0-9])")


NEGATION = re.compile(r"(?:\b(?:except|excluding|exclude|excluded|other than|not|no|without|never|rule out|"
                      r"ruled out|absence of)\b[^.;:|()]{0,40})$")


def _affirmed(pattern: re.Pattern[str], text: str) -> bool:
    """True when at least one occurrence is not negated ('any cancer except mast cell tumor' does not count)."""
    return any(not NEGATION.search(text[max(0, m.start() - 60):m.start()]) for m in pattern.finditer(text))


def _field_texts(st: dict[str, Any], fields: list[str]) -> dict[str, str]:
    getters = {
        "title": st["title"], "diagnosis": st["diagnosis"], "description": st["description"],
        "intervention": st["intervention"], "inclusion_criteria": st["inclusion_criteria"],
        "exclusion_criteria": st["exclusion_criteria"], "keywords": " | ".join(st["keywords"]),
        "subfield": " | ".join(st["cats"].get("subfield", [])), "outcomes": " | ".join(st["outcomes"]),
    }
    return {f: fold(getters[f]) for f in fields}


def _evaluate(st: dict[str, Any], spec: dict[str, Any], pats: list[tuple[str, re.Pattern[str]]],
              excl: list[tuple[str, re.Pattern[str]]]) -> dict[str, Any] | None:
    texts = _field_texts(st, spec["fields"])
    hits: dict[str, list[str]] = {}
    for field, text in texts.items():
        # exclusion criteria list conditions on purpose; negation there is meaningless
        found = [t for t, p in pats if (p.search(text) if field == "exclusion_criteria" else _affirmed(p, text))]
        if found:
            hits[field] = found
    cat_hits = []
    for key, labels in spec["categories"].items():
        have = {fold(x) for x in st["cats"].get(key, [])}
        cat_hits += [f"{key}={lab}" for lab in labels if fold(lab) in have]
    if not hits and not cat_hits:
        return None

    score = sum(FIELD_WEIGHTS[f] for f in hits) + 3 * len(cat_hits)
    strong = [f for f in hits if f in STRONG_FIELDS]
    terms = sorted({t for v in hits.values() for t in v})
    where = "; ".join(f"{f}: {', '.join(v)}" for f, v in hits.items())
    if cat_hits:
        where = "; ".join(filter(None, [where, "categoria: " + ", ".join(cat_hits)]))

    decisive = [f for f in hits if f in DECISIVE_FIELDS]
    n_strong_signals = len([f for f in strong if f not in DECISIVE_FIELDS]) + (1 if cat_hits else 0)
    if decisive or n_strong_signals >= 2:
        decision, reason = "included", f"termo no título/diagnóstico ou dois sinais fortes ({where})"
    elif n_strong_signals == 1:
        decision, reason = "review", f"um único sinal forte, sem título/diagnóstico ({where})"
    elif set(hits) == {"exclusion_criteria"}:
        decision, reason = "excluded", f"termo só nos critérios de exclusão ({where})"
    else:
        decision, reason = "review", f"termo só em campo fraco ({where})"

    strong_text = " ".join(texts.get(f, "") for f in STRONG_FIELDS if f in texts)
    excl_found = [t for t, p in excl if p.search(strong_text)]
    if decision != "excluded" and excl_found:
        decision, reason = "excluded", f"termo de exclusão em campo forte: {', '.join(excl_found)}"

    species = st["cats"].get("species", [])
    if decision != "excluded":
        if spec["species"] and not set(species) & set(spec["species"]):
            decision, reason = "excluded", f"espécie fora do recorte ({', '.join(species) or 'sem espécie'})"
        elif spec["status"] and st["status"] not in spec["status"]:
            decision, reason = "excluded", f"status fora do recorte ({st['status']})"
        elif spec["start_years"]:
            y = int(st["start_year"]) if st["start_year"] else None
            lo, hi = spec["start_years"]
            if y is None or not lo <= y <= hi:
                decision, reason = "excluded", f"ano de início fora do recorte ({st['start_year'] or 'sem data'})"
    return {
        "vct_code": st["vct_code"], "decision": decision, "reason": reason, "score": score,
        "matched_fields": sorted(hits) + (["categories"] if cat_hits else []), "matched_terms": terms,
        "title": st["title"], "diagnosis": st["diagnosis"], "species": species, "status": st["status"],
        "start_year": st["start_year"], "url": st["url"],
    }


def _suggestions(included: list[dict[str, Any]], studies: dict[str, dict[str, Any]],
                 pats: list[tuple[str, re.Pattern[str]]]) -> list[dict[str, Any]]:
    """Keywords / sub-field labels frequent among included studies and not covered by the terms."""
    c: Counter[str] = Counter()
    for row in included:
        st = studies[row["vct_code"]]
        for lab in set(map(fold, st["keywords"] + st["cats"].get("subfield", []))):
            if lab and not any(p.search(lab) for _, p in pats):
                c[lab] += 1
    return [{"term": t, "studies": n} for t, n in sorted(c.items(), key=lambda x: (-x[1], x[0])) if n >= 2][:15]


def _related(spec: dict[str, Any], studies: dict[str, dict[str, Any]], seen: set[str]) -> list[dict[str, Any]]:
    """For empty/very small topics: nearest studies by single words of the terms or by the species."""
    words = sorted({w for t in spec["terms"] for w in re.split(r"[\s\-/]+", fold(t)) if len(w) >= 5})
    wpats = [(w, term_pattern(w)) for w in words]
    out = []
    for code, st in studies.items():
        if code in seen:
            continue
        strong = " ".join(_field_texts(st, ["title", "diagnosis", "keywords", "subfield"]).values())
        found = [w for w, p in wpats if p.search(strong)]
        same_species = bool(spec["species"]) and bool(set(st["cats"].get("species", [])) & set(spec["species"]))
        if found or same_species:
            out.append({"vct_code": code, "title": st["title"], "species": st["cats"].get("species", []),
                        "why": ("palavra: " + ", ".join(found)) if found else "mesma espécie",
                        "score": len(found) * 2 + same_species, "url": st["url"]})
    out.sort(key=lambda r: (-r["score"], r["vct_code"]))
    return out[:10]


# --------------------------------------------------------------------------- public API
def select(spec_in: dict[str, Any], *, root: Path | None = None) -> dict[str, Any]:
    spec = specmod.validate(spec_in)
    sdir = resolve_snapshot(spec["snapshot"], root)
    manifest = json.loads((sdir / "manifest.json").read_text(encoding="utf-8"))
    studies = load_studies(sdir)
    pats = [(t, term_pattern(t)) for t in spec["terms"]]
    excl = [(t, term_pattern(t)) for t in spec["exclude_terms"]]

    rows = [r for st in studies.values() if (r := _evaluate(st, spec, pats, excl))]
    order = {d: i for i, d in enumerate(DECISIONS)}
    rows.sort(key=lambda r: (order[r["decision"]], -r["score"], r["vct_code"]))
    counts = {d: sum(1 for r in rows if r["decision"] == d) for d in DECISIONS}
    included = [r for r in rows if r["decision"] == "included"]

    warnings = []
    vocab = manifest.get("vocabulary") or {}
    for key, wanted in (("species", spec["species"]), ("status", spec["status"])):
        known = set(vocab.get(key, []))
        unknown = sorted(set(wanted) - known) if known else []
        if unknown:
            warnings.append({"code": f"unknown_{key}", "message": (
                f"{key} {unknown} não existe neste snapshot; rótulos válidos: {sorted(known)}")})
    for key, labels in spec["categories"].items():
        known = {fold(x) for x in vocab.get(key, [])}
        unknown = sorted(lab for lab in labels if known and fold(lab) not in known)
        if unknown:
            warnings.append({"code": "unknown_category", "message": (
                f"rótulos de {key} inexistentes neste snapshot: {unknown}")})
    if manifest.get("drift", {}).get("warnings"):
        warnings.append({"code": "snapshot_drift", "message": (
            "O snapshot mudou em relação ao anterior: " + "; ".join(manifest["drift"]["warnings"]))})
    if counts["included"] == 0:
        warnings.append({"code": "empty_topic", "message": (
            "Nenhum estudo do registro AVMA corresponde ao tema. O registro tem 859 estudos, quase todos em "
            "cães e gatos; veja 'related' para os estudos mais próximos e revise os termos.")})
    elif counts["included"] < 20:
        warnings.append({"code": "small_topic", "message": (
            f"Só {counts['included']} estudos incluídos: redes, mapa temático e evolução temática ficam "
            "limitados ou serão omitidos.")})
    if counts["review"]:
        warnings.append({"code": "needs_review", "message": (
            f"{counts['review']} estudos citam o tema só em campos fracos; confira-os na planilha de revisão.")})

    result = {
        "topic": spec["topic"],
        "spec": spec,
        "spec_hash": specmod.spec_hash(spec),
        "snapshot": {"id": sdir.name, "path": str(sdir),
                     "studies_sha256": manifest["files"]["tables/studies.csv"]["sha256"],
                     "n_studies": manifest["counts"]["studies"]},
        "created_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "counts": counts,
        "warnings": warnings,
        "suggested_terms": _suggestions(included, studies, pats) if included else [],
        "related": _related(spec, studies, {r["vct_code"] for r in rows}) if counts["included"] < 5 else [],
        "studies": rows,
        "audit_sample": _audit_sample(rows, spec["seed"]),
        "review": None,
    }
    result["final"] = _final(result)
    return result


def _audit_sample(candidates: list[dict[str, Any]], seed: int) -> list[str]:
    codes = sorted(r["vct_code"] for r in candidates)
    if len(codes) <= AUDIT_SAMPLE:
        return codes
    return sorted(random.Random(seed).sample(codes, AUDIT_SAMPLE))


def _final(result: dict[str, Any]) -> dict[str, Any]:
    """Final set. Precedence: human decision > agent decision > automatic rule."""
    codes, pending, by_source = [], [], Counter()
    for r in result["studies"]:
        human, agent = r.get("manual_decision"), r.get("agent_decision")
        if human in ("included", "excluded"):
            final, source = human, "humano"
        elif agent in ("included", "excluded"):
            final, source = agent, "agente"
        elif agent == "uncertain":
            final, source = "pending", "agente-incerto"
        elif r["decision"] == "review":
            final, source = "pending", "regra"
        else:
            final, source = r["decision"], "regra"
        r["final_decision"], r["final_source"] = final, source
        if final == "included":
            codes.append(r["vct_code"])
            by_source[source] += 1
        elif final == "pending":
            pending.append(r["vct_code"])
    return {"n": len(codes), "vct_codes": codes, "pending_review": len(pending), "pending_codes": pending,
            "included_by_source": dict(by_source)}


def output_dir(result: dict[str, Any], root: Path | None = None) -> Path:
    base = (root or snap.data_dir()) / "topics" / specmod.slugify(result["topic"])
    return base / f"{result['snapshot']['id']}_{result['spec_hash'][:8]}"


def write(result: dict[str, Any], out: Path | None = None, *, root: Path | None = None) -> Path:
    out = out or output_dir(result, root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "spec.json").write_text(json.dumps(result["spec"], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "selection.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    review_path = out / "revisao.csv"
    if not review_path.exists():  # never overwrite a sheet the user or the agent may be filling in
        sample = set(result.get("audit_sample", []))
        _write_sheet(review_path, [
            {"vct_code": r["vct_code"], "decisao_automatica": r["decision"], "motivo": r["reason"],
             "amostra_auditoria": "sim" if r["vct_code"] in sample else "", "decisao_agente": "",
             "inclusao_atendida": "", "exclusao_aplicada": "", "justificativa_agente": "", "decisao_manual": "", "observacao": "", "titulo": r["title"],
             "diagnostico": r["diagnosis"], "especies": ", ".join(r["species"]), "status": r["status"],
             "ano_inicio": r["start_year"], "url": r["url"]} for r in result["studies"]])
    return out


def reapply_screening(out: Path) -> bool:
    """After writing a selection again, re-apply the decisions already recorded in revisao.csv (agent or human),
    so a repeated run keeps the screening. Returns True when decisions were found."""
    sheet = out / "revisao.csv"
    if not sheet.exists():
        return False
    rows = _read_sheet(sheet)
    if not any(r["decisao_agente"].strip() or r["decisao_manual"].strip() for r in rows):
        return False
    apply_review(out)
    return True


def _write_sheet(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _read_sheet(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig") as f:
        return [{c: row.get(c) or "" for c in REVIEW_COLUMNS} for row in csv.DictReader(f)]


# --------------------------------------------------------------------------- adjudication (agent / human)
ADJUDICATION_GUIDE = (
    "Triagem por critérios. Para cada estudo, verifique cada critério de inclusão (I*) e de exclusão (E*) da "
    "especificação usando SÓ o texto mostrado (nunca conhecimento externo sobre o estudo). incluir: todos os "
    "critérios de inclusão atendidos e nenhum de exclusão aplicado. excluir: pelo menos um critério de inclusão "
    "não atendido ou um de exclusão aplicado; informe quais. incerto: o texto não basta; fica para a revisão "
    "humana. Avalie todos os candidatos, inclusive os que a regra automática excluiu. A justificativa é curta e "
    "cita o trecho que decide."
)


def _snippets(text: str, pats: list[tuple[str, re.Pattern[str]]], width: int = 140, per_field: int = 2) -> list[str]:
    folded = fold(text)
    out = []
    for _, p in pats:
        for m in list(p.finditer(folded))[:per_field]:
            a, b = max(0, m.start() - width), min(len(folded), m.end() + width)
            out.append(("…" if a else "") + folded[a:m.start()] + "[[" + m.group(0) + "]]" + folded[m.end():b]
                       + ("…" if b < len(folded) else ""))
    return list(dict.fromkeys(out))[:per_field * 2]


def adjudication_packet(selection_dir: Path, which: str = "pending", limit: int = 25,
                        offset: int = 0) -> dict[str, Any]:
    """Studies to adjudicate, with the evidence text. which: pending | review | sample | all."""
    result = json.loads((selection_dir / "selection.json").read_text(encoding="utf-8"))
    studies = load_studies(Path(result["snapshot"]["path"]))
    sheet = {r["vct_code"]: r for r in _read_sheet(selection_dir / "revisao.csv")}
    sample = set(result.get("audit_sample", []))
    pats = [(t, term_pattern(t)) for t in result["spec"]["terms"]]

    def wanted(r: dict[str, Any]) -> bool:
        done = bool(sheet.get(r["vct_code"], {}).get("decisao_agente"))
        if which == "review":
            return r["decision"] == "review"
        if which == "sample":
            return r["vct_code"] in sample
        if which == "all":
            return True
        return not done  # pending: every candidate the agent has not screened yet

    chosen = [r for r in result["studies"] if wanted(r)]
    items = []
    for r in chosen[offset:offset + limit]:
        st = studies[r["vct_code"]]
        evidence = {f: _snippets(t, pats) for f, t in (
            ("title", st["title"]), ("diagnosis", st["diagnosis"]), ("keywords", " | ".join(st["keywords"])),
            ("description", st["description"]), ("intervention", st["intervention"]),
            ("inclusion_criteria", st["inclusion_criteria"]), ("exclusion_criteria", st["exclusion_criteria"]),
            ("outcomes", " | ".join(st["outcomes"])))}
        items.append({
            "vct_code": r["vct_code"], "auto_decision": r["decision"], "auto_reason": r["reason"],
            "audit_sample": r["vct_code"] in sample, "title": st["title"], "diagnosis": st["diagnosis"],
            "species": st["cats"].get("species", []), "subfields": st["cats"].get("subfield", []),
            "keywords": st["keywords"], "intervention": st["intervention"][:300],
            "description_start": st["description"][:500], "evidence": {k: v for k, v in evidence.items() if v},
            "current": {k: sheet.get(r["vct_code"], {}).get(k, "") for k in
                        ("decisao_agente", "inclusao_atendida", "exclusao_aplicada", "justificativa_agente",
                         "decisao_manual")},
        })
    return {"topic": result["topic"], "terms": result["spec"]["terms"], "species": result["spec"]["species"],
            "criteria": result["spec"]["criteria"], "guide": ADJUDICATION_GUIDE, "which": which, "total": len(chosen), "offset": offset,
            "returned": len(items), "next_offset": offset + len(items) if offset + len(items) < len(chosen) else None,
            "items": items}


AGENT_VALUES = {"incluir": "included", "excluir": "excluded", "incerto": "uncertain"}
HUMAN_VALUES = {"incluir", "excluir", ""}


def _ids(value: Any) -> list[str]:
    items = value if isinstance(value, list) else re.split(r"[;,\s]+", str(value or ""))
    return sorted({str(x).strip().upper() for x in items if str(x).strip()})


def check_criteria(decision: str, met: list[str], applied: list[str], criteria: dict[str, Any]) -> str | None:
    """Return an error message when an agent decision contradicts the criteria it reported."""
    inc = {c["id"] for c in criteria["inclusion"]}
    exc = {c["id"] for c in criteria["exclusion"]}
    bad = (set(met) - inc) | (set(applied) - exc)
    if bad:
        return f"unknown criteria {sorted(bad)}"
    if decision == "incluir" and (set(met) != inc or applied):
        return "incluir needs every inclusion criterion met and no exclusion criterion applied"
    if decision == "excluir" and set(met) == inc and not applied:
        return "excluir needs an inclusion criterion not met or an exclusion criterion applied"
    return None


def record_decisions(selection_dir: Path, decisions: dict[str, str], reviewer: str,
                     justifications: dict[str, str] | None = None,
                     criteria: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Write decisions into revisao.csv and apply them.

    reviewer='agente': each incluir/excluir needs a justification and the criteria it is based on
    (criteria[code] = {"inclusion_met": ["I1", ...], "exclusion_applied": ["E2", ...]}), consistent with the
    decision. reviewer='humano': incluir/excluir, with an optional note.
    """
    if reviewer not in ("agente", "humano"):
        raise ValueError("reviewer must be 'agente' or 'humano'")
    justifications, criteria = justifications or {}, criteria or {}
    result = json.loads((selection_dir / "selection.json").read_text(encoding="utf-8"))
    spec_criteria = result["spec"]["criteria"]
    path = selection_dir / "revisao.csv"
    rows = _read_sheet(path)
    known = {r["vct_code"] for r in rows}
    unknown = sorted((set(decisions) | set(justifications) | set(criteria)) - known)
    if unknown:
        raise ValueError(f"codes not in this selection: {unknown}")
    decisions = {c: fold(v) for c, v in decisions.items()}
    allowed = set(AGENT_VALUES) | {""} if reviewer == "agente" else HUMAN_VALUES
    bad = {c: v for c, v in decisions.items() if v not in allowed}
    if bad:
        raise ValueError(f"invalid values {bad}; allowed: {sorted(allowed - {''})}")
    if reviewer == "agente":
        problems = {}
        for c, v in decisions.items():
            if not v:
                continue
            if not str(justifications.get(c, "")).strip():
                problems[c] = "missing justification"
            elif v != "incerto":
                cr = criteria.get(c) or {}
                err = check_criteria(v, _ids(cr.get("inclusion_met")), _ids(cr.get("exclusion_applied")),
                                     spec_criteria)
                if err:
                    problems[c] = err
        if problems:
            raise ValueError(f"agent decisions rejected (nothing saved): {problems}")
    for r in rows:
        c = r["vct_code"]
        if c not in decisions and c not in justifications:
            continue
        if reviewer == "agente":
            r["decisao_agente"] = decisions.get(c, r["decisao_agente"])
            cr = criteria.get(c) or {}
            r["inclusao_atendida"] = ";".join(_ids(cr.get("inclusion_met")))
            r["exclusao_aplicada"] = ";".join(_ids(cr.get("exclusion_applied")))
            r["justificativa_agente"] = snap.redact(justifications.get(c, r["justificativa_agente"]))[:600]
        else:
            if c in decisions:
                r["decisao_manual"] = decisions[c]
            if c in justifications:
                r["observacao"] = snap.redact(justifications[c])[:600]
    _write_sheet(path, rows)
    return apply_review(selection_dir)


def _wilson(k: int, n: int, z: float = 1.959964) -> list[float] | None:
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def _kappa(pairs: list[tuple[str, str]]) -> float | None:
    if len(pairs) < 2:
        return None
    labels = sorted({x for p in pairs for x in p})
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    pe = sum((sum(a == lab for a, _ in pairs) / n) * (sum(b == lab for _, b in pairs) / n) for lab in labels)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0


def _precision(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    checked = [r for r in rows if r.get(key) in ("included", "excluded")]
    k = sum(r[key] == "included" for r in checked)
    return {"checked": len(checked), "confirmed": k,
            "precision": round(k / len(checked), 4) if checked else None, "ci95": _wilson(k, len(checked))}


def apply_review(selection_dir: Path, review_file: Path | None = None) -> dict[str, Any]:
    """Merge agent and human decisions from revisao.csv into selection.json and compute fidelity metrics."""
    sel_path = selection_dir / "selection.json"
    result = json.loads(sel_path.read_text(encoding="utf-8"))
    review_file = review_file or selection_dir / "revisao.csv"
    raw = review_file.read_bytes()
    sheet = {r["vct_code"]: r for r in _read_sheet(review_file)}
    unknown_values = []
    for r in result["studies"]:
        row = sheet.get(r["vct_code"], {})
        for k in ("manual_decision", "manual_note", "agent_decision", "agent_justification",
                  "agent_inclusion_met", "agent_exclusion_applied"):
            r.pop(k, None)
        human = fold(row.get("decisao_manual", ""))
        if human in MANUAL_INCLUDE:
            r["manual_decision"] = "included"
        elif human in MANUAL_EXCLUDE:
            r["manual_decision"] = "excluded"
        elif human:
            unknown_values.append({"vct_code": r["vct_code"], "column": "decisao_manual", "value": human})
        if row.get("observacao"):
            r["manual_note"] = row["observacao"]
        agent = fold(row.get("decisao_agente", ""))
        if agent in AGENT_VALUES:
            r["agent_decision"] = AGENT_VALUES[agent]
            r["agent_justification"] = row.get("justificativa_agente", "")
            r["agent_inclusion_met"] = _ids(row.get("inclusao_atendida"))
            r["agent_exclusion_applied"] = _ids(row.get("exclusao_aplicada"))
        elif agent:
            unknown_values.append({"vct_code": r["vct_code"], "column": "decisao_agente", "value": agent})

    rows = result["studies"]
    sample = set(result.get("audit_sample", []))
    sampled = [r for r in rows if r["vct_code"] in sample and r["decision"] == "included"]
    review_rows = [r for r in rows if r["decision"] == "review"]
    both = [(r["agent_decision"], r["manual_decision"]) for r in rows
            if r.get("agent_decision") in ("included", "excluded") and r.get("manual_decision")]
    result["review"] = {
        "file": str(review_file), "sha256": hashlib.sha256(raw).hexdigest(),
        "applied_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "agent_decisions": Counter(r["agent_decision"] for r in rows if r.get("agent_decision")),
        "human_decisions": Counter(r["manual_decision"] for r in rows if r.get("manual_decision")),
        "unknown_values": unknown_values,
        # how often the automatic 'included' rule was right, on the random audit sample
        "audit_sample_size": len(sample),
        "auto_precision_by_agent": _precision(sampled, "agent_decision"),
        "auto_precision_by_human": _precision(sampled, "manual_decision"),
        "review_resolved": sum(1 for r in review_rows if r.get("manual_decision")
                               or r.get("agent_decision") in ("included", "excluded")),
        "review_total": len(review_rows),
        "agent_vs_human": {"n": len(both), "agreement": round(sum(a == b for a, b in both) / len(both), 4)
                           if both else None, "kappa": _kappa(both)},
        "screening": _screening_metrics(rows, result["spec"]["criteria"]),
    }
    result["final"] = _final(result)
    sel_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    write_screening_report(selection_dir, result)
    return result


def _screening_metrics(rows: list[dict[str, Any]], criteria: dict[str, Any]) -> dict[str, Any]:
    screened = [r for r in rows if r.get("agent_decision")]
    confusion: dict[str, Counter[str]] = {d: Counter() for d in DECISIONS}
    for r in screened:
        confusion[r["decision"]][r["agent_decision"]] += 1
    inc_ids = [c["id"] for c in criteria["inclusion"]]
    reasons: Counter[str] = Counter()
    for r in screened:
        if r["agent_decision"] != "excluded":
            continue
        for cid in r.get("agent_exclusion_applied", []):
            reasons[cid] += 1
        for cid in inc_ids:
            if cid not in r.get("agent_inclusion_met", []):
                reasons[f"{cid} não atendido"] += 1
    agent_incl = [r for r in screened if r["agent_decision"] == "included"]
    rule_incl = [r for r in screened if r["decision"] == "included" and r["agent_decision"] != "uncertain"]
    return {
        "candidates": len(rows), "screened_by_agent": len(screened), "not_screened": len(rows) - len(screened),
        "rule_vs_agent": {d: dict(c) for d, c in confusion.items()},
        "exclusion_reasons": dict(sorted(reasons.items())),
        # agreement of the automatic rule with the agent over every screened candidate
        "rule_precision_vs_agent": round(sum(r["agent_decision"] == "included" for r in rule_incl) / len(rule_incl),
                                         4) if rule_incl else None,
        "rule_recall_vs_agent": round(sum(r["decision"] == "included" for r in agent_incl) / len(agent_incl), 4)
        if agent_incl else None,
    }


# --------------------------------------------------------------------------- screening report
FINAL_LABEL = {"included": "incluído", "excluded": "excluído", "pending": "pendente"}
RULE_LABEL = {"included": "incluído pela regra", "review": "em revisão", "excluded": "excluído pela regra"}
DECISION_LABEL = {"included": "incluir", "excluded": "excluir", "uncertain": "incerto", "review": "revisar"}


def _cell(text: Any, limit: int = 160) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = t if len(t) <= limit else t[: limit - 1] + "…"
    return t.replace("|", "\\|")


def write_screening_report(selection_dir: Path, result: dict[str, Any]) -> dict[str, Path]:
    """triagem.md (criteria, flow, reasons, per-study decisions) and triagem.csv (one row per candidate)."""
    rows, rv, fin, spec = result["studies"], result["review"], result["final"], result["spec"]
    sc = rv["screening"]
    csv_path = selection_dir / "triagem.csv"
    cols = ["vct_code", "titulo", "diagnostico", "decisao_regra", "motivo_regra", "decisao_agente",
            "inclusao_atendida", "exclusao_aplicada", "justificativa_agente", "decisao_humana", "observacao",
            "decisao_final", "fonte_final", "url"]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({"vct_code": r["vct_code"], "titulo": r["title"], "diagnostico": r["diagnosis"],
                        "decisao_regra": r["decision"], "motivo_regra": r["reason"],
                        "decisao_agente": DECISION_LABEL.get(r.get("agent_decision", ""), ""),
                        "inclusao_atendida": ";".join(r.get("agent_inclusion_met", [])),
                        "exclusao_aplicada": ";".join(r.get("agent_exclusion_applied", [])),
                        "justificativa_agente": r.get("agent_justification", ""),
                        "decisao_humana": DECISION_LABEL.get(r.get("manual_decision", ""), ""),
                        "observacao": r.get("manual_note", ""), "decisao_final": r["final_decision"],
                        "fonte_final": r["final_source"], "url": r["url"]})

    excluded_rule = result["counts"]["excluded"]
    agent_counts = Counter(r.get("agent_decision") for r in rows if r.get("agent_decision"))
    final_excl = sum(1 for r in rows if r["final_decision"] == "excluded")
    L = [f"# Triagem — {result['topic']}", "",
         (f"- Registro: AVMA Veterinary Clinical Trials Registry, snapshot `{result['snapshot']['id']}` "
          f"({result['snapshot']['n_studies']} estudos; studies.csv sha256 "
          f"`{result['snapshot']['studies_sha256'][:16]}`)"),
         f"- Especificação: hash `{result['spec_hash'][:16]}`; termos: {', '.join(spec['terms'])}"
         + (f"; termos de exclusão: {', '.join(spec['exclude_terms'])}" if spec["exclude_terms"] else "")
         + (f"; espécies: {', '.join(spec['species'])}" if spec["species"] else ""),
         f"- Planilha de decisões: sha256 `{rv['sha256'][:16]}`; aplicada em {rv['applied_utc']}", "",
         "## Critérios de elegibilidade", ""]
    L += [f"- **{c['id']}** (inclusão): {c['text']}" for c in spec["criteria"]["inclusion"]]
    L += [f"- **{c['id']}** (exclusão): {c['text']}" for c in spec["criteria"]["exclusion"]]
    L += ["", "## Fluxo", "",
          "| Etapa | Estudos |", "|---|---:|",
          f"| Estudos no snapshot | {result['snapshot']['n_studies']} |",
          f"| Candidatos pela busca por termos/categorias | {sc['candidates']} |",
          (f"| — incluídos pela regra / em revisão / excluídos pela regra | {result['counts']['included']} / "
           f"{result['counts']['review']} / {excluded_rule} |"),
          f"| Triados pelo agente com os critérios | {sc['screened_by_agent']} |",
          (f"| — incluir / excluir / incerto | {agent_counts.get('included', 0)} / "
           f"{agent_counts.get('excluded', 0)} / {agent_counts.get('uncertain', 0)} |"),
          f"| Decisões humanas registradas | {sum(rv['human_decisions'].values())} |",
          f"| Excluídos (final) | {final_excl} |",
          f"| Pendentes (sem decisão final) | {fin['pending_review']} |",
          f"| **Incluídos (final)** | **{fin['n']}** |", ""]
    src = fin["included_by_source"]
    if src:
        L += ["Origem da decisão dos incluídos: " + ", ".join(f"{k} {v}" for k, v in sorted(src.items())) + ".", ""]
    if sc["exclusion_reasons"]:
        L += ["## Motivos de exclusão (triagem do agente)", "", "| Critério | Estudos |", "|---|---:|"]
        L += [f"| {k} | {v} |" for k, v in sc["exclusion_reasons"].items()]
        L += ["", "Um estudo pode ser excluído por mais de um critério.", ""]
    L += ["## Concordância", ""]
    if sc["screened_by_agent"]:
        L += ["| Regra × agente | incluir | excluir | incerto |", "|---|---:|---:|---:|"]
        for d in DECISIONS:
            c = sc["rule_vs_agent"][d]
            L.append(f"| {RULE_LABEL[d]} | {c.get('included', 0)} | "
                     f"{c.get('excluded', 0)} | {c.get('uncertain', 0)} |")
        L += ["", f"- Precisão da regra automática em relação ao agente: {sc['rule_precision_vs_agent']}",
              ("- Sensibilidade da regra entre os candidatos (incluídos pelo agente que a regra também incluiu): "
               f"{sc['rule_recall_vs_agent']}")]
    ah = rv["agent_vs_human"]
    L.append(f"- Agente × humano: {ah['n']} estudos conferidos pelos dois; concordância {ah['agreement']}; "
             f"kappa de Cohen {ah['kappa']}" if ah["n"] else
             f"- Agente × humano: nenhuma conferência humana ainda (amostra de auditoria sorteada: "
             f"{rv['audit_sample_size']} estudos, coluna amostra_auditoria da planilha).")
    if sc["not_screened"]:
        L.append(f"- Atenção: {sc['not_screened']} candidatos ainda não foram triados pelo agente; para eles vale "
                 "a regra automática.")
    L.append("- A busca só alcança estudos que citam algum termo ou categoria; estudos sobre o tema sem nenhuma "
             "dessas menções não entram como candidatos.")
    for title, key in (("Incluídos", "included"), ("Excluídos", "excluded"), ("Pendentes", "pending")):
        sel = [r for r in rows if r["final_decision"] == key]
        if not sel:
            continue
        L += ["", f"## {title} ({len(sel)})", "",
              "| Código | Título | Critérios (atendidos / aplicados) | Decisão (fonte) | Justificativa |",
              "|---|---|---|---|---|"]
        for r in sel:
            crit = " / ".join(filter(None, [";".join(r.get("agent_inclusion_met", [])),
                                            ";".join(r.get("agent_exclusion_applied", []))])) or "—"
            why = r.get("manual_note") or r.get("agent_justification") or r["reason"]
            L.append(f"| [{r['vct_code']}]({r['url']}) | {_cell(r['title'], 90)} | {crit} | "
                     f"{FINAL_LABEL[key]} ({r['final_source']}) | {_cell(why)} |")
    md_path = selection_dir / "triagem.md"
    md_path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"md": md_path, "csv": csv_path}


def summary(result: dict[str, Any], limit: int = 10) -> dict[str, Any]:
    """Compact view for tool outputs (no full study list)."""
    def brief(r: dict[str, Any]) -> dict[str, Any]:
        return {k: r[k] for k in ("vct_code", "title", "reason", "species", "status", "start_year")}
    return {
        "topic": result["topic"], "spec_hash": result["spec_hash"][:12], "snapshot": result["snapshot"]["id"],
        "terms": result["spec"]["terms"], "species": result["spec"]["species"],
        "counts": result["counts"],
        "final": {k: result["final"][k] for k in ("n", "pending_review", "included_by_source")},
        "audit_sample_size": len(result.get("audit_sample", [])),
        "warnings": result["warnings"], "review": result.get("review"),
        "included_sample": [brief(r) for r in result["studies"] if r["decision"] == "included"][:limit],
        "to_review": [brief(r) for r in result["studies"] if r["decision"] == "review"][:limit],
        "excluded_sample": [brief(r) for r in result["studies"] if r["decision"] == "excluded"][:limit],
        "suggested_terms": result["suggested_terms"], "related": result["related"],
    }
