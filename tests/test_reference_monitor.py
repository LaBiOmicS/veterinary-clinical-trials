"""Phase 7 acceptance on the real snapshots (`uv run pytest -m snapshot`): the 'what changed' report between
two harvests (2026-11-25 → 2026-12-01)."""

from pathlib import Path

import pytest

from vct_mcp import snapshot
from vct_sciento import monitor
from vct_sciento.report import diffreport

pytestmark = pytest.mark.snapshot
OLD, NEW = "2026-11-25", "2026-12-01"


def test_real_registry_diff(tmp_path):
    base = snapshot.snapshots_dir()
    if not all((base / s / "manifest.json").exists() for s in (OLD, NEW)):
        pytest.skip("reference snapshots not present")
    d = monitor.registry_diff(OLD, NEW, root=snapshot.data_dir(), write=False)
    assert d["studies"] == {"old": 859, "new": 859, "added": 0, "removed": 0, "changed": 7}
    assert d["status_transitions"] == [{"from": "RECRUITING", "to": "COMPLETED", "studies": 7}]
    assert d["drift"]["warnings"] == []
    for lang in ("pt", "en", "es"):
        files = diffreport.build_registry(d, tmp_path, lang, ["html"])
        html = Path(files["html"]).read_text(encoding="utf-8")
        assert "859" in html and "{" not in html.split("</style>")[1]
