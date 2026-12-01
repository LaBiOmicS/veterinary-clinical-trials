"""Live checks against veterinaryclinicaltrials.org — run with `uv run pytest -m live`."""

import pytest

from vct_mcp import server

pytestmark = pytest.mark.live


async def test_search_and_count_agree():
    s = await server.vct_search_studies(query="lymphoma", species=["dog"], pageSize=5)
    c = await server.vct_get_study_count(query="lymphoma", species=["dog"])
    assert s["totalCount"] == c["totalCount"] > 0
    assert len(s["studies"]) == 5 and "nextPageToken" in s


async def test_recruiting_filter():
    s = await server.vct_search_studies(statusFilter=["RECRUITING"], pageSize=20)
    assert s["totalCount"] > 0
    assert {x["status"] for x in s["studies"]} == {"RECRUITING"}


async def test_record_by_vct_code():
    r = await server.vct_get_study_record(identifier="VCT16000283", locationLimit=2)
    assert r["vctCode"] == "VCT16000283" and r["status"] == "COMPLETED"
    assert len(r["locations"]) == 2 and r["filtersApplied"]["locationsTotal"] > 2


async def test_unknown_code():
    r = await server.vct_get_study_record(identifier="VCT00000000")
    assert "error" in r


async def test_find_eligible():
    r = await server.vct_find_eligible(species="dog", conditions=["osteosarcoma"], maxResults=2)
    assert r["candidates"] and all(c["status"] == "RECRUITING" for c in r["candidates"])
    assert all("Canine" in c["species"] for c in r["candidates"])
