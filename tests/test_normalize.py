import csv
import json

import pytest

from vct_mcp import snapshot
from vct_sciento import normalize as norm


def test_clean_facility_and_terms():
    assert norm.clean_facility("Atlantic Animal Clinic 1315 NE Sunview Ter, Jensen Beach, FL") == "atlantic animal clinic"
    assert norm.clean_facility("Wisconsin Veterinary Referral Center - Waukesha") == "wisconsin veterinary referral center"
    assert norm.normalize_term("Dogs") == "canine"
    assert norm.normalize_term("Seizures") == "seizure"
    assert norm.normalize_term("osteoarthritis") == "osteoarthritis"
    assert norm.normalize_term("OSA") == "osteosarcoma"
    assert norm.diagnosis_terms("Lymphoma, lymphoid leukemia, or multiple myeloma") == [
        "lymphoma", "lymphoid leukemia", "multiple myeloma"]


def test_funders_of():
    ids = [f["funder_id"] for f in norm.funders_of("The American Kennel Club Canine Health Foundation; NIH/NCI")]
    assert ids == ["akc_chf", "nci", "nih"]
    f = norm.funders_of("Morris Animal Foundation, and a Kansas State University intramural grant")
    assert [x["funder_id"] for x in f] == ["inst:ksu", "maf"]
    assert norm.funders_of("N/A") == []
    new = norm.funders_of("Acme Petbio")
    assert new[0]["curated"] is False and new[0]["name"] == "acme petbio"   # unknown funders are kept, flagged


def test_outcome_classes():
    assert norm.outcome_classes("Progression free survival at 6 months") == ["survival_progression"]
    assert "safety" in norm.outcome_classes("Adverse events, VCOG-CTCAE")
    assert norm.outcome_classes("xyz") == ["other"]


@pytest.fixture()
def sdir(tmp_path):
    d = tmp_path / "snapshots" / "2026-01-01"
    t = d / "tables"
    t.mkdir(parents=True)

    def write(name, rows):
        with (t / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=snapshot.TABLES[name], extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    write("studies", [
        {"vct_code": "VCT20000001", "institution_domain": "colostate.edu", "generic_email_domain": "false",
         "funding_sources": "Morris Animal Foundation", "diagnosis": "Osteosarcoma"},
        {"vct_code": "VCT20000002", "institution_domain": "gmail.com", "generic_email_domain": "true",
         "funding_sources": "Acme Petbio", "diagnosis": "Lymphoma"},
        {"vct_code": "VCT20000003", "institution_domain": "newvet.example", "generic_email_domain": "false"},
    ])
    write("sites", [
        {"vct_code": "VCT20000001", "site_index": "0", "facility": "Colorado State University", "state": "CO"},
        {"vct_code": "VCT20000002", "site_index": "0", "facility": "Friendship Hospital for Animals", "state": "DC"},
        {"vct_code": "VCT20000003", "site_index": "0", "facility": "Friendship Hosptial for Animals", "state": "DC"},
        {"vct_code": "VCT20000003", "site_index": "1", "facility": "Field Sites", "state": "FL"},
        {"vct_code": "VCT20000003", "site_index": "2", "facility": "Jane Q Doe", "state": "TX"},
    ])
    write("investigators", [{"vct_code": "VCT20000003", "investigator_index": "0", "name": "Jane Q Doe"}])
    write("outcomes", [{"vct_code": "VCT20000001", "kind": "primary", "outcome_index": "0", "name": "Survival time"}])
    write("keywords", [{"vct_code": "VCT20000001", "keyword": "Dogs"}])
    (d / "manifest.json").write_text(json.dumps({
        "complete": True, "counts": {"studies": 3},
        "files": {"tables/studies.csv": {"sha256": snapshot._sha256(t / "studies.csv")}}}))
    return d


def test_run_on_new_data(sdir, tmp_path):
    res = norm.run(sdir, root=tmp_path)
    out = tmp_path / "normalized" / "2026-01-01" / norm.version_hash()[:12]
    lead = {r["vct_code"]: r for r in csv.DictReader((out / "study_institutions.csv").open(encoding="utf-8"))}
    assert lead["VCT20000001"]["inst_id"] == "csu" and lead["VCT20000001"]["curated"] == "true"
    # generic e-mail -> first site; typo variant merged into one automatic institution
    assert lead["VCT20000002"]["source"].startswith("first site")
    # an unseen domain is kept, flagged as not curated, and listed for curation
    assert lead["VCT20000003"]["inst_id"] == "domain:newvet.example" and lead["VCT20000003"]["curated"] == "false"
    assert res["to_curate"]["uncurated_domains"] == ["newvet.example"]
    sites = list(csv.DictReader((out / "site_institutions.csv").open(encoding="utf-8")))
    friendship = {r["inst_id"] for r in sites if "friendship" in r["facility"].lower()}
    assert len(friendship) == 1
    methods = {r["facility"]: r["method"] for r in sites}
    assert methods["Field Sites"].startswith("not an institution")
    assert methods["Jane Q Doe"] == "not an institution (investigator name)"
    assert any("lead_institution_curated" in w for w in res["warnings"])        # coverage below threshold
    assert (out / "normalization_report.md").read_text(encoding="utf-8").startswith("# Normalização")
    again = norm.run(sdir, root=tmp_path)
    assert again["files"] == res["files"]                                        # deterministic


def test_drift_detects_format_change(tmp_path):
    base = tmp_path / "snapshots"
    for sid, cov, labels in (("2026-01-01", 0.98, ["Canine"]), ("2026-02-01", 0.40, ["Canine", "Avian"])):
        (base / sid).mkdir(parents=True)
        (base / sid / "manifest.json").write_text(json.dumps({
            "complete": True, "counts": {"studies": 100}, "field_coverage": {"diagnosis": cov},
            "vocabulary": {"species": labels}}))
    man = json.loads((base / "2026-02-01" / "manifest.json").read_text(encoding="utf-8"))
    d = snapshot.drift_against_previous(base / "2026-02-01", man)
    assert d["previous"] == "2026-01-01"
    assert any("diagnosis" in w for w in d["warnings"]) and any("Avian" in w for w in d["warnings"])
