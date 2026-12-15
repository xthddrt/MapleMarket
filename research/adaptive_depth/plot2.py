import json, sys, datetime as dt
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as md
S = sys.argv[1]
d = json.load(open(f"{S}/series2.json"))
CST = dt.timezone(dt.timedelta(hours=-6))
T = lambda ms: dt.datetime.fromtimestamp(ms / 1000, CST)
start = 1796688000000 + 86400e3   # 12-08 00:00 UTC
plt.style.use("dark_background")
fig, ax = plt.subplots(figsize=(15, 7.4), dpi=110)
fig.patch.set_facecolor("#161616"); ax.set_facecolor("#1b1b1b")
q = [x for x in d["quotes"] if x[0] >= start]
ax.scatter([T(t) for t, _ in q], [p for _, p in q], s=5, c="#8a8a8a", alpha=.35, lw=0, label=f"every other seller's offer read ({len(q):,})")
s = [x for x in d["sales"] if x[0] >= start]
ax.scatter([T(x[0]) for x in s], [x[1] for x in s], s=26, c="#ff7a3d", zorder=5, label="sale")
def step(rows, key, **kw):
    rows = [r for r in rows if r["t"] >= start]
    ax.step([T(r["t"]) for r in rows], [r[key] for r in rows], where="post", **kw)
step(d["old"], "blend", color="#22d3ee", lw=2.2, label="blend, OLD parameters (N halves in 4 d, sales half every 3-20, C 10, premium 1.10)")
step(d["old"], "ff", color="#22d3ee", lw=1.1, ls="--", label="lower fair, OLD parameters (what the bid was on)")
step(d["new"], "blend", color="#5aa0ff", lw=1.6, alpha=.9, label="blend, today's parameters (N halves in 1 d, sales half every 2-10, C 20, 1.09)")
step(d["new"], "ff", color="#ffb347", lw=1.1, ls="--", label="lower fair, today's (what the bid is on now)")
lv = [p for p in d["level"] if p[0] >= start]
ax.step([T(p[0]) for p in lv], [p[1] for p in lv], where="post", color="#2fbf71", lw=2.0, label="our bid now (live)")
step(d["old"], "bid_blend", color="#c084fc", lw=2.0, label="bid on the OLD blend (0.80 x blend x chance, 80k profit)")
ax.set_ylim(0, 1.6e6)
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1e6:.1f}M" if v >= 1e6 else f"{v/1e3:.0f}k"))
ax.xaxis.set_major_formatter(md.DateFormatter("%b %d %H:%M", tz=CST))
ax.grid(color="#333", lw=.6)
ax.set_title("Work Gloves  WDEF 6, CR 2, 5 slots left: blend with the old fair parameters vs today's (every offer counted, times CST)", loc="left", fontsize=12)
ax.legend(loc="lower left", fontsize=8.3, framealpha=.88, facecolor="#222", ncol=2)
fig.tight_layout()
fig.savefig(f"{S}/work_gloves_old_vs_new.png")
