import json
import random

from vct_mcp import snapshot
from vct_sciento import analysis as A
from vct_sciento import select as sel
from vct_sciento.analysis import stats as S


def test_stats_reference_values():
    assert abs(S.fisher_exact(3, 1, 1, 3) - 0.485714) < 1e-6   # scipy.stats.fisher_exact
    assert S.wilson(5, 10) == [0.2366, 0.7634]
    assert S.quantiles([1, 2, 3, 4])["median"] == 2.5
    mk = S.mann_kendall([1, 2, 3, 4, 5, 6, 7, 8])
    assert mk["trend"] == "increasing" and mk["sen_slope"] == 1.0
    c = S.concentration([10, 0, 0])
    assert c["entities"] == 1 and c["hhi"] == 1.0
    assert S.concentration([5, 5, 5, 5])["gini"] == 0.0
    assert S.bh([0.01, 0.04, None, 0.03]) == [0.03, 0.04, None, 0.04]
    assert S.lotka([1] * 10)["exponent"] is None


def test_periods_rule():
    ys = [2015] * 12 + [2018] * 12 + [2022] * 12
    assert S.periods(ys) == [[2015, 2017], [2018, 2021], [2022, 2022]]
    assert S.periods([2020] * 5) == [[2020, 2020]]
    assert S.periods(list(range(2010, 2025)), min_per_period=10) == [[2010, 2024]]


def _registry(tmp_path, n=60):
    """A synthetic complete snapshot + normalized dir + screened selection."""
    import csv

    rnd = random.Random(1)
    sdir = tmp_path / "snapshots" / "2026-01-01"
    t = sdir / "tables"
    t.mkdir(parents=True)
    studies, cats, sites, invs, outcomes, kws, ft = [], [], [], [], [], [], []
    for i in range(n):
        code = f"VCT{17 + i % 8:02d}{i:06d}"
        osa = i % 3 == 0
        y = 2017 + i % 8
        studies.append({"vct_code": code, "title": ("Osteosarcoma trial" if osa else "Other trial") + f" {i}",
                        "url": f"https://x/{code}", "status": "RECRUITING" if i % 5 == 0 else "COMPLETED",
                        "start_year": str(y), "duration_days": str(300 + i), "legacy_ahsd": "false",
                        "institution_domain": "colostate.edu" if i % 2 else "ncsu.edu",
                        "generic_email_domain": "false", "diagnosis": "Osteosarcoma" if osa else "Other",
                        "funding_sources": "Morris Animal Foundation" if i % 4 == 0 else "",
                        "randomized": "true" if i % 3 == 1 else "false", "investigator_blinded": "false",
                        "owner_blinded": "false", "has_results": "false", "results_text": "",
                        "enrollment_finished": "true", "inclusion_criteria": "dogs with disease"})
        cats.append({"vct_code": code, "field": "species", "label": "Canine"})
        cats.append({"vct_code": code, "field": "primaryField", "label": "Oncology" if osa else "Cardiology"})
        sites.append({"vct_code": code, "site_index": "0", "facility": "Colorado State University", "state": "CO",
                      "country": "US"})
        if rnd.random() < 0.4:
            sites.append({"vct_code": code, "site_index": "1", "facility": "Cornell University", "state": "NY",
                          "country": "US"})
        invs.append({"vct_code": code, "investigator_index": "0", "name": f"Investigator {i % 7}"})
        outcomes.append({"vct_code": code, "kind": "primary", "outcome_index": "0", "name": "Survival time"})
        kws.append({"vct_code": code, "keyword": "Dogs"})
        ft.append({"vct_code": code, "funding_type": "company" if i % 2 else "foundation"})
    for name, rows in (("studies", studies), ("categories", cats), ("sites", sites), ("investigators", invs),
                       ("outcomes", outcomes), ("keywords", kws), ("funding_types", ft)):
        with (t / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=snapshot.TABLES[name], extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    (sdir / "manifest.json").write_text(json.dumps({
        "complete": True, "counts": {"studies": n}, "vocabulary": {"species": ["Canine"]},
        "files": {"tables/studies.csv": {"sha256": snapshot._sha256(t / "studies.csv")}}}))
    res = sel.select({"topic": "osteossarcoma", "terms": ["osteosarcoma"]}, root=tmp_path)
    return sel.write(res, tmp_path / "selection")


def test_analyze_end_to_end_and_deterministic(tmp_path):
    out = _registry(tmp_path)
    r1 = A.analyze(out, root=tmp_path)
    r2 = A.analyze(out, root=tmp_path)
    assert r1["results_sha256"] == r2["results_sha256"]
    b = r1["blocks"]
    assert b["production"]["n_topic"] == 20 and b["production"]["n_registry"] == 60
    sp = b["profile"]["primaryField"]["rows"]
    onc = next(r for r in sp if r["label"] == "Oncology")
    assert onc["topic_pct"] == 1.0 and onc["baseline_pct"] == 0.0 and onc["q_bh"] < 0.001
    assert onc["diff_pp_ci95"][0] > 50 and onc["diff_pp_ci95"][1] == 100.0
    assert "hodges_lehmann" in b["production"]["planned_duration_days"]
    assert b["institutions"]["lead_ranking"][0]["name"] in ("Colorado State University",
                                                            "North Carolina State University")
    assert b["funding"]["top_funders"][0]["name"] == "Morris Animal Foundation"
    assert b["investigators"]["lotka"]["exponent"] is None          # 7 investigators: too few, reported as such
    p = __import__("pathlib").Path(r1["path"])
    for f in ("results.json", "tables/comparisons.csv", "tables/production_by_year.csv", "estudos_incluidos.csv"):
        assert (p / f).exists(), f
    assert "Osteosarcoma trial" in (p / "estudos_incluidos.csv").read_text(encoding="utf-8")


def test_analyze_refuses_changed_snapshot(tmp_path):
    out = _registry(tmp_path)
    m = tmp_path / "snapshots" / "2026-01-01" / "manifest.json"
    man = json.loads(m.read_text(encoding="utf-8"))
    man["files"]["tables/studies.csv"]["sha256"] = "x"
    m.write_text(json.dumps(man))
    try:
        A.analyze(out, root=tmp_path)
    except ValueError as e:
        assert "changed" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_networks_and_thematic_end_to_end(tmp_path):
    import pytest

    pytest.importorskip("igraph")
    out = _registry(tmp_path, n=120)                    # 40 topic studies: networks are computed
    r = A.analyze(out, root=tmp_path)
    net, th = r["blocks"]["networks"], r["blocks"]["thematic"]
    assert r["parameters"]["networks"]["term_min_occurrences"] == 2
    col = net["collaboration"]                           # only 3 institutions in the synthetic registry
    assert col["counting"] == "fractional" and "rede pequena demais" in col["omitted"]
    assert "omitted" in net["terms"]                     # one keyword per study: no co-occurrence
    assert "funding" in th["three_field"] and th["three_field"]["funding"]["links"]
    p = __import__("pathlib").Path(r["path"])
    assert (p / "tables" / "three_field_funding.csv").exists()
    r2 = A.analyze(out, root=tmp_path, params={"resolution": 2.0})
    assert r2["parameters"]["networks"]["resolution"] == 2.0 and r2["path"] != r["path"]
    with pytest.raises(ValueError, match="unknown network parameters"):
        A.analyze(out, root=tmp_path, params={"bogus": 1})


def test_small_topic_omits_networks(tmp_path):
    out = _registry(tmp_path, n=30)                     # 10 topic studies
    r = A.analyze(out, root=tmp_path)
    assert "omitted" in r["blocks"]["networks"]
    assert all("omitted" in r["blocks"]["thematic"][k]
               for k in ("thematic_map", "evolution", "trend_topics", "conceptual_structure"))
    assert any(w["code"] in ("networks_omitted", "sciento_extra_missing") for w in r["warnings"])


def test_missing_extra_is_reported(tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "vct_sciento.analysis.networks", None)
    monkeypatch.delattr(A, "networks", raising=False)
    out = _registry(tmp_path)
    r = A.analyze(out, root=tmp_path)
    assert "omitted" in r["blocks"]["networks"]
    assert r["warnings"][-1]["code"] == "sciento_extra_missing" or any(
        w["code"] == "sciento_extra_missing" for w in r["warnings"])


def test_effect_size_intervals():
    # Newcombe hybrid score CI: reference values from statsmodels confint_proportions_2indep(method="newcomb")
    ref = {(41, 107, 210, 752): [0.0113, 0.2035], (5, 10, 3, 20): [0.0129, 0.6309],
           (0, 18, 40, 841): [-0.0641, 0.1288], (18, 18, 700, 841): [-0.0098, 0.1944], (1, 1, 0, 5): [0.0954, 1.0]}
    for args, ci in ref.items():
        assert S.newcombe_diff(*args) == ci, args
    assert S.newcombe_diff(1, 0, 1, 5) is None
    hl = S.hodges_lehmann([5, 6, 7, 8, 9], [1, 2, 3, 4, 5])
    assert hl["estimate"] == 4.0 and hl["ci95"][0] <= 4.0 <= hl["ci95"][1]


def test_effect_size_interval_coverage():
    """Simulated coverage of the Hodges-Lehmann and Sen-slope 95% intervals (1000 replicates each)."""
    r = random.Random(1)
    hit = 0
    for _ in range(1000):
        x = [r.expovariate(1) + 0.7 for _ in range(20)]
        y = [r.expovariate(1) for _ in range(35)]
        lo, hi = S.hodges_lehmann(x, y)["ci95"]
        hit += lo <= 0.7 <= hi
    assert 0.93 <= hit / 1000 <= 0.97
    hit = 0
    for _ in range(1000):
        lo, hi = S.mann_kendall([3 + 0.5 * i + r.gauss(0, 1.5) for i in range(12)])["sen_ci95"]
        hit += lo <= 0.5 <= hi
    assert 0.93 <= hit / 1000 <= 0.98
