"""The stars on the crash night: sales, the first-read asks, and the fair under live and under each rule (10 min refresh).
    .venv-research/bin/python chart.py <replay.json> <pts.npz> <out.png> [hours before] [hours after]"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as md
import matplotlib.pyplot as plt
import numpy as np

o = json.load(open(sys.argv[1]))
Z = np.load(sys.argv[2])
before, after = (float(x) for x in (sys.argv[4:6] + ["30", "3"])[:2])
NAMES = {2070002: "Mokbi", 2070003: "Kumbi", 2070004: "Tobi", 2070005: "Steely", 2070009: "Wooden Top", 2070010: "Icicle"}
T0 = int(np.datetime64("2026-12-09T00:20:00").astype("datetime64[ms]").astype(np.int64))
lo, hi = T0 - before * 3600_000, T0 + after * 3600_000
show = [int(x) for x in sys.argv[6].split(",")] if len(sys.argv) > 6 else [0, 1, 2]
COL = {0: "#52514e", 1: "#2a78d6", 2: "#eb6834", 3: "#1baf7a", 4: "#eda100", 5: "#eb6834", 6: "#1baf7a"}
CST = np.timedelta64(6, "h")
dt = lambda ms: (np.asarray(ms, dtype="int64").astype("datetime64[ms]") - CST).astype("O")
fig, axes = plt.subplots(2, 3, figsize=(15, 7.5), facecolor="#fcfcfb")
for ax, (iid, name) in zip(axes.flat, NAMES.items()):
    ax.set_facecolor("#fcfcfb")
    a, b = np.searchsorted(Z["s_item"], iid), np.searchsorted(Z["s_item"], iid, "right")
    t, p = Z["s_t"][a:b], 10 ** Z["s_lp"][a:b]
    k = (t >= lo) & (t <= hi)
    qa, qb = np.searchsorted(Z["q_item"], iid), np.searchsorted(Z["q_item"], iid, "right")
    qt, qp = Z["q_t"][qa:qb], 10 ** Z["q_lp"][qa:qb].astype("f8")
    kq = (qt >= lo) & (qt <= hi)
    ax.scatter(dt(qt[kq]), qp[kq], s=7, color="#b9b8b4", label="asks (first read)", zorder=1, linewidths=0)
    ax.scatter(dt(t[k]), p[k], s=14, color="#0b0b0b", label="sales", zorder=3, linewidths=0)
    P = [r for r in o["paths"][str(iid)] if lo <= r[0] <= hi]
    for ri in show:
        ax.step(dt([r[0] for r in P]), [r[1 + ri] for r in P], where="post", color=COL[ri], lw=2 if ri else 1.6,
                ls="-" if ri else "--", label="fair: " + o["rules"][ri], zorder=4)
    ax.axvline(dt([T0])[0], color="#0b0b0b", lw=0.8, ls=":")
    ys = np.r_[p[k], [r[1] for r in P if r[1]]]
    ax.set_ylim(ys.min() * 0.75, ys.max() * 1.25)
    ax.set_title(name, loc="left", fontsize=11, color="#0b0b0b")
    ax.xaxis.set_major_formatter(md.DateFormatter("%H:%M"))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v / 1e6:.2f}M" if v >= 1e6 else f"{v / 1e3:.0f}k")
    ax.tick_params(colors="#52514e", labelsize=8)
    ax.grid(color="#e7e6e2", lw=0.6)
    for s in ax.spines.values():
        s.set_visible(False)
h, l = axes.flat[0].get_legend_handles_labels()
fig.legend(h, l, loc="upper right", ncol=len(l), frameon=False, fontsize=9)
fig.suptitle("Stars on the crash night (Regina time; dotted line = 18:20, the patch notes)", x=0.01, ha="left", fontsize=12, color="#0b0b0b")
fig.tight_layout(rect=(0, 0, 1, 0.95))
fig.savefig(sys.argv[3], dpi=110)
