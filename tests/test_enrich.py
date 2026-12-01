"""Phase 8 (offline): ROR name rule and the cached fetcher."""

from __future__ import annotations

from vct_sciento.enrich import ror
from vct_sciento.enrich.http import Fetcher


def test_ror_name_rule():
    assert ror.name_agrees("University of Guelph (Ontario Veterinary College)", ["Ontario Veterinary College"])
    assert ror.name_agrees("Johns Hopkins University", ["Johns Hopkins University"])
    assert not ror.name_agrees("Pleasant Valley Veterinary Clinic", ["Lebanon Valley College"])
    assert not ror.name_agrees("Kindred Biosciences", ["BD Biosciences (United States)"])


def test_fetcher_cache_key_ignores_secrets(tmp_path, monkeypatch):
    f = Fetcher("ror", tmp_path, offline=True)
    assert f._key("/organizations", {"affiliation": "a", "email": "x@y"}) == f._key("/organizations", {"affiliation": "a"})
