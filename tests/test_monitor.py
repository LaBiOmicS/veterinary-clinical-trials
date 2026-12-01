"""Phase 7: snapshot diff, topic update with screening carried over, update routine."""

import csv
import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("matplotlib")

from test_analysis import _registry

from vct_mcp import snapshot
from vct_sciento import cli, monitor
from vct_sciento import select as sel

OSA_GONE = "VCT17000000"       # osteosarcoma study removed from the registry
OSA_TEXT = "VCT20000003"       # osteosarcoma study whose diagnosis text changes
OSA_STATUS = "VCT24000015"     # osteosarcoma study recruiting → completed, results posted
NEW_OSA = "VCT26000900"


def _rows(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _save(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _second_snapshot(tmp_path):
    old = tmp_path / "snapshots" / "2026-01-01"
    new = tmp_path / "snapshots" / "2026-02-01"
    shutil.copytree(old, new)
    st = _rows(new / "tables" / "studies.csv")
    st = [r for r in st if r["vct_code"] != OSA_GONE]
    for r in st:
        if r["vct_code"] == OSA_TEXT:
            r["diagnosis"] = "Appendicular osteosarcoma"
        if r["vct_code"] == OSA_STATUS:
            r["status"], r["has_results"], r["results_text"] = "COMPLETED", "true", "Median survival 300 days"
    new_row = {**st[0], "vct_code": NEW_OSA, "title": "Osteosarcoma vaccine trial", "url": f"https://x/{NEW_OSA}",
               "status": "RECRUITING", "start_year": "2026"}
    st.append(new_row)
    _save(new / "tables" / "studies.csv", st)
    for name in ("categories", "sites", "investigators", "outcomes", "keywords", "funding_types"):
        f = new / "tables" / f"{name}.csv"
        _save(f, [r for r in _rows(f) if r["vct_code"] != OSA_GONE])
    cats = _rows(new / "tables" / "categories.csv")
    cats.append({**cats[0], "vct_code": NEW_OSA})
    _save(new / "tables" / "categories.csv", cats)
    man = json.loads((new / "manifest.json").read_text(encoding="utf-8"))
    man["counts"]["studies"] = len(st)
    (new / "manifest.json").write_text(json.dumps(man))
    return new


def test_registry_diff(tmp_path):
    _registry(tmp_path)
    _second_snapshot(tmp_path)
    d = monitor.registry_diff(root=tmp_path)                      # latest vs previous
    assert (d["old"], d["new"]) == ("2026-01-01", "2026-02-01")
    assert d["studies"]["added"] == 1 and d["studies"]["removed"] == 1
    assert [a["vct_code"] for a in d["added"]] == [NEW_OSA] and d["added"][0]["species"] == ["Canine"]
    ev = {(c["vct_code"], c["event"]) for c in d["changes"]}
    assert (OSA_TEXT, "content") in ev and (OSA_STATUS, "status") in ev and (OSA_STATUS, "results") in ev
    assert {"from": "RECRUITING", "to": "COMPLETED", "studies": 1} in d["status_transitions"]
    assert d["results_posted"] == [OSA_STATUS]
    assert (tmp_path / "diffs" / "2026-01-01__2026-02-01" / "changes.csv").exists()
    with pytest.raises(ValueError):
        monitor.registry_diff("2026-02-01", "2026-01-01", root=tmp_path)


def test_registry_diff_report(tmp_path):
    from vct_sciento.report import diffreport

    _registry(tmp_path)
    _second_snapshot(tmp_path)
    d = monitor.registry_diff(root=tmp_path)
    files = diffreport.build_registry(d, tmp_path / "rep", "en", ["html", "docx"])
    html = Path(files["html"]).read_text(encoding="utf-8")
    assert "went from 60 to 60" not in html and "kept 60 studies" in html
    assert "Osteosarcoma vaccine trial" in html and "Recruiting" in html


def test_topic_update_carries_screening(tmp_path):
    out = _registry(tmp_path)
    old = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    assert OSA_GONE in old["final"]["vct_codes"] and old["final"]["n"] == 20
    sheet = out / "revisao.csv"                                    # the agent excluded one study, a human another
    rows = sel._read_sheet(sheet)
    for r in rows:
        if r["vct_code"] == OSA_TEXT:
            r["decisao_agente"], r["justificativa_agente"] = "excluir", "teste"
        if r["vct_code"] == "VCT23000006":
            r["decisao_manual"], r["observacao"] = "excluir", "teste humano"
    sel._write_sheet(sheet, rows)
    sel.apply_review(out)
    assert json.loads((out / "selection.json").read_text(encoding="utf-8"))["final"]["n"] == 18
    _second_snapshot(tmp_path)
    td = monitor.topic_update(out, root=tmp_path, formats=["html"], out=tmp_path / "sel2", language="en")
    assert td["carried"] == 2 and td["recheck"] == [OSA_TEXT]
    assert td["entered"] == [NEW_OSA] and td["left"] == [OSA_GONE] and td["left_registry"] == [OSA_GONE]
    assert td["n"] == {"old": 18, "new": 18}
    assert td["results_posted"] == [OSA_STATUS]
    new_sheet = {r["vct_code"]: r for r in sel._read_sheet(tmp_path / "sel2" / "revisao.csv")}
    assert new_sheet["VCT23000006"]["decisao_manual"] == "excluir"
    assert td["headline"]["old"]["n"] == 18 and td["headline"]["new"]["n"] == 18
    html = Path(td["diff_report"]["html"]).read_text(encoding="utf-8")
    assert "Topic update" in html and NEW_OSA in html and "re-check" in html
    assert td["report"]["files"]["html"].endswith("report.html")
    with pytest.raises(ValueError, match="not newer"):
        monitor.topic_update(tmp_path / "sel2", "2026-02-01", root=tmp_path)


def test_update_routine_without_harvest(tmp_path, monkeypatch):
    out = _registry(tmp_path)
    _second_snapshot(tmp_path)
    monkeypatch.setattr(snapshot, "data_dir", lambda: tmp_path)
    res = monitor.update([out], root=tmp_path, harvest=False, formats=["html"])
    assert res["registry"]["studies"]["added"] == 1 and res["registry"]["report"]["html"]
    assert res["topics"][0]["entered"] == [NEW_OSA]
    again = monitor.update([res["topics"][0]["new_selection"]], root=tmp_path, harvest=False, formats=["html"])
    assert "skipped" in again["topics"][0]


def test_cli_diff(tmp_path, capsys):
    _registry(tmp_path)
    _second_snapshot(tmp_path)
    assert cli.main(["monitor", "diff", "--data-dir", str(tmp_path), "--formats", "html"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["studies"]["added"] == 1 and out["report"]["html"].endswith("registry_changes.html")
