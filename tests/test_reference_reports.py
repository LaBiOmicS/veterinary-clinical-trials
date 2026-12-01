"""Phase 6 acceptance on the real snapshot (run with `uv run pytest -m snapshot`): one command (`vct-sciento run`)
gives the full report of every reference topic, empty ones included."""

import json
from pathlib import Path

import pytest

from vct_mcp import snapshot
from vct_sciento import cli
from vct_sciento import spec as specmod

pytestmark = pytest.mark.snapshot
pytest.importorskip("matplotlib")

SNAPSHOT = "2026-11-25"
TOPICS = {"linfoma": 90, "osteossarcoma canino": 103, "osteoartrite": 31, "epilepsia": 18,
          "laminite em equinos": 0, "mastite bovina": 0}


@pytest.mark.parametrize("topic", list(TOPICS))
def test_one_command_report(tmp_path, capsys, topic):
    if not (snapshot.snapshots_dir() / SNAPSHOT / "manifest.json").exists():
        pytest.skip(f"snapshot {SNAPSHOT} not present")
    spec = specmod.draft_from_topic(topic)
    spec.pop("_draft")
    spec["snapshot"] = SNAPSHOT
    path = tmp_path / "topic.yaml"
    specmod.dump_yaml(spec, path)
    assert cli.main(["run", str(path), "--out", str(tmp_path / "sel"), "--formats", "html,docx"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["n"] == TOPICS[topic]
    html = Path(out["files"]["html"]).read_text(encoding="utf-8")
    assert "Resumo" in html and "Avisos e limitações" in html
    if TOPICS[topic] >= 20:
        assert out["figures"] >= 8 and "Rede: coocorrência de termos" in html
    elif TOPICS[topic]:
        assert out["figures"] >= 4 and "Redes" in html
    else:
        assert out["figures"] == 0
