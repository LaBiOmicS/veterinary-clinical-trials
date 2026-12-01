"""Regression on the real registry snapshot (run with `uv run pytest -m snapshot`)."""

import pytest

from vct_mcp import snapshot
from vct_sciento import select as sel
from vct_sciento import spec as specmod

pytestmark = pytest.mark.snapshot

SNAPSHOT = "2026-11-25"
# Reviewed by hand on 2026-11-25 (precision of automatic inclusion = 100% on all four non-empty topics).
EXPECTED = {
    "linfoma": {"included": 90},
    "osteossarcoma canino": {"included": 103},
    "osteoartrite": {"included": 31},
    "epilepsia": {"included": 18},
    "laminite em equinos": {"included": 0, "review": 1},
    "mastite bovina": {"included": 0, "review": 0},
}
MUST_EXCLUDE = {"linfoma": "VCT16000004", "osteoartrite": "VCT16000422"}


@pytest.fixture(scope="module")
def available():
    if not (snapshot.snapshots_dir() / SNAPSHOT / "manifest.json").exists():
        pytest.skip(f"snapshot {SNAPSHOT} not present")


@pytest.mark.parametrize("topic", list(EXPECTED))
def test_reference_topic(available, topic):
    spec = specmod.draft_from_topic(topic)
    spec.pop("_draft")
    spec["snapshot"] = SNAPSHOT
    res = sel.select(spec)
    for k, v in EXPECTED[topic].items():
        assert res["counts"][k] == v, (topic, k, res["counts"])
    if topic in MUST_EXCLUDE:
        assert MUST_EXCLUDE[topic] not in res["final"]["vct_codes"]
