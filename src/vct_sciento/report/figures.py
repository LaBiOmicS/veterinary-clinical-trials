"""Report figures (matplotlib): PNG at 300 dpi for DOCX and SVG (vector) for HTML/PDF and the article.

Colors follow the data-viz method: categorical identity in a fixed slot order (validated palette), a single-hue
sequential ramp for magnitude (mean start year), gray for "other"; text in text inks; thin marks; one y-scale
per chart; direct labels on the main items so identity never depends on color alone.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MPath

from . import i18n as L

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER = "#a8a8a8"
TEXT, TEXT2, GRID, EDGE = "#191919", "#666666", "#e6e6e6", "#c9c9c9"
SEQ = LinearSegmentedColormap.from_list("seq", ["#b6d5f8", "#6aabf1", "#257de0", "#1757ac", "#0e3d7e"])

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": EDGE, "axes.labelcolor": TEXT,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "axes.titlesize": 9,
    "axes.titleweight": "bold", "legend.frameon": False, "legend.fontsize": 7, "svg.hashsalt": "vct",
    "svg.fonttype": "none", "figure.dpi": 100,
})


def color(slot: int) -> str:
    """Categorical color of a 1-based slot (cluster/theme number); beyond 8 → gray."""
    return SERIES[slot - 1] if 1 <= slot <= len(SERIES) else OTHER


def short(s: str, n: int = 32) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def save(fig: plt.Figure, out: Path, name: str) -> dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    png, svg = out / f"{name}.png", out / f"{name}.svg"
    fig.savefig(png, dpi=300, bbox_inches="tight", facecolor="white", metadata={"Software": None})
    fig.savefig(svg, bbox_inches="tight", facecolor="white", metadata={"Date": None, "Creator": None})
    plt.close(fig)
    return {"png": str(png), "svg": str(svg)}


def _grid(ax: plt.Axes, axis: str = "y") -> None:
    ax.grid(axis=axis, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


OFFSETS = ((5, 2, "left", "bottom"), (-5, 2, "right", "bottom"), (5, -3, "left", "top"), (-5, -3, "right", "top"),
           (0, 7, "center", "bottom"), (0, -7, "center", "top"))


def _labels_no_overlap(ax: plt.Axes, items: list[tuple[float, float, str]], fontsize: float = 6.5,
                       force: bool = False, gap: float = 0.0) -> None:
    """Place labels in priority order, trying six positions around each point; a label that fits nowhere is
    dropped (or, with `force`, kept at its first position). Call it last: layout changes move the labels."""
    fig = ax.figure
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    placed = []
    for x, y, text in items:
        chosen = None
        for dx, dy, ha, va in OFFSETS:
            t = ax.annotate(text, (x, y), xytext=(dx + (gap if dx > 0 else -gap if dx < 0 else 0), dy),
                            textcoords="offset points", fontsize=fontsize, color=TEXT, ha=ha, va=va)
            bb = t.get_window_extent(r).expanded(1.04, 1.12)
            if not any(bb.overlaps(p) for p in placed):
                chosen = bb
                break
            t.remove()
        if chosen is None and force:
            dx, dy, ha, va = OFFSETS[0]
            t = ax.annotate(text, (x, y), xytext=(dx + gap, dy), textcoords="offset points", fontsize=fontsize,
                            color=TEXT, ha=ha, va=va)
            chosen = t.get_window_extent(r)
        if chosen is not None:
            placed.append(chosen)


# --------------------------------------------------------------------------- production
def production(rows: list[dict[str, Any]], lang: str, out: Path) -> dict[str, str]:
    from matplotlib.ticker import MaxNLocator

    first = min((r["year"] for r in rows if r["registry"]), default=None)
    rows = [r for r in rows if first is not None and r["year"] >= first]
    ys = [r["year"] for r in rows]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.3, 3.6), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
    cols = [SERIES[0] if not r["incomplete_year"] else "#9dc8f7" for r in rows]
    a1.bar(ys, [r["topic"] for r in rows], color=cols, width=0.72, edgecolor="white", linewidth=0.8)
    for r in rows:
        if r["incomplete_year"]:
            a1.annotate(L.ui(lang, "incomplete"), (r["year"], r["topic"]), xytext=(0, 3), textcoords="offset points",
                        ha="center", fontsize=6.5, color=TEXT2)
    a1.set_ylabel(L.ui(lang, "studies_per_year"))
    a1.yaxis.set_major_locator(MaxNLocator(integer=True))
    _grid(a1)
    a2.plot(ys, [(r["topic_share"] or 0) * 100 for r in rows], color=SERIES[0], linewidth=1.5, marker="o",
            markersize=3)
    a2.set_ylabel(L.ui(lang, "registry_share"))
    a2.set_ylim(bottom=0)
    _grid(a2)
    a2.set_xticks(ys)
    a2.tick_params(axis="x", rotation=90)
    return save(fig, out, "fig_production")


# --------------------------------------------------------------------------- forest plot
def forest(items: list[tuple[str, float, float, float]], lang: str, out: Path) -> dict[str, str]:
    n = len(items)
    fig, ax = plt.subplots(figsize=(6.3, 0.26 * n + 0.8))
    yy = list(range(n))[::-1]
    for y, (_, d, lo, hi) in zip(yy, items, strict=True):
        ax.plot([lo, hi], [y, y], color=SERIES[0], linewidth=1.4, solid_capstyle="round")
        ax.plot([d], [y], marker="o", markersize=4.5, color=SERIES[0], markeredgecolor="white", markeredgewidth=0.8)
    ax.axvline(0, color=TEXT2, linewidth=0.8)
    ax.set_yticks(yy, [short(L.cap(i[0]), 48) for i in items])
    ax.set_xlabel(L.ui(lang, "fig_forest"))
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    _grid(ax, "x")
    return save(fig, out, "fig_comparisons")


# --------------------------------------------------------------------------- horizontal bars
def hbars(items: list[tuple[str, float, str]], xlabel: str, out: Path, name: str,
          legend: dict[str, str] | None = None) -> dict[str, str]:
    """items: (label, value, category); categories get fixed slots in the order of `legend`."""
    n = len(items)
    fig, ax = plt.subplots(figsize=(6.3, 0.24 * n + 0.7))
    yy = list(range(n))[::-1]
    slots = {k: i + 1 for i, k in enumerate(legend or {})}
    cols = [color(slots[c]) if c in slots else SERIES[0] if not legend else OTHER for _, _, c in items]
    ax.barh(yy, [v for _, v, _ in items], color=cols, height=0.7, edgecolor="white", linewidth=0.8)
    for y, (_, v, _) in zip(yy, items, strict=True):
        ax.annotate(f"{v:g}", (v, y), xytext=(3, 0), textcoords="offset points", va="center", fontsize=6.5,
                    color=TEXT2)
    ax.set_yticks(yy, [short(i[0], 52) for i in items])
    ax.set_xlabel(xlabel)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    _grid(ax, "x")
    if legend:
        used = {c for _, _, c in items}
        hs = [plt.Rectangle((0, 0), 1, 1, color=color(slots[k])) for k in legend if k in used]
        ax.legend(hs, [legend[k] for k in legend if k in used], loc="lower right")
    return save(fig, out, name)


# --------------------------------------------------------------------------- network map
def network(net: dict[str, Any], lang: str, out: Path, name: str, overlay: bool = False,
            max_labels: int = 30) -> dict[str, str]:
    nodes = net["nodes"]
    pos = {nd["id"]: (nd["x"], nd["y"]) for nd in nodes}
    occ_max = max(nd["occurrences"] for nd in nodes)
    xs_, ys_ = [nd["x"] for nd in nodes], [nd["y"] for nd in nodes]
    ratio = (max(ys_) - min(ys_) + 0.4) / (max(xs_) - min(xs_) + 0.4)
    fig, ax = plt.subplots(figsize=(6.6, min(6.6, max(3.2, 6.6 * ratio + (1.0 if not overlay else 0.2)))))
    wmax = max(e["association_strength"] for e in net["edges"])
    for e in sorted(net["edges"], key=lambda e: e["association_strength"]):
        (x0, y0), (x1, y1) = pos[e["source"]], pos[e["target"]]
        ax.plot([x0, x1], [y0, y1], color="#bdbdbd", linewidth=0.3 + 1.2 * e["association_strength"] / wmax,
                alpha=0.45, zorder=1)
    size = [18 + 260 * math.sqrt(nd["occurrences"] / occ_max) for nd in nodes]
    if overlay:
        years = [nd["mean_start_year"] for nd in nodes]
        sc = ax.scatter([nd["x"] for nd in nodes], [nd["y"] for nd in nodes], s=size, c=years, cmap=SEQ,
                        edgecolors="white", linewidths=0.8, zorder=2)
        cb = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.01)
        cb.set_label(L.ui(lang, "fig_mean_year"))
        cb.outline.set_visible(False)
    else:
        kinds = sorted({nd.get("kind", "") for nd in nodes})
        marker = {"funder": "s", "institution": "o", "": "o"}
        for k in kinds:
            idx = [i for i, nd in enumerate(nodes) if nd.get("kind", "") == k]
            ax.scatter([nodes[i]["x"] for i in idx], [nodes[i]["y"] for i in idx], s=[size[i] for i in idx],
                       c=[color(nodes[i]["cluster"]) for i in idx], marker=marker.get(k, "o"), edgecolors="white",
                       linewidths=0.8, zorder=2)
        hs, labs = [], []
        if len(kinds) > 1:
            for k in kinds:
                hs.append(plt.Line2D([], [], marker=marker[k], linestyle="", color=TEXT2, markersize=6))
                labs.append(L.cap(L.ui(lang, f"{k}_kind")))
        for c in net["clusters"][:8]:
            hs.append(plt.Line2D([], [], marker="o", linestyle="", color=color(c["cluster"]), markersize=6))
            labs.append(f"{c['cluster']}: {short(c['top_items'][0], 26)}")
        if len(net["clusters"]) > 8:
            hs.append(plt.Line2D([], [], marker="o", linestyle="", color=OTHER, markersize=6))
            labs.append(L.ui(lang, "other_clusters"))
        ax.legend(hs, labs, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=3, fontsize=6.5,
                  columnspacing=1.2, handletextpad=0.3)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.margins(0.06)
    ax.set_aspect("equal", adjustable="box")
    order = sorted(nodes, key=lambda nd: (-nd["occurrences"], nd["label"]))[:max_labels]
    _labels_no_overlap(ax, [(nd["x"], nd["y"], short(nd["label"], 28)) for nd in order])
    return save(fig, out, name)


# --------------------------------------------------------------------------- thematic map
def thematic_map(tm: dict[str, Any], lang: str, out: Path) -> dict[str, str]:
    th = tm["themes"]
    fig, ax = plt.subplots(figsize=(6.3, 4.6))
    smax = max(t["studies"] for t in th)
    ax.axvline(tm["median_centrality"], color=EDGE, linewidth=0.8, linestyle="--", zorder=0)
    ax.axhline(tm["median_density"], color=EDGE, linewidth=0.8, linestyle="--", zorder=0)
    ax.scatter([t["centrality"] for t in th], [t["density"] for t in th],
               s=[60 + 700 * t["studies"] / smax for t in th], c=[color(t["theme"]) for t in th], alpha=0.85,
               edgecolors="white", linewidths=1)
    ax.set_xlabel(L.ui(lang, "col_centrality") + " (Callon)")
    ax.set_ylabel(L.ui(lang, "col_density") + " (Callon)")
    for (x, y, ha, va), q in zip([(0.99, 0.99, "right", "top"), (0.01, 0.99, "left", "top"),
                                  (0.01, 0.01, "left", "bottom"), (0.99, 0.01, "right", "bottom")],
                                 ["motor", "niche", "emerging_or_declining", "basic"], strict=True):
        ax.text(x, y, L.ui(lang, q), transform=ax.transAxes, ha=ha, va=va, fontsize=7.5, color=TEXT2,
                style="italic")
    ax.margins(0.2)
    _labels_no_overlap(ax, [(t["centrality"], t["density"], f"{t['theme']}: {short(t['label'], 36)}") for t in
                            sorted(th, key=lambda t: -t["studies"])], fontsize=6.8, force=True, gap=6)
    return save(fig, out, "fig_thematic_map")


# --------------------------------------------------------------------------- themes by period
def themes_by_period(gt: list[dict[str, Any]], lang: str, out: Path) -> dict[str, str]:
    periods = [p["period"] for p in gt[0]["periods"]]
    k = len(gt)
    fig, ax = plt.subplots(figsize=(6.3, 3.4))
    w = 0.8 / max(k, 1)
    for i, g in enumerate(gt):
        xs = [j - 0.4 + w * (i + 0.5) for j in range(len(periods))]
        ys = [(p["pct"] or 0) * 100 for p in g["periods"]]
        lo = [y - (p["ci95"][0] * 100 if p["ci95"] else y) for y, p in zip(ys, g["periods"], strict=True)]
        hi = [(p["ci95"][1] * 100 if p["ci95"] else y) - y for y, p in zip(ys, g["periods"], strict=True)]
        ax.errorbar(xs, ys, yerr=[lo, hi], fmt="o", color=color(g["theme"]), markersize=4, elinewidth=1,
                    capsize=0, label=f"{g['theme']}: {short(g['label'], 34)}")
    ax.set_xticks(range(len(periods)), periods)
    ax.set_ylabel(L.ui(lang, "col_share"))
    ax.set_ylim(bottom=0)
    _grid(ax)
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0))
    return save(fig, out, "fig_themes_by_period")


# --------------------------------------------------------------------------- conceptual structure
def conceptual(cs: dict[str, Any], lang: str, out: Path) -> dict[str, str]:
    co = cs["coordinates"]
    fig, ax = plt.subplots(figsize=(6.3, 4.8))
    ax.axhline(0, color=GRID, linewidth=0.8, zorder=0)
    ax.axvline(0, color=GRID, linewidth=0.8, zorder=0)
    ax.scatter([c["dim1"] for c in co], [c["dim2"] for c in co], s=22, c=[color(c["cluster"]) for c in co],
               edgecolors="white", linewidths=0.6)
    r = cs["inertia_dim1_dim2_raw"]
    ax.set_xlabel(f"{L.ui(lang, 'dim')} 1 ({L.pct(r[0], lang)})")
    ax.set_ylabel(f"{L.ui(lang, 'dim')} 2 ({L.pct(r[1], lang)})")
    ax.margins(0.12)
    _labels_no_overlap(ax, [(c["dim1"], c["dim2"], short(c["term"], 26)) for c in
                            sorted(co, key=lambda c: -c["occurrences"])])
    return save(fig, out, "fig_conceptual_structure")


# --------------------------------------------------------------------------- three-field (Sankey)
def three_field(tf: dict[str, Any], lang: str, out: Path, name: str) -> dict[str, str]:
    fields = tf["fields"]
    nodes = {f: [n for n in tf["nodes"] if n["field"] == f] for f in fields}
    inflow: dict[tuple[str, str], float] = {}
    outflow: dict[tuple[str, str], float] = {}
    for lk in tf["links"]:
        outflow[(lk["from_field"], lk["from"])] = outflow.get((lk["from_field"], lk["from"]), 0) + lk["studies"]
        inflow[(lk["to_field"], lk["to"])] = inflow.get((lk["to_field"], lk["to"]), 0) + lk["studies"]
    height = {(f, n["label"]): max(n["studies"], inflow.get((f, n["label"]), 0), outflow.get((f, n["label"]), 0))
              for f in fields for n in nodes[f]}
    total = max(sum(height[(f, n["label"])] for n in nodes[f]) for f in fields) or 1
    gap = total * 0.025
    fig, ax = plt.subplots(figsize=(7.2, 5.0))
    xs = {f: i * 1.0 for i, f in enumerate(fields)}
    bw = 0.035
    top: dict[tuple[str, str], float] = {}
    cslot: dict[str, int] = {}
    for f in fields:
        y = total + gap * (len(nodes[f]) - 1)
        span = sum(height[(f, n["label"])] for n in nodes[f]) + gap * (len(nodes[f]) - 1)
        y = (total + gap * 9 + span) / 2
        for i, n in enumerate(nodes[f]):
            h = height[(f, n["label"])]
            top[(f, n["label"])] = y
            if f == fields[0]:
                cslot[n["label"]] = i + 1
            ax.add_patch(plt.Rectangle((xs[f] - bw / 2, y - h), bw, h, color=TEXT2, linewidth=0))
            ha, dx = ("right", -bw) if f == fields[0] else ("left", bw)
            ax.text(xs[f] + dx, y - h / 2, f"{short(L.cap(L.label(n['label'], lang)), 34)} ({n['studies']})", ha=ha,
                    va="center", fontsize=6.5, color=TEXT)
            y -= h + gap
    out_off = {k: 0.0 for k in top}
    in_off = {k: 0.0 for k in top}
    mid_slot: dict[str, str] = {}
    for lk in sorted(tf["links"], key=lambda z: (fields.index(z["from_field"]), -z["studies"])):
        a, b = (lk["from_field"], lk["from"]), (lk["to_field"], lk["to"])
        if a not in top or b not in top:
            continue
        w = lk["studies"]
        y0 = top[a] - out_off[a]
        y1 = top[b] - in_off[b]
        out_off[a] += w
        in_off[b] += w
        x0, x1 = xs[a[0]] + bw / 2, xs[b[0]] - bw / 2
        xm = (x0 + x1) / 2
        verts = [(x0, y0), (xm, y0), (xm, y1), (x1, y1), (x1, y1 - w), (xm, y1 - w), (xm, y0 - w), (x0, y0 - w),
                 (x0, y0)]
        codes = [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO, MPath.CURVE4, MPath.CURVE4,
                 MPath.CURVE4, MPath.CLOSEPOLY]
        if a[0] == fields[0]:
            col = color(cslot.get(a[1], 99))
            mid_slot.setdefault(b[1], col)
        else:
            col = OTHER
        ax.add_patch(PathPatch(MPath(verts, codes), facecolor=col, edgecolor="none", alpha=0.45))
    for f in fields:
        ax.text(xs[f], total + gap * 10.5, L.FIELD_NAMES[lang].get(f, f), ha="center", fontsize=8, weight="bold",
                color=TEXT)
    ax.set_xlim(-0.75, len(fields) - 0.25)
    ax.set_ylim(-gap, total + gap * 12)
    ax.axis("off")
    return save(fig, out, name)
