import json, math, sys, datetime as dt
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as md
S = sys.argv[1]
d2, d4 = json.load(open(f"{S}/series2.json")), json.load(open(f"{S}/series4.json"))
CST = dt.timezone(dt.timedelta(hours=-6)); T = lambda ms: dt.datetime.fromtimestamp(ms / 1000, CST)
start = 1796688000000 + 86400e3
plt.style.use("dark_background")
fig, ax = plt.subplots(figsize=(15, 7.2), dpi=110)
fig.patch.set_facecolor("#161616"); ax.set_facecolor("#1b1b1b")
q = [x for x in d2["quotes"] if x[0] >= start]
ax.scatter([T(t) for t, _ in q], [p for _, p in q], s=5, c="#8a8a8a", alpha=.3, lw=0, label="other sellers' offers")
s = [x for x in d2["sales"] if x[0] >= start]
ax.scatter([T(x[0]) for x in s], [max(x[1], 12000) for x in s], s=26, c="#ff7a3d", zorder=5, label="sale (throwaways sit on the bottom edge)")
def step(rows, key, **kw):
    rows = [r for r in rows if r["t"] >= start]
    ax.step([T(r["t"]) for r in rows], [r[key] for r in rows], where="post", **kw)
step(d4["today"], "ff", color="#ffb347", lw=1.2, ls="--", label="fair we bid on today (depth 2)")
step(d2["old"], "ff", color="#9aa0a6", lw=1.2, ls=":", label="... with the old parameters")
step(d4["good to 20%, keep 60"], "ff", color="#22d3ee", lw=2.2, label="... with depth from the spread (good to 20%)")
lv = [p for p in d2["level"] if p[0] >= start]
ax.step([T(p[0]) for p in lv], [p[1] for p in lv], where="post", color="#2fbf71", lw=1.8, label="our bid now (live)")
step(d4["good to 20%, keep 60"], "bid_ff", color="#c084fc", lw=2.0, label="bid with depth from the spread")
ax.set_ylim(0, 1.6e6)
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1e6:.1f}M" if v >= 1e6 else f"{v/1e3:.0f}k"))
ax.xaxis.set_major_formatter(md.DateFormatter("%b %d", tz=CST))
ax.grid(color="#333", lw=.6)
ax.set_title("Work Gloves  WDEF 6, CR 2, 5 slots left: the sales median reads deeper when the group's sales are scattered (times CST)", loc="left", fontsize=12)
ax.legend(loc="lower left", fontsize=8.6, framealpha=.9, facecolor="#222", ncol=2)
fig.tight_layout(); fig.savefig(f"{S}/work_gloves_spread_depth.png")

o = json.load(open(f"{S}/state_sigma.json")); now = max(x[6] for x in o)
eq = np.array([x[1:] for x in o if "|" in x[0] and x[6] >= now - 7 * 864e5]); it = np.array([x[1:] for x in o if "|" not in x[0] and x[6] >= now - 7 * 864e5])
print("glove's spread 0.717: above", f"{np.mean(eq[:, 2] < 0.717):.1%} of equipment groups")
for pct in (20, 25, 30):
    e = math.log10(1 + pct / 100)
    for name, a in (("items", it), ("equipment", eq)):
        h = np.minimum(0.5445 * (a[:, 2] / e) ** 2, 20.0)
        print(f"good to {pct}% {name:10} deeper {np.mean(h > a[:, 4]):5.1%}  twice as deep+ {np.mean(h >= 2 * a[:, 4]):5.1%}  untouched below spread ±{100 * (10 ** (e * math.sqrt(2 / 0.5445)) - 1):.0f}%  full depth 20 from x{10 ** (e * math.sqrt(20 / 0.5445)):.1f}")
