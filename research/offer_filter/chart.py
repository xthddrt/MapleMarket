"""Every buy's price / the lowest other offer now: the buys that made money before the crash, and the crash night's stars.
    .venv-research/bin/python chart.py rows.json out.png"""
import datetime as D
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

R = json.load(open(sys.argv[1]))
T0 = D.datetime(2026, 12, 9, 0, 20, tzinfo=D.timezone.utc).timestamp() * 1000
ratio = lambda r: r["pe"] / r["low"][0] if r["low"][0] else None
good = np.array([ratio(r) for r in R if r["t"] < T0 and r["profit"] > 0 and ratio(r)])
stars = [r for r in R if r["t"] >= T0 and r["item"] // 10000 == 207 and ratio(r)]
fig, ax = plt.subplots(figsize=(11, 5.2), facecolor="#fcfcfb")
ax.set_facecolor("#fcfcfb")
bins = np.arange(0, 1.25, 0.025)
ax.hist(np.clip(good, 0, 1.22), bins=bins, color="#86b6ef", edgecolor="#fcfcfb", linewidth=1.5, label=f"{len(good):,} buys that made money before the crash")
top = ax.get_ylim()[1]
shown = {}
for r in stars:
    x = ratio(r)
    k = round(x, 2)
    shown[k] = shown.get(k, 0) + 1
    big = r["pe"] >= 1e6
    ax.scatter([x], [top * (0.50 + 0.045 * (shown[k] - 1))], s=150 if big else 45, color="#eb6834", edgecolor="#fcfcfb", linewidth=1.5, zorder=5,
               label="crash night star buys (large dot: 1M+)" if r is stars[0] else None)
for label, x, y, dx in (("5 Steely at 17.0M\n(next offer 19.0M)", 0.895, 0.72, 0.03), ("Steely at 14.5M", 0.763, 0.50, -0.20), ("Tobi 3.33M x3", 0.926, 0.50, 0.14)):
    ax.annotate(label, (x, top * y), (x + dx, top * (y + 0.14)), fontsize=9, color="#0b0b0b", arrowprops=dict(arrowstyle="-", color="#52514e", lw=0.8))
ax.axvline(0.85, color="#0b0b0b", lw=1.2, ls="--")
ax.text(0.845, top * 0.97, "buy only left of this line (0.85)", ha="right", va="top", fontsize=9, color="#0b0b0b")
ax.set_xlim(0, 1.22)
ax.set_xlabel("our buy price / the lowest other offer at that moment (offers read in the last 30 min)", color="#52514e", fontsize=10)
ax.set_ylabel("buys", color="#52514e", fontsize=10)
ax.tick_params(colors="#52514e", labelsize=9)
ax.grid(axis="y", color="#e7e6e2", lw=0.6)
ax.set_axisbelow(True)
for s in ax.spines.values():
    s.set_visible(False)
ax.legend(loc="upper left", frameon=False, fontsize=9)
ax.set_title("A real deal sits far under the next offer; on the crash night every star buy was close to it", loc="left", fontsize=12, color="#0b0b0b")
fig.tight_layout()
fig.savefig(sys.argv[2], dpi=110)
