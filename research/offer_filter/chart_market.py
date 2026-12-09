"""daily.json (report_market.py) as one picture: what each line costs before the crash and saves on it, and profit by day.
    .venv-research/bin/python chart_market.py <daily.json> <out.png>"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

J = json.load(open(sys.argv[1]))
SURF, INK, INK2, BLUE, ORANGE = "#fcfcfb", "#0b0b0b", "#52514e", "#2a78d6", "#eb6834"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})
fig, (a1, a2) = plt.subplots(2, 1, figsize=(10.5, 8.4), facecolor=SURF, gridspec_kw={"height_ratios": [1, 1.15], "hspace": 0.42})
M = 1e6
order = ["b 0.95", "b 0.90", "b 0.87", "b 0.85", "b 0.80"]
by = {s["name"]: s for s in J["sweep"]}
rows = [("no filter\n(today)", J["none"]["pre_profit"], J["none"]["crash_profit"])] + \
       [(f"{100 * (1 - float(n[2:])):.0f}% under the\nlowest other offer", by[n]["pre_profit"], by[n]["crash_profit"]) for n in order]
x = range(len(rows))
a1.bar([i - 0.2 for i in x], [r[1] / M for r in rows], 0.38, color=BLUE, label="the 26 days before the crash")
a1.bar([i + 0.2 for i in x], [r[2] / M for r in rows], 0.38, color=ORANGE, label="the crash night (6 hours)")
for i, r in enumerate(rows):
    a1.text(i - 0.2, r[1] / M + 3, f"{r[1] / M:.1f}M", ha="center", va="bottom", fontsize=9)
    a1.text(i + 0.2, r[2] / M + (3 if r[2] >= 0 else -3), f"{r[2] / M:+.1f}M", ha="center", va="bottom" if r[2] >= 0 else "top", fontsize=9)
a1.set_xticks(list(x), [r[0] for r in rows], fontsize=9)
a1.set_ylim(min(r[2] for r in rows) / M - 22, max(r[1] for r in rows) / M + 55)
a1.set_ylabel("profit (millions)")
a1.set_title("Today's buy rule on every offer read in 27 days: buy only if the price is at least ...", loc="left", fontsize=12, fontweight="bold", pad=10)
a1.legend(frameon=False, loc="upper right", fontsize=9, ncols=2)
days = J["days"]
xs = range(len(days))
a2.bar([i - 0.2 for i in xs], [d[1][0] / M for d in days], 0.38, color=INK2, alpha=0.55, label="no filter (today's rule)")
a2.bar([i + 0.2 for i in xs], [d[1][1] / M for d in days], 0.38, color=BLUE, label=f"with the line at {100 * (1 - float(J['variant'][2:])):.0f}% under")
a2.set_xticks(list(xs), [d[0] for d in days], rotation=60, fontsize=8)
a2.set_ylabel("profit by day (millions)")
a2.set_title("Profit by day (Regina time)", loc="left", fontsize=11, pad=8)
a2.legend(frameon=False, loc="upper left", fontsize=9)
for ax in (a1, a2):
    ax.set_facecolor(SURF)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.grid(axis="y", color=INK2, alpha=0.15, lw=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(length=0)
fig.savefig(sys.argv[2], dpi=140, facecolor=SURF, bbox_inches="tight")
