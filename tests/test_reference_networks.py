"""Phase 5 regression on the real snapshot (run with `uv run pytest -m snapshot`): networks are computed for
large reference topics, omitted for small ones, and the output is deterministic."""

from pathlib import Path

import pytest

from vct_mcp import snapshot
from vct_sciento import analysis as A
from vct_sciento import select as sel
from vct_sciento import spec as specmod

pytestmark = pytest.mark.snapshot
pytest.importorskip("igraph")

SNAPSHOT = "2026-11-25"


@pytest.fixture(scope="module")
def selections(tmp_path_factory):
    if not (snapshot.snapshots_dir() / SNAPSHOT / "manifest.json").exists():
        pytest.skip(f"snapshot {SNAPSHOT} not present")
    out = {}
    for topic in ("osteossarcoma canino", "osteoartrite", "epilepsia"):
        spec = specmod.draft_from_topic(topic)
        spec.pop("_draft")
        spec["snapshot"] = SNAPSHOT
        out[topic] = sel.write(sel.select(spec), Path(tmp_path_factory.mktemp(specmod.slugify(topic))))
    return out


def test_large_topic_networks(selections):
    r1 = A.analyze(selections["osteossarcoma canino"], write=False)
    r2 = A.analyze(selections["osteossarcoma canino"], write=False)
    assert r1["results_sha256"] == r2["results_sha256"]
    net, th = r1["blocks"]["networks"], r1["blocks"]["thematic"]
    for k in ("collaboration", "funder_institution", "terms"):
        assert "omitted" not in net[k], k
        assert net[k]["nodes_in_map"] >= 20 and net[k]["clustering"]["clusters"] >= 2
    assert "osteosarcoma" in net["excluded_terms"]
    labels = {nd["label"] for nd in net["collaboration"]["nodes"]}
    assert "Colorado State University" in labels
    assert len(th["thematic_map"]["themes"]) >= 3
    assert th["evolution"]["global_themes_by_period"]
    assert th["conceptual_structure"]["k"] >= 2


def test_small_topics_omit_correctly(selections):
    oa = A.analyze(selections["osteoartrite"], write=False)          # 31 studies, sparse keywords
    assert "omitted" in oa["blocks"]["networks"]["funder_institution"]
    assert "omitted" in oa["blocks"]["thematic"]["thematic_map"]
    ep = A.analyze(selections["epilepsia"], write=False)             # 18 studies < 20
    assert "omitted" in ep["blocks"]["networks"]
    assert any(w["code"] == "networks_omitted" for w in ep["warnings"])
