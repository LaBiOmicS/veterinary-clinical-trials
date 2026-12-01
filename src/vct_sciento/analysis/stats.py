"""Small, dependency-free statistics used by the descriptive analyses (deterministic, documented)."""

from __future__ import annotations

import math
from collections.abc import Sequence

Z95 = 1.959963984540054


def omit(code: str, text: str, **params: object) -> dict[str, object]:
    """An omitted analysis: Portuguese text for tools plus a code and parameters the report translates."""
    return {"omitted": text, "omitted_code": code, "omitted_params": params}


def r4(x: float | None) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(x, 4)


def _wilson_raw(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def wilson(k: int, n: int, z: float = Z95) -> list[float] | None:
    """Wilson score interval for a proportion."""
    if n == 0:
        return None
    lo, hi = _wilson_raw(k, n, z)
    return [r4(lo), r4(hi)]


def newcombe_diff(k1: int, n1: int, k2: int, n2: int, z: float = Z95) -> list[float] | None:
    """95% CI of p1 - p2 by Newcombe's hybrid score method (Newcombe 1998, method 10), from Wilson limits."""
    if n1 == 0 or n2 == 0:
        return None
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = _wilson_raw(k1, n1, z)
    l2, u2 = _wilson_raw(k2, n2, z)
    d = p1 - p2
    return [r4(d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)), r4(d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2))]


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact test for [[a, b], [c, d]] (sum of tables as or less probable)."""
    r1, c1, n = a + b, a + c, a + b + c + d
    lo, hi = max(0, c1 - (n - r1)), min(r1, c1)
    denom = math.comb(n, c1)

    def prob(x: int) -> float:
        return math.comb(r1, x) * math.comb(n - r1, c1 - x) / denom

    p0 = prob(a)
    return min(1.0, sum(p for x in range(lo, hi + 1) if (p := prob(x)) <= p0 * (1 + 1e-9)))


def bh(pvalues: Sequence[float | None]) -> list[float | None]:
    """Benjamini-Hochberg adjusted p-values (None kept)."""
    idx = [i for i, p in enumerate(pvalues) if p is not None]
    m = len(idx)
    out: list[float | None] = [None] * len(pvalues)
    prev = 1.0
    for rank, i in reversed(list(enumerate(sorted(idx, key=lambda i: pvalues[i]), 1))):  # type: ignore[arg-type]
        prev = min(prev, pvalues[i] * m / rank)  # type: ignore[operator]
        out[i] = r4(prev)
    return out


def quantiles(values: Sequence[float]) -> dict[str, float | None]:
    v = sorted(values)
    if not v:
        return {"n": 0, "median": None, "q1": None, "q3": None, "min": None, "max": None, "mean": None}

    def q(p: float) -> float:  # linear interpolation (type 7)
        h = (len(v) - 1) * p
        lo = math.floor(h)
        return v[lo] + (h - lo) * (v[min(lo + 1, len(v) - 1)] - v[lo])

    return {"n": len(v), "median": r4(q(0.5)), "q1": r4(q(0.25)), "q3": r4(q(0.75)), "min": v[0], "max": v[-1],
            "mean": r4(sum(v) / len(v))}


def _norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def mann_whitney(x: Sequence[float], y: Sequence[float]) -> dict[str, float | None]:
    """Two-sided Mann-Whitney U with tie-corrected normal approximation; effect = rank-biserial r."""
    n1, n2 = len(x), len(y)
    if n1 < 3 or n2 < 3:
        return {"U": None, "p": None, "rank_biserial": None}
    allv = sorted([(v, 0) for v in x] + [(v, 1) for v in y])
    ranks, i, ties = [0.0] * len(allv), 0, 0.0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        for k in range(i, j + 1):
            ranks[k] = (i + j) / 2 + 1
        t = j - i + 1
        ties += t ** 3 - t
        i = j + 1
    r1 = sum(r for r, (_, g) in zip(ranks, allv, strict=True) if g == 0)
    u1 = r1 - n1 * (n1 + 1) / 2
    n = n1 + n2
    sigma = math.sqrt(n1 * n2 / 12 * ((n + 1) - ties / (n * (n - 1))))
    z = (abs(u1 - n1 * n2 / 2) - 0.5) / sigma if sigma else 0.0
    return {"U": r4(u1), "p": r4(min(1.0, 2 * _norm_sf(z))), "rank_biserial": r4(2 * u1 / (n1 * n2) - 1)}


def hodges_lehmann(x: Sequence[float], y: Sequence[float], z: float = Z95) -> dict[str, float | None]:
    """Hodges-Lehmann shift (median of all x_i - y_j) with the distribution-free CI that inverts the
    Mann-Whitney test (order statistics of the differences; normal approximation, Hollander & Wolfe)."""
    n1, n2 = len(x), len(y)
    if n1 < 3 or n2 < 3:
        return {"estimate": None, "ci95": None}
    d = sorted(a - b for a in x for b in y)
    m = len(d)
    est = d[m // 2] if m % 2 else (d[m // 2 - 1] + d[m // 2]) / 2
    k = math.floor(m / 2 - z * math.sqrt(n1 * n2 * (n1 + n2 + 1) / 12))
    if k < 1:
        return {"estimate": r4(est), "ci95": None}
    return {"estimate": r4(est), "ci95": [r4(d[k - 1]), r4(d[m - k])]}


def mann_kendall(series: Sequence[float]) -> dict[str, float | None]:
    """Mann-Kendall trend test (normal approximation with tie correction) and Sen's slope."""
    n = len(series)
    if n < 4:
        return {"n": n, "S": None, "tau": None, "p": None, "sen_slope": None, "trend": "insufficient"}
    s = sum((series[j] > series[i]) - (series[j] < series[i]) for i in range(n) for j in range(i + 1, n))
    groups: dict[float, int] = {}
    for v in series:
        groups[v] = groups.get(v, 0) + 1
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in groups.values())) / 18
    z = 0.0 if s == 0 or var <= 0 else (s - math.copysign(1, s)) / math.sqrt(var)
    p = 2 * _norm_sf(abs(z))
    slopes = sorted((series[j] - series[i]) / (j - i) for i in range(n) for j in range(i + 1, n))
    m = len(slopes)
    sen = slopes[m // 2] if m % 2 else (slopes[m // 2 - 1] + slopes[m // 2]) / 2
    trend = "increasing" if p < 0.05 and s > 0 else "decreasing" if p < 0.05 and s < 0 else "no trend"
    # CI of Sen's slope (Gilbert 1987): ranks (m - C)/2 and (m + C)/2 + 1 of the ordered slopes, C = z sqrt(var)
    c = Z95 * math.sqrt(var) if var > 0 else 0.0
    lo_r, hi_r = round((m - c) / 2), round((m + c) / 2) + 1
    ci = [r4(slopes[lo_r - 1]), r4(slopes[hi_r - 1])] if lo_r >= 1 and hi_r <= m else None
    return {"n": n, "S": s, "tau": r4(s / (n * (n - 1) / 2)), "p": r4(p), "sen_slope": r4(sen), "sen_ci95": ci,
            "trend": trend}


def concentration(counts: Sequence[int]) -> dict[str, float | None]:
    """Gini, Herfindahl-Hirschman index (0-1), top-5 share and Lorenz curve points."""
    v = sorted(c for c in counts if c > 0)
    n, total = len(v), sum(v)
    if not n:
        return {"entities": 0, "gini": None, "hhi": None, "top5_share": None, "lorenz": []}
    gini = sum((2 * i - n - 1) * x for i, x in enumerate(v, 1)) / (n * total) if n > 1 else 0.0
    hhi = sum((x / total) ** 2 for x in v)
    cum, lorenz = 0, [[0.0, 0.0]]
    for i, x in enumerate(v, 1):
        cum += x
        lorenz.append([r4(i / n), r4(cum / total)])
    return {"entities": n, "gini": r4(gini), "hhi": r4(hhi), "top5_share": r4(sum(v[-5:]) / total),
            "lorenz": lorenz}


def lotka(productivity: Sequence[int]) -> dict[str, object]:
    """Lotka's law: authors with x studies ∝ 1/x^n. Least-squares fit on log-log; KS distance to the fit."""
    freq: dict[int, int] = {}
    for x in productivity:
        if x > 0:
            freq[x] = freq.get(x, 0) + 1
    dist = [{"studies": k, "authors": freq[k]} for k in sorted(freq)]
    out: dict[str, object] = {"authors": sum(freq.values()), "distribution": dist}
    if len(freq) < 3 or sum(freq.values()) < 30:
        out.update(exponent=None, c=None, ks=None, fit="insufficient (need ≥30 authors and ≥3 productivity levels)")
        return out
    xs = [math.log(k) for k in sorted(freq)]
    ys = [math.log(freq[k]) for k in sorted(freq)]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sum((x - mx) ** 2 for x in xs)
    expo = -b
    kmax = max(freq)
    c = 1 / sum(1 / k ** expo for k in range(1, kmax + 1))
    total = sum(freq.values())
    obs = exp = ks = 0.0
    for k in range(1, kmax + 1):
        obs += freq.get(k, 0) / total
        exp += c / k ** expo
        ks = max(ks, abs(obs - exp))
    out.update(exponent=r4(expo), c=r4(c), ks=r4(ks), fit="least squares on log-log (classic Lotka n≈2)")
    return out


def periods(years: Sequence[int], min_per_period: int = 10, max_periods: int = 3) -> list[list[int]]:
    """Contiguous year ranges with at least `min_per_period` studies each (as many as possible, up to max)."""
    ys = sorted(y for y in years if y)
    if not ys:
        return []
    k = min(max_periods, len(ys) // min_per_period)
    if k <= 1:
        return [[ys[0], ys[-1]]]
    cuts, out, start = [], [], ys[0]
    for i in range(1, k):
        cuts.append(ys[round(i * len(ys) / k)])
    for cut in cuts:
        if cut > start:
            out.append([start, cut - 1])
            start = cut
    out.append([start, ys[-1]])
    merged: list[list[int]] = []
    for lo, hi in out:      # enforce the minimum size by merging small periods into the previous one
        n = sum(1 for y in ys if lo <= y <= hi)
        if merged and n < min_per_period:
            merged[-1][1] = hi
        else:
            merged.append([lo, hi])
    if len(merged) > 1 and sum(1 for y in ys if merged[0][0] <= y <= merged[0][1]) < min_per_period:
        merged[1][0] = merged[0][0]
        merged.pop(0)
    return merged
