import asyncio
import csv
import json
import re
from pathlib import Path

import pytest

from vct_mcp import parse, snapshot

FIX = Path(__file__).parent / "fixtures"
CARD = {
    "id": 15407,
    "vct_code": "VCT16000283",
    "name": "Canine lymphoma treated with prednisone (steroid) only",
    "status": "Completed",
    "absolute_url": "https://veterinaryclinicaltrials.org/s/canine-lymphoma-treated-with-prednisone-steroid-only-162395/?ref=gallery",
    "visible_sc_items": [
        {"label": "Canine", "parent_label": "Species", "tag_path": "species-20_canine-21"},
        {"label": "Oncology", "parent_label": "Primary field", "tag_path": "primary-field-19_oncology-1"},
        {"label": "Lymphoma or leukemia", "parent_label": "Oncology",
         "tag_path": "primary-field-19_oncology-1_lymphoma-or-leukemia-31"},
        {"label": "Drug", "parent_label": "Intervention type", "tag_path": "intervention-type_drug-334"},
    ],
}


@pytest.fixture()
def snap(tmp_path):
    sdir = tmp_path / "snapshots" / "2026-01-01"
    (sdir / "raw" / "pages").mkdir(parents=True)
    (sdir / "raw" / "cards.json").write_text(json.dumps([CARD]))
    html = (FIX / "study_VCT16000283.html").read_text(encoding="utf-8")
    islands = parse.page_islands(html)  # unsanitized, as stored by older versions -> build must scrub it
    islands["d_sv_content"]["description"] += " Questions: call (515) 294-4900 or write to someone@iastate.edu."
    (sdir / "raw" / "pages" / "VCT16000283.json").write_text(json.dumps(
        {"vct_code": "VCT16000283", "url": parse.clean_url(CARD["absolute_url"]), "islands": islands}))
    return sdir


def test_snapshot_islands_drop_secrets():
    isl = parse.snapshot_islands((FIX / "study_VCT16000283.html").read_text(encoding="utf-8"))
    svv = isl["d_sv_values"]
    assert "csrfToken" not in svv and "mapsKey" not in svv
    assert not {"contactName", "contactEmail", "spPhoneConditional"} & set(svv)
    assert svv["institutionDomain"] == "iastate.edu" and svv["studyStartDate"] == "April 1, 2016"
    text = json.dumps(isl)
    assert "@" not in text and "294-4900" not in text


def test_record_has_no_personal_data():
    rec = parse.parse_study_page((FIX / "study_VCT16000283.html").read_text(encoding="utf-8"), base_url="", url="")
    assert rec["contact"] == {"institutionDomain": "iastate.edu", "genericEmailDomain": False}
    assert "@" not in json.dumps(rec) and "294-4900" not in json.dumps(rec)


def test_dates_and_helpers():
    assert parse.parse_date("Sept. 30, 2017") == "2017-09-30"
    assert parse.parse_date("Feb. 30, 2020") is None
    assert snapshot.plausible_date("0202-02-23") is None
    assert snapshot.site_region(None, "Guelph, Ontario, Canada") == ("ON", "Canada")
    assert snapshot.site_region(None, "16756 SE 82nd Ave, Clackamas, OR 97015, USA") == ("OR", "United States")
    assert snapshot.redact("mail a.b@vet.x.edu or 515-294-4900; dose 10 mg/kg") == "mail [email] or [telefone]; dose 10 mg/kg"


def test_build_tables(snap):
    man = snapshot.build_tables(snap)
    assert man["complete"] and man["counts"]["studies"] == 1 and not man["errors"]
    rows = list(csv.DictReader((snap / "tables" / "studies.csv").open(encoding="utf-8")))
    r = rows[0]
    assert (r["start_date"], r["end_date"], r["duration_days"]) == ("2016-04-01", "2017-09-30", "547")
    assert r["institution_domain"] == "iastate.edu" and r["legacy_ahsd"] == "true"
    assert r["status"] == "COMPLETED"
    cats = list(csv.DictReader((snap / "tables" / "categories.csv").open(encoding="utf-8")))
    assert {c["field"] for c in cats} == {"species", "primaryField", "subfield", "interventionType"}
    sites = list(csv.DictReader((snap / "tables" / "sites.csv").open(encoding="utf-8")))
    assert sites and all(s["country"] == "United States" for s in sites)
    # privacy: no e-mail addresses or phone numbers anywhere in the snapshot (tables and raw)
    for f in [*(snap / "tables").glob("*.csv"), *(snap / "raw").rglob("*.json")]:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text), f.name
        assert "294-4900" not in text and "555-0100" not in text, f.name
    # provenance: hashes match the files
    for name, info in man["files"].items():
        assert snapshot._sha256(snap / name) == info["sha256"]


def test_build_is_deterministic(snap):
    a = snapshot.build_tables(snap)["files"]
    b = snapshot.build_tables(snap)["files"]
    assert a == b


def test_missing_page_marks_incomplete(snap):
    cards = json.loads((snap / "raw" / "cards.json").read_text(encoding="utf-8"))
    cards.append({**CARD, "id": 1, "vct_code": "VCT99999999"})
    (snap / "raw" / "cards.json").write_text(json.dumps(cards))
    man = snapshot.build_tables(snap)
    assert not man["complete"] and man["counts"]["missing_pages"] == 1


def test_complete_snapshot_is_immutable(snap):
    snapshot.build_tables(snap)
    root = snap.parent.parent
    with pytest.raises(FileExistsError):
        asyncio.run(snapshot.harvest("2026-01-01", root=root))
    assert snapshot.latest_snapshot(root) == snap
