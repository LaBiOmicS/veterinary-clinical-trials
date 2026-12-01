import json
from pathlib import Path

import pytest

from vct_mcp import parse

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def page():
    return (FIX / "study_VCT16000283.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def cards():
    return json.loads((FIX / "search_sample.json").read_text(encoding="utf-8"))["studies"]


def test_html_to_text_lists():
    assert parse.html_to_text("<ul><li>A &amp; B</li><li>C</li></ul>") == "- A & B\n- C"
    assert parse.html_to_text(None) == ""


def test_status_and_species_normalisation():
    assert parse.norm_status("Recruiting") == "RECRUITING"
    assert parse.norm_status("completed with results") == "COMPLETED_WITH_RESULTS"
    with pytest.raises(ValueError):
        parse.norm_status("active not recruiting")
    assert parse.norm_species("cão") == "Canine"
    assert parse.norm_species("CAT") == "Feline"


def test_parse_study_page(page):
    rec = parse.parse_study_page(page, base_url="https://veterinaryclinicaltrials.org", url="https://x/s/y/?ref=gallery")
    assert rec["vctCode"] == "VCT16000283"
    assert rec["title"].startswith("Canine lymphoma")
    assert rec["diagnosis"].startswith("Canine Lymphoma")
    assert rec["eligibility"]["inclusionCriteria"].startswith("- Dogs with lymphoma")
    assert rec["outcomes"]["primary"]["endpoint"] == "Death or euthanasia"
    assert len(rec["outcomes"]["secondary"]) == 2
    assert set(rec["funding"]["types"]) == {"company", "institution"}
    assert rec["investigators"][0]["name"] == "Nome Fictício"
    assert rec["investigators"][0]["organization"] is None  # "AVMA" hosting account dropped
    locs = rec["locations"]
    assert locs and all("lat" in loc for loc in locs)
    assert rec["url"] == "https://x/s/y/"


def test_filter_locations_near(page):
    rec = parse.parse_study_page(page, base_url="", url="")
    near = parse.filter_locations_near(rec["locations"], 43.05, -76.07, 50)  # Syracuse, NY
    assert near and near[0]["distanceMi"] < 5
    assert all(loc["distanceMi"] <= 50 for loc in near)


def test_card_index_and_matching(cards):
    card = cards[0]
    idx = parse.card_to_index(card)
    assert parse.VCT_RE.match(idx["vctCode"])
    assert idx["status"] in parse.STATUS_CODES.values()
    sp = idx["species"][0]
    assert parse.card_matches(card, {"species": {parse.norm_label(sp)}})
    assert not parse.card_matches(card, {"species": {"no-such-species"}})
    assert parse.card_matches(card, {"vctCodes": {idx["vctCode"]}})


def test_prune_keeps_false():
    assert parse.prune({"a": "", "b": False, "c": [None, 1], "d": {}}) == {"b": False, "c": [1]}


def test_location_synonyms_and_unknown_keys():
    import pytest

    from vct_mcp.server import norm_location
    assert norm_location({"zip": "80523", "distance": 300}) == {"zip": "80523", "radiusMi": 300}
    assert norm_location({"latitude": 40.5, "lng": -105.1, "radius": 50}) == {"lat": 40.5, "lon": -105.1,
                                                                              "radiusMi": 50}
    with pytest.raises(ValueError, match="unknown key 'km'"):
        norm_location({"zip": "80523", "km": 10})
