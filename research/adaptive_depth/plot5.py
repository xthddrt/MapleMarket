import json, sys, datetime as dt
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as md
S = sys.argv[1]
d2, d5 = json.load(open(f"{S}/series2.json")), json.load(open(f"{S}/series5.json"))
CST = dt.timezone(dt.timedelta(hours=-6)); T = lambda ms: dt.datetime.fromtimestamp(ms / 1000, CST)
start = 1796688000000 + 86400e3
plt.style.use("dark_background")
fig, ax = plt.subplots(figsize=(15, 7.2), dpi=110)
fig.patch.set_facecolor("#161616"); ax.set_facecolor("#1b1b1b")
q = [x for x in d2["quotes"] if x[0] >= start]
ax.scatter([T(t) for t, _ in q], [p for _, p in q], s=5, c="#8a8a8a", alpha=.3, lw=0, label="other sellers' offers")
s = [x for x in d2["sales"] if x[0] >= start]
ax.scatter([T(x[0]) for x in s if x[1] >= 5e5], [x[1] for x in s if x[1] >= 5e5], s=28, c="#ff7a3d", zorder=5, label="sale, counted")
ax.scatter([T(x[0]) for x in s if x[1] < 5e5], [max(x[1], 12000) for x in s if x[1] < 5e5], s=34, facecolors="none", edgecolors="#ff7a3d", lw=1.2, zorder=5,
           label="sale under 500k, left out by the rule")
ax.axhline(5e5, color="#ff7a3d", lw=.8, ls=":", alpha=.7)
def step(rows, key, **kw):
    rows = [r for r in rows if r["t"] >= start]
    ax.step([T(r["t"]) for r in rows], [r[key] for r in rows], where="post", **kw)
step(d5["today"], "ff", color="#ffb347", lw=1.2, ls="--", label="fair we bid on today")
step(d5["floor 500k"], "ff", color="#22d3ee", lw=2.2, label="fair with the rule")
lv = [p for p in d2["level"] if p[0] >= start]
ax.step([T(p[0]) for p in lv], [p[1] for p in lv], where="post", color="#2fbf71", lw=1.8, label="our bid now (live)")
step(d5["floor 500k"], "bid_ff", color="#c084fc", lw=2.0, label="bid with the rule")
ax.set_ylim(0, 1.6e6)
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1e6:.1f}M" if v >= 1e6 else f"{v/1e3:.0f}k"))
ax.xaxis.set_major_formatter(md.DateFormatter("%b %d", tz=CST))
ax.grid(color="#333", lw=.6)
ax.set_title("Work Gloves  WDEF 6, CR 2, 5 slots left: one-off rule, a sale under 500k doesn't count (times CST)", loc="left", fontsize=12)
ax.legend(loc="lower left", bbox_to_anchor=(0.0, 0.34), fontsize=8.6, framealpha=.9, facecolor="#222", ncol=2)
fig.tight_layout(); fig.savefig(f"{S}/work_gloves_floor_rule.png")
