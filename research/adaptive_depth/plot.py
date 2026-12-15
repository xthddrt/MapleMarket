import json, sys, datetime as dt
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as md
S = sys.argv[1]
d = json.load(open(f"{S}/series.json"))
CST = dt.timezone(dt.timedelta(hours=-6))
T = lambda ms: dt.datetime.fromtimestamp(ms / 1000, CST)
start = min(x[0] for x in d["sales"]) - 6 * 3600e3
plt.style.use("dark_background")
fig, ax = plt.subplots(figsize=(15, 7.2), dpi=110)
fig.patch.set_facecolor("#161616"); ax.set_facecolor("#1b1b1b")
q = [x for x in d["all_q"] if x[0] >= start]
ax.scatter([T(t) for t, _ in q], [p for _, p in q], s=5, c="#8a8a8a", alpha=.35, lw=0, label=f"every offer read ({len(q):,}, others' only)")
kq = d["kept_q"]
ax.scatter([T(t) for t, _ in kq], [p for _, p in kq], s=9, facecolors="none", edgecolors="#d8d8d8", lw=.6, alpha=.8,
           label=f"offers the live fair still holds ({len(kq)})")
ax.scatter([T(x[0]) for x in d["sales"]], [x[1] for x in d["sales"]], s=26, c="#ff7a3d", zorder=5, label="sale")
def step(rows, key, **kw):
    rows = [r for r in rows if r["t"] >= start]
    ax.step([T(r["t"]) for r in rows], [r[key] for r in rows], where="post", **kw)
step(d["live"], "ff", color="#ffb347", lw=1.2, ls="--", label="live fair the bid is on: lower of sales median and offers / 1.09")
step(d["live"], "blend", color="#5aa0ff", lw=1.2, ls=":", label="blend, live (only the offers the fair still holds)")
step(d["full"], "blend", color="#5aa0ff", lw=2.0, label="blend, every offer counted")
lv = [p for p in d["level"] if p[0] >= start]
ax.step([T(p[0]) for p in lv], [p[1] for p in lv], where="post", color="#2fbf71", lw=2.0, label="our bid now (live rules: on the lower fair)")
step(d["full"], "bid_blend", color="#c084fc", lw=2.0, label="bid on the blend (0.80 x blend x chance, 80k profit)")
ax.set_ylim(0, 1.6e6)
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1e6:.1f}M" if v >= 1e6 else f"{v/1e3:.0f}k"))
ax.xaxis.set_major_formatter(md.DateFormatter("%b %d %H:%M", tz=CST))
ax.grid(color="#333", lw=.6)
ax.set_title("Work Gloves  WDEF 6, CR 2, 5 slots left: fair and bid, live vs on the blend (times CST)", loc="left", fontsize=12)
ax.legend(loc="upper left", fontsize=8.5, framealpha=.85, facecolor="#222", ncol=2)
fig.tight_layout()
fig.savefig(f"{S}/work_gloves_blend.png")
