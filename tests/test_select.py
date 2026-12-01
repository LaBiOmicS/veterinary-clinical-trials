import csv
import json

import pytest

from vct_mcp import snapshot
from vct_sciento import select as sel
from vct_sciento import spec as specmod

STUDIES = [
    # code, title, diagnosis, description, exclusion, species, subfield, keywords
    ("VCT20000001", "Rapamycin for dogs with osteosarcoma", "Osteosarcoma", "", "", "Canine",
     "Osteosarcoma or bone tumor", ["bone cancer"]),
    ("VCT20000002", "Pain control after limb amputation", "Pain", "Many dogs have bone cancer.", "", "Canine", "", []),
    ("VCT20000003", "Oxaliplatin phase 1", "Non-lymphoma solid tumor", "", "", "Canine", "", []),
    ("VCT20000004", "Glioma vaccine", "Glioma", "", "Dogs with osteosarcoma are excluded", "Canine", "", []),
    ("VCT20000005", "Cats with bone tumors", "Osteosarcoma", "", "", "Feline", "", []),
    ("VCT20000006", "Supplement study", "Healthy dogs", "", "", "Canine", "Osteosarcoma or bone tumor", []),
    ("VCT20000007", "Beef cattle lameness", "Septic arthritis", "", "", "Agricultural animal", "", ["arthritis"]),
    ("VCT20000008", "Dogs with arthritis", "Osteoarthritis", "", "", "Canine", "Osteoarthritis", []),
]


@pytest.fixture()
def root(tmp_path):
    sdir = tmp_path / "snapshots" / "2026-01-01"
    t = sdir / "tables"
    t.mkdir(parents=True)

    def write(name, rows):
        with (t / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=snapshot.TABLES[name], extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    write("studies", [{"vct_code": c, "title": ti, "diagnosis": dg, "description": de, "exclusion_criteria": ex,
                       "status": "COMPLETED", "start_year": "2020", "url": f"https://x/{c}"}
                      for c, ti, dg, de, ex, *_ in STUDIES])
    cats = []
    for c, *_, sp, sub, _kw in STUDIES:
        cats.append({"vct_code": c, "field": "species", "label": sp, "parent_label": "Species"})
        if sub:
            cats.append({"vct_code": c, "field": "subfield", "label": sub, "parent_label": "Oncology"})
    write("categories", cats)
    write("keywords", [{"vct_code": c, "keyword": k} for c, *_, kws in STUDIES for k in kws])
    write("outcomes", [])
    (sdir / "manifest.json").write_text(json.dumps({
        "complete": True, "counts": {"studies": len(STUDIES)},
        "files": {"tables/studies.csv": {"sha256": snapshot._sha256(t / "studies.csv")}}}))
    return tmp_path


def decisions(result):
    return {r["vct_code"]: r["decision"] for r in result["studies"]}


def test_draft_from_portuguese_topic():
    d = specmod.draft_from_topic("osteossarcoma canino")
    assert d["species"] == ["Canine"] and "osteosarcoma" in d["terms"] and "bone cancer" in d["terms"]
    assert specmod.draft_from_topic("mastite bovina")["species"] == ["Agricultural animal"]
    unknown = specmod.draft_from_topic("doença misteriosa")
    assert unknown["_draft"]["unmatched_text"]


def test_spec_validation():
    with pytest.raises(specmod.SpecError):
        specmod.validate({"topic": "x"})
    s = {"topic": "x", "terms": ["a"]}
    assert specmod.spec_hash(s) == specmod.spec_hash(dict(s))


def test_term_pattern():
    p = sel.term_pattern("bone tumor")
    assert p.search(specmod.fold("Dogs with bone tumors")) and p.search("bone-tumor")
    assert not sel.term_pattern("arthritis").search("osteoarthritis")
    assert not sel.term_pattern("lymphoma").search(specmod.fold("Non-lymphoma solid tumor"))


def test_selection_rules(root):
    spec = specmod.draft_from_topic("osteossarcoma canino")
    spec.pop("_draft")
    res = sel.select(spec, root=root)
    d = decisions(res)
    assert d["VCT20000001"] == "included"          # title + diagnosis
    assert d["VCT20000002"] == "review"            # only in the description
    assert d["VCT20000004"] == "excluded"          # only in the exclusion criteria
    assert d["VCT20000005"] == "excluded"          # feline, outside the species filter
    assert d["VCT20000006"] == "review"            # single strong signal (sub-field label only)
    assert res["final"]["vct_codes"] == ["VCT20000001"]


def test_negation_and_dictionary_exclusions(root):
    lym = {"topic": "linfoma", "terms": ["lymphoma"]}
    assert "VCT20000003" not in decisions(sel.select(lym, root=root))
    oa = specmod.draft_from_topic("osteoartrite")
    oa.pop("_draft")
    d = decisions(sel.select(oa, root=root))
    assert d["VCT20000008"] == "included" and d["VCT20000007"] == "excluded"


def test_empty_topic_warns_and_relates(root):
    spec = specmod.draft_from_topic("mastite bovina")
    spec.pop("_draft")
    res = sel.select(spec, root=root)
    assert res["final"]["n"] == 0
    assert res["warnings"][0]["code"] == "empty_topic"
    assert [r["vct_code"] for r in res["related"]] == ["VCT20000007"]


def test_review_roundtrip(root, tmp_path):
    spec = specmod.draft_from_topic("osteossarcoma canino")
    spec.pop("_draft")
    res = sel.select(spec, root=root)
    out = sel.write(res, tmp_path / "sel")
    rows = list(csv.DictReader((out / "revisao.csv").open(encoding="utf-8")))
    for r in rows:
        r["decisao_manual"] = {"VCT20000001": "incluir", "VCT20000006": "excluir", "VCT20000002": "Incluir"}.get(
            r["vct_code"], "")
    with (out / "revisao.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sel.REVIEW_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    final = sel.apply_review(out)
    assert final["final"]["vct_codes"] == ["VCT20000001", "VCT20000002"]
    assert final["final"]["pending_review"] == 0
    assert final["review"]["auto_precision_by_human"]["precision"] == 1.0
    sel.write(final, out)  # must not overwrite the filled-in sheet
    assert "incluir" in (out / "revisao.csv").read_text(encoding="utf-8")


def test_negated_mentions_do_not_count():
    p = sel.term_pattern("mast cell tumor")
    assert not sel._affirmed(p, specmod.fold("Any metastatic cancer except mast cell tumor"))
    assert not sel._affirmed(p, "dogs without mast cell tumors")
    assert sel._affirmed(p, "dogs with mast cell tumors")
    assert sel._affirmed(p, "no prior chemotherapy. dogs with mast cell tumor")


def test_agent_screening_with_criteria(root, tmp_path):
    spec = specmod.draft_from_topic("osteossarcoma canino")
    spec.pop("_draft")
    assert [c["id"] for c in spec["criteria"]["inclusion"]] == ["I1", "I2"]
    out = sel.write(sel.select(spec, root=root), tmp_path / "adj")
    pk = sel.adjudication_packet(out)
    assert pk["total"] == len(sel.select(spec, root=root)["studies"])      # every candidate, incl. rule-excluded
    assert pk["criteria"]["exclusion"][0]["id"] == "E1"
    item = next(i for i in pk["items"] if i["vct_code"] == "VCT20000002")
    assert "[[bone cancer]]" in item["evidence"]["description"][0]

    ok = {"inclusion_met": ["I1", "I2"], "exclusion_applied": []}
    with pytest.raises(ValueError, match="justification"):
        sel.record_decisions(out, {"VCT20000002": "excluir"}, "agente")
    with pytest.raises(ValueError, match="incluir needs"):                  # contradicts its own criteria
        sel.record_decisions(out, {"VCT20000001": "incluir"}, "agente", {"VCT20000001": "x"},
                             {"VCT20000001": {"inclusion_met": ["I1"]}})
    with pytest.raises(ValueError, match="excluir needs"):
        sel.record_decisions(out, {"VCT20000002": "excluir"}, "agente", {"VCT20000002": "x"},
                             {"VCT20000002": ok})
    with pytest.raises(ValueError, match="unknown criteria"):
        sel.record_decisions(out, {"VCT20000002": "excluir"}, "agente", {"VCT20000002": "x"},
                             {"VCT20000002": {"exclusion_applied": ["E9"]}})
    with pytest.raises(ValueError, match="invalid"):
        sel.record_decisions(out, {"VCT20000002": "incerto"}, "humano")

    dec = {"VCT20000001": "incluir", "VCT20000002": "excluir", "VCT20000006": "incerto",
           "VCT20000004": "excluir", "VCT20000005": "excluir"}
    just = {"VCT20000001": "osteosarcoma no diagnóstico", "VCT20000002": "câncer ósseo só como contexto",
            "VCT20000006": "só a subárea; texto insuficiente", "VCT20000004": "glioma; OS só na exclusão",
            "VCT20000005": "felino"}
    crit = {"VCT20000001": ok, "VCT20000002": {"inclusion_met": ["I2"], "exclusion_applied": ["E2"]},
            "VCT20000004": {"inclusion_met": "I2", "exclusion_applied": "E1"},
            "VCT20000005": {"inclusion_met": ["I1"]}}
    res = sel.record_decisions(out, dec, "agente", just, crit)
    assert res["final"]["vct_codes"] == ["VCT20000001"]
    assert res["final"]["pending_codes"] == ["VCT20000006"]
    sc = res["review"]["screening"]
    assert sc["screened_by_agent"] == 5 and sc["not_screened"] == 0
    assert sc["exclusion_reasons"] == {"E1": 1, "E2": 1, "I1 não atendido": 2, "I2 não atendido": 1}
    assert sc["rule_precision_vs_agent"] == 1.0
    assert res["review"]["auto_precision_by_agent"]["precision"] == 1.0
    assert sel.adjudication_packet(out)["total"] == 0                       # nothing left for the agent

    md = (out / "triagem.md").read_text(encoding="utf-8")
    assert "**I1** (inclusão)" in md and "| **Incluídos (final)** | **1** |" in md and "glioma; OS só" in md
    tri = list(csv.DictReader((out / "triagem.csv").open(encoding="utf-8")))
    assert {r["vct_code"]: r["exclusao_aplicada"] for r in tri}["VCT20000004"] == "E1"

    res = sel.record_decisions(out, {"VCT20000002": "incluir", "VCT20000001": "incluir"}, "humano")
    assert res["final"]["vct_codes"] == ["VCT20000001", "VCT20000002"]      # human overrides agent
    assert res["final"]["included_by_source"] == {"humano": 2}
    assert res["review"]["agent_vs_human"]["n"] == 2 and res["review"]["agent_vs_human"]["agreement"] == 0.5


def test_custom_criteria_validation():
    base = {"topic": "x", "terms": ["a"]}
    s = specmod.validate({**base, "criteria": {"inclusion": ["Cães com X"], "exclusion": ["Só desfecho"]}})
    assert s["criteria"]["inclusion"][0] == {"id": "I1", "text": "Cães com X"}
    with pytest.raises(specmod.SpecError):
        specmod.validate({**base, "criteria": {"inclusion": [{"id": "E1", "text": "y"}]}})
    with pytest.raises(specmod.SpecError):
        specmod.validate({**base, "criteria": {"inclusion": [], "exclusion": ["y"]}})


def test_audit_sample_is_seeded():
    rows = [{"vct_code": f"VCT{i:08d}"} for i in range(100)]
    a, b = sel._audit_sample(rows, 42), sel._audit_sample(rows, 42)
    assert a == b and len(a) == sel.AUDIT_SAMPLE and a != sel._audit_sample(rows, 7)


def test_unknown_labels_warn_instead_of_failing(root):
    man = json.loads((root / "snapshots" / "2026-01-01" / "manifest.json").read_text(encoding="utf-8"))
    man["vocabulary"] = {"species": ["Canine", "Feline", "Agricultural animal"], "status": ["COMPLETED"]}
    (root / "snapshots" / "2026-01-01" / "manifest.json").write_text(json.dumps(man))
    res = sel.select({"topic": "x", "terms": ["osteosarcoma"], "species": ["Dog"]}, root=root)
    assert "unknown_species" in [w["code"] for w in res["warnings"]]


def test_dictionaries_are_valid():
    import re as _re

    from vct_sciento import normalize as norm
    from vct_sciento.spec import DICT_DIR

    for name in [*norm.DICTIONARIES, "topic_terms.csv", "species.csv"]:
        with (DICT_DIR / name).open(encoding="utf-8") as f:
            rows = list(csv.reader(f))
        assert len({len(r) for r in rows}) == 1, f"{name}: rows with a different number of columns"
        header = rows[0]
        for r in rows[1:]:
            for col, val in zip(header, r, strict=True):
                if col in ("pattern",) and val:
                    _re.compile(val)
    ids = [r["inst_id"] for r in norm._rows("institutions.csv")]
    assert len(ids) == len(set(ids))
    fids = [r["funder_id"] for r in norm._rows("funders.csv")]
    assert len(fids) == len(set(fids))
    domains = [d for r in norm._rows("institutions.csv") for d in r["domains"].split("|") if d]
    assert len(domains) == len(set(domains))
