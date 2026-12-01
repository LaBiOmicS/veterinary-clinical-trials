"""Phase 5: networks, VOS layout, Leiden and thematic analyses, validated against analytic reference cases."""

import math

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("igraph")
pytest.importorskip("scipy")

from vct_sciento.analysis import networks as N
from vct_sciento.analysis import thematic as T


def _dist(X):
    return np.linalg.norm(X[:, None] - X[None], axis=-1)


# --------------------------------------------------------------------------- counting and normalization
def test_full_and_fractional_counting():
    sets = {"s1": {"a", "b", "c"}, "s2": {"a", "b"}}
    occ, full = N.cooccurrence(sets, "full")
    assert occ == {"a": 2, "b": 2, "c": 1}
    assert full == {("a", "b"): 2.0, ("a", "c"): 1.0, ("b", "c"): 1.0}
    _, frac = N.cooccurrence(sets, "fractional")       # 1/(n-1) per link: s1 gives 0.5, s2 gives 1
    assert frac == {("a", "b"): 1.5, ("a", "c"): 0.5, ("b", "c"): 0.5}
    _, bip = N.cooccurrence({"s": {"F:x", "F:y", "I:z"}}, "full", lambda a, b: a[:2] != b[:2])
    assert set(bip) == {("F:x", "I:z"), ("F:y", "I:z")}


def test_association_strength_formula():
    edges = [(0, 1, 2.0), (1, 2, 1.0)]                # k = [2, 3, 1], m = 3
    s = N.association_strength(3, edges)
    assert s == pytest.approx([2 * 3 * 2 / (2 * 3), 2 * 3 * 1 / (3 * 1)])


# --------------------------------------------------------------------------- VOS layout: analytic optima
def test_vos_two_nodes():
    X, _ = N.vos_layout_raw(2, [(0, 1, 2.0)], seed=1, starts=3)
    assert _dist(X)[0, 1] == pytest.approx(1 / (2 * 2.0), abs=1e-5)     # argmin s d^2 - d = 1/(2s)


def test_vos_equilateral_triangle():
    X, _ = N.vos_layout_raw(3, [(0, 1, 1.0), (1, 2, 1.0), (0, 2, 1.0)], seed=1, starts=3)
    assert _dist(X)[np.triu_indices(3, 1)] == pytest.approx([0.5] * 3, abs=1e-5)


def test_vos_ring_is_regular_hexagon():
    # regular hexagon with side a: V = 6a^2 - a(12 + 6*sqrt(3)) -> a = 1 + sqrt(3)/2
    n = 6
    X, v = N.vos_layout_raw(n, [(i, (i + 1) % n, 1.0) for i in range(n)], seed=1, starts=10)
    D = _dist(X)
    a = 1 + math.sqrt(3) / 2
    assert [D[i, (i + 1) % n] for i in range(n)] == pytest.approx([a] * n, abs=1e-4)
    assert np.linalg.norm(X - X.mean(0), axis=1) == pytest.approx([a] * n, abs=1e-4)
    assert v == pytest.approx(6 * a * a - a * (12 + 6 * math.sqrt(3)), abs=1e-6)


def test_vos_optimum_beats_perturbations():
    rng = np.random.default_rng(0)
    edges = [(i, j, float(rng.uniform(0.2, 2))) for i in range(8) for j in range(i + 1, 8) if rng.random() < 0.5]
    S_ = np.zeros((8, 8))
    for i, j, s in edges:
        S_[i, j] = S_[j, i] = s
    X, v = N.vos_layout_raw(8, edges, seed=3, starts=10)
    assert N.vos_stress(X, S_) == pytest.approx(v, abs=1e-8)
    assert all(N.vos_stress(X + rng.normal(0, 0.05, X.shape), S_) > v for _ in range(50))


def test_layout_normalization():
    X = N.normalize_layout(np.array([[0.0, 0.0], [4.0, 0.0], [0.0, 1.0], [5.0, 2.0]]), anchor=0)
    assert X.mean(0) == pytest.approx([0, 0], abs=1e-12)
    assert _dist(X)[np.triu_indices(4, 1)].mean() == pytest.approx(1.0)
    assert X[:, 0].var() >= X[:, 1].var()            # main axis horizontal
    assert X[0, 0] >= 0 and X[0, 1] >= 0              # reflection convention


def test_vos_deterministic():
    edges = [(0, 1, 1.0), (1, 2, 2.0), (2, 3, 1.0), (3, 0, 0.5), (0, 2, 0.3)]
    assert np.array_equal(N.vos_layout_raw(4, edges, 7, 5)[0], N.vos_layout_raw(4, edges, 7, 5)[0])


# --------------------------------------------------------------------------- clustering
def _two_cliques():
    E = [(i, j, 1.0) for a in (0, 5) for i in range(a, a + 5) for j in range(i + 1, a + 5)] + [(4, 5, 1.0)]
    return E, N.association_strength(10, E)


def test_leiden_recovers_two_cliques_and_quality():
    E, s = _two_cliques()
    memb, q = N.leiden(10, E, s, 1.0, seed=1)
    assert memb == [1] * 5 + [2] * 5
    inside = sum(w for (i, j, _), w in zip(E, s, strict=True) if memb[i] == memb[j])
    assert q == pytest.approx(inside - 1.0 * 2 * 10)  # VOSviewer quality: sum(s_ij) - resolution * pairs
    assert N.cpm_quality(10, E, s, [1] * 10, 1.0) < q
    sens = N.sensitivity(10, E, s, memb, 1.0, 1, 5)
    assert sens["stable"] and sens["ari_mean"] == 1.0


def test_ari_reference_values():
    assert N.ari([0, 0, 1, 1], [5, 5, 7, 7]) == 1.0
    assert N.ari([0, 0, 1, 1], [0, 1, 0, 1]) == pytest.approx(-0.5)
    assert N.ari([1, 1, 1], [1, 1, 1]) == 1.0


def test_build_small_network_is_omitted():
    sets = {"a": {"x", "y"}, "b": {"y", "z"}}
    r = N.build("t", sets, labels={}, counting="full", min_occ=1, params=dict(N.DEFAULTS), seed=1,
                study_year={}, study_industry={})
    assert "omitted" in r and r["items_meeting_threshold"] == 3


def test_build_network_outputs():
    sets = {f"s{i}": ({"a", "b", "c"} if i < 6 else {"d", "e", "f"}) | ({"c", "d"} if i == 0 else set())
            for i in range(12)}
    p = {**N.DEFAULTS, "seed": 1}
    r = N.build("t", sets, labels={}, counting="full", min_occ=1, params=p, seed=1,
                study_year={f"s{i}": 2015 + i for i in range(12)}, study_industry={"s0": True})
    assert r["nodes_in_map"] == 6 and r["clustering"]["clusters"] == 2
    by = {nd["id"]: nd for nd in r["nodes"]}
    assert by["a"]["cluster"] == by["b"]["cluster"] != by["e"]["cluster"]
    assert by["a"]["mean_start_year"] == pytest.approx(sum(range(2015, 2021)) / 6, abs=1e-4)
    assert by["a"]["industry_share"] == pytest.approx(1 / 6, abs=1e-4)
    assert sum(c["size"] for c in r["clusters"]) == 6


# --------------------------------------------------------------------------- thematic
def test_thematic_map_centrality_density():
    sets = {"1": {"a", "b"}, "2": {"a", "b"}, "3": {"b", "c"}, "4": {"c", "d"}, "5": {"e", "f"}, "6": {"d", "e"}}
    net = {"nodes": [{"id": i, "cluster": k} for i, k in
                     (("a", 1), ("b", 1), ("c", 2), ("d", 2), ("e", 3), ("f", 3))]}
    m = T.theme_map(sets, net)
    th = {t["theme"]: t for t in m["themes"]}
    # occ: a2 b3 c2 d2 e2 f1; e_ab = 4/6, e_bc = 1/6, e_cd = 1/4, e_de = 1/4, e_ef = 1/2
    assert th[1]["density"] == pytest.approx(100 * (4 / 6) / 2, abs=1e-4)
    assert th[1]["centrality"] == pytest.approx(10 * (1 / 6), abs=1e-4)
    assert th[2]["centrality"] == pytest.approx(10 * (1 / 6 + 1 / 4), abs=1e-4)
    assert th[3]["density"] == pytest.approx(100 * 0.5 / 2, abs=1e-4)
    assert {t["quadrant"] for t in m["themes"]} <= {"motor", "niche", "basic", "emerging_or_declining"}
    assert "omitted" in T.theme_map(sets, {"nodes": net["nodes"][:4]})      # only 2 themes


def test_mca_total_inertia_and_kmeans():
    rng = np.random.default_rng(0)
    B = (rng.random((40, 6)) < 0.4).astype(int)
    B[:, 0] = B[:, 1]                                   # two perfectly associated terms
    m = T.mca(B)
    assert m["coords"].shape == (6, 2)
    assert m["coords"][0] == pytest.approx(m["coords"][1])
    assert sum(m["inertia_raw"]) <= 1.0
    X = np.vstack([rng.normal(0, 0.1, (10, 2)), rng.normal(5, 0.1, (10, 2))])
    lab, _ = T.kmeans(X, 2, seed=1)
    assert len(set(lab[:10])) == 1 and lab[0] != lab[10]
    assert T.silhouette(X, lab) > 0.9


def test_three_field_counts():
    class DS:
        topic = ("a", "b", "c")
    f = {"a": (["F1"], ["I1"], ["S1"]), "b": (["F1", "F2"], ["I1"], ["S2"]), "c": ([], ["I2"], ["S1"])}
    r = T.three_field(DS, [("f", lambda c: f[c][0]), ("i", lambda c: f[c][1]), ("s", lambda c: f[c][2])])
    links = {(x["from"], x["to"]): x["studies"] for x in r["links"]}
    assert links[("F1", "I1")] == 2 and links[("F2", "I1")] == 1 and links[("I1", "S1")] == 1
    assert r["studies_with_value"] == {"f": 2, "i": 3, "s": 3}
