import json, sys, datetime as dt
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as md
S = sys.argv[1]
d2, d6 = json.load(open(f"{S}/series2.json")), json.load(open(f"{S}/series6.json"))
CST = dt.timezone(dt.timedelta(hours=-6)); T = lambda ms: dt.datetime.fromtimestamp(ms / 1000, CST)
start = d2["sales"][-1][0] - 14 * 864e5
plt.style.use("dark_background")
fig, ax = plt.subplots(figsize=(15, 7.2), dpi=110)
fig.patch.set_facecolor("#161616"); ax.set_facecolor("#1b1b1b")
q = [x for x in d2["quotes"] if x[0] >= start]
ax.scatter([T(t) for t, _ in q], [p for _, p in q], s=4, c="#8a8a8a", alpha=.25, lw=0, label="other sellers' offers")
s = [x for x in d2["sales"] if x[0] >= start]
ax.scatter([T(x[0]) for x in s], [max(x[1], 12000) for x in s], s=20, c="#ff7a3d", zorder=5, label="sale")
END = {"today (2)": (259_999, 172_199), "20": (950_000, 755_842)}
def step(name, col, **kw):
    r = [x for x in d6[name] if x[0] >= start]
    end = END[name][0 if col == 2 else 1]; t1 = d2["sales"][-1][0]
    ax.step([T(x[0]) for x in r] + [T(t1), T(t1 + 6 * 36e5)], [x[col] for x in r] + [end, end], where="pre", **kw)
step("today (2)", 2, color="#ffb347", lw=1.1, ls="--", label="fair we bid on today (halves every 2 sales)")
step("20", 2, color="#22d3ee", lw=2.2, label="fair, halves every 20 sales")
step("today (2)", 4, color="#2fbf71", lw=1.3, label="bid today")
step("20", 4, color="#c084fc", lw=2.0, label="bid, halves every 20 sales")
ax.set_ylim(0, 1.6e6)
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1e6:.1f}M" if v >= 1e6 else f"{v/1e3:.0f}k"))
ax.xaxis.set_major_formatter(md.DateFormatter("%b %d", tz=CST))
ax.grid(color="#333", lw=.6)
ax.set_title("Work Gloves  WDEF 6, CR 2, 5 slots left: the sales median halving every 20 sales instead of 2, last 14 days (times CST)", loc="left", fontsize=12)
ax.legend(loc="lower left", bbox_to_anchor=(0.0, 0.05), fontsize=8.6, framealpha=.9, facecolor="#222", ncol=2)
fig.tight_layout(); fig.savefig(f"{S}/work_gloves_depth20.png")
