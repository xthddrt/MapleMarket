"""The S-curve refits drawn over their data (owner, 2026-12-04: "can you plot for me the data"): one panel a kind, price
/ fair against fair (log), every lot of the fit (sales and the cheapest quarter of each item's offers below fair; a
sample drawn by mesos), the mesos-weighted cheapest 2% at each fair, the live curve, the 14-day and all-data refits under
the 0.78 cap, and the two caps.

    <repo>/.venv-research/bin/python plot.py <lots.pkl> <refit14.json> <refit_all.json> <out.png> [<equipment lots.pkl> <refit_equip.json>]
(equipment: its own base, what we expect to get for the copy, in place of fair; equip_refit.py)
"""
import json, sys
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

L = pd.read_pickle(sys.argv[1])
F14, FALL = json.load(open(sys.argv[2])), json.load(open(sys.argv[3]))
OUT = sys.argv[4]
if len(sys.argv) > 6:
    L = pd.concat([L, pd.read_pickle(sys.argv[5])], ignore_index=True)
    E = json.load(open(sys.argv[6]))
    F14["equipment"], FALL["equipment"] = E["14 days"], E["all data"]
SURF, INK, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e6e6e3"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"      # (the chart palette's slots 1-3, validated on this surface)
KINDS = [("stackable", "Stat scrolls"), ("non-stackable", "NX pieces, stars and bullets"), ("Etc", "Etc items (your list)"),
         ("equipment", "Equipment (against the copy's base: what we expect to get)")]


def S(x, c):
    return np.minimum(c["floor"] + (c["top"] - c["floor"]) / (1 + (c["half_way"] / 10 ** x) ** c["steepness"]), c["cap"])


def wq(v, w, q):
    o = np.argsort(v); cw = np.cumsum(w[o]); return v[o][min(np.searchsorted(cw, q * cw[-1]), len(v) - 1)]


def points(x, r, w, step=0.1, half=0.15, nmin=300):
    """The mesos-weighted cheapest 2% in windows of +-half decade, every step decade (only where nmin+ lots)."""
    o = np.argsort(x); x, r, w = x[o], r[o], w[o]
    out = []
    for g in np.arange(np.floor(x.min() * 10) / 10, x.max() + step, step):
        a, b = np.searchsorted(x, [g - half, g + half])
        if b - a >= nmin:
            out.append((g, wq(r[a:b], w[a:b], 0.02)))
    return np.array(out).reshape(-1, 2)


money = FuncFormatter(lambda v, _: f"{v / 1e6:g}M" if v >= 1e6 else f"{v / 1e3:g}k" if v >= 1e3 else f"{v:g}")
KINDS = [k for k in KINDS if k[0] in set(L.kind)]
fig, axes = plt.subplots(len(KINDS), 1, figsize=(12, 5.8 * len(KINDS)), dpi=130, facecolor=SURF)
rng = np.random.default_rng(7)
for ax, (kind, title) in zip(axes, KINDS):
    d = L[L.kind == kind]
    x, r, w = d.x.values, d.r.values, d.w.values
    ax.set_facecolor(SURF)
    i = rng.choice(len(x), min(len(x), 15000), replace=False, p=w / w.sum())
    ax.scatter(10 ** x[i], r[i], s=4, color="#9aa7b3", alpha=0.25, lw=0, zorder=1, label="sales and cheap offers (a sample, by mesos)")
    P = points(x, r, w)
    ax.plot(10 ** P[:, 0], P[:, 1], "o", ms=4.5, color=AQUA, mec=SURF, mew=0.8, zorder=4, label=f"the cheapest 2% of the mesos at each {'base' if kind == 'equipment' else 'fair'}")
    X = np.linspace(np.percentile(x, 0.2), np.percentile(x, 99.8), 500)
    live = FALL[kind]["live"]
    cur = dict(live, cap=0.78)
    first = "11-15" if kind == "equipment" else "11-10"
    ref = "base" if kind == "equipment" else "fair"
    for c, col, ls, lw, lab in ((live, MUTED, "--", 1.8, f"live curve, cap 0.80 x {ref}"),
                                (cur, MUTED, "-", 1.4, f"live curve with the new cap, 0.78 x {ref} (committed, not deployed)"),
                                (F14[kind]["refit, cap 0.78"], ORANGE, "-", 2.4, "refit, last 14 days (11-19 to 12-03)"),
                                (FALL[kind]["refit, cap 0.78"], BLUE, "-", 2.6, f"refit, all data ({first} to 12-03)")):
        ax.plot(10 ** X, S(X, c), color=col, ls=ls, lw=lw, zorder=5, label=lab)
    for cap, lab in ((0.80, "0.80"), (0.78, "0.78")):
        ax.axhline(cap, color=INK, lw=0.7, ls=":", zorder=2)
        ax.text(10 ** X[0], cap + 0.004, f"cap {lab}", color=MUTED, fontsize=8, va="bottom")
    a14, aall = F14[kind]["refit, cap 0.78"], FALL[kind]["refit, cap 0.78"]
    ax.set_title(f"{title}: {len(d):,} lots, {d.key.nunique()} items\nbought (target 2% of mesos): live {FALL[kind]['live']['bought']:.2f}%, "
                 f"refit 14 days {a14['bought']:.2f}%, refit all data {aall['bought']:.2f}%", loc="left", fontsize=10.5, color=INK, pad=8)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(money)
    ax.set_xlim(10 ** X[0], 10 ** X[-1])
    if X[-1] - X[0] < 2:   # (under two decades of fair: the in-between fairs labelled too)
        ax.xaxis.set_minor_formatter(FuncFormatter(lambda v, _: money(v) if str(round(v / 10 ** np.floor(np.log10(v))))[0] in "25" else ""))
    ax.set_ylim(0.2 if kind == "equipment" else 0.3, 1.05)
    ax.set_ylabel("price / base" if kind == "equipment" else "price / fair", color=MUTED)
    ax.grid(True, which="major", color=GRID, lw=0.7, zorder=0)
    ax.tick_params(colors=MUTED, labelsize=9)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.legend(loc="upper center" if kind == "equipment" else "lower right", fontsize=8.5, frameon=True, facecolor=SURF, edgecolor=GRID)
    ax.set_xlabel(f"{ref} (mesos, log scale)", color=MUTED)
fig.suptitle("Buy trigger S-curves: live and refitted (bid = curve x fair; buy at or under it)", x=0.06, ha="left", fontsize=13, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.985))
fig.savefig(OUT, facecolor=SURF)
print("saved", OUT)
