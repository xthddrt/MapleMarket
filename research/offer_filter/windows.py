"""12.5% under the lowest other offer read in the last W minutes: W compared, Steely at a 15.5M fair (owner, 2026-12-08:
"check if 30min is better or 60min is better").   .venv/bin/python windows.py <market.npz>"""
import datetime as D
import sys

import numpy as np

Z = np.load(sys.argv[1])
V = [str(v) for v in Z["variants"]]
STEELY, SELL = 2070005, 0.97 * 15_499_999
T0 = int(D.datetime(2026, 12, 9, 0, 20, tzinfo=D.timezone.utc).timestamp() * 1000)
t, item, pe, units, uni = Z["t"], Z["item"], Z["pe"], Z["units"], Z["uni"]
p = np.where(item == STEELY, units * (SELL - pe), units * (Z["value"] - pe))
M = lambda x: f"{x / 1e6:+.1f}M"   # noqa: E731
names = [("no filter", None)] + [(f"{w} min", "b 0.875" if w == 30 else f"b 0.875 window {w}") for w in (10, 15, 20, 30, 45, 60, 90)]
names += [("10>30>60", "b 0.875 chain 10-30-60"), ("15>30>60", "b 0.875 chain 15-30-60")]   # (the freshest window that has an offer)
for U, title in ((0, "EVERY OFFER WE READ"), (1, "EVERY SOLD LISTING, as if still on offer (a faster scraper)")):
    u = uni == U
    pre, cr = u & (t < T0), u & (t >= T0)
    print(f"\n{title}\n{'window':<10} {'orders':>6} {'26 days before':>15} {'good refused':>13} {'bad refused':>12} {'crash night':>12} {'spent that night':>17} {'27 days':>9}   Steely bought")
    for nm, v in names:
        a = np.ones(len(t), bool) if v is None else Z["acc"][:, V.index(v)]
        s = u & a & (item == STEELY)
        got = ", ".join(f"{int((pe[s] == x).sum())} x {x / 1e6:.1f}M" for x in np.unique(pe[s]))
        r = pre & ~a
        print(f"{nm:<10} {int((u & a).sum()):>6} {M(p[pre & a].sum()):>15} {M(p[r & (p > 0)].sum()):>13} {M(-p[r & (p <= 0)].sum()):>12} {M(p[cr & a].sum()):>12} "
              f"{(units * pe)[cr & a].sum() / 1e6:>16.1f}M {M(p[(pre | cr) & a].sum()):>9}   {got}")
u = uni == 0
cost = units * pe
big = u & (cost >= 1_000_000)
print("\nORDERS WITH NO OTHER SELLER'S OFFER IN THE WINDOW (the line cannot judge them: bought as now), offers we read:")
for w, k in ((10, "n10"), (15, "n15"), (30, "nother"), (60, "n60")):
    none = Z[k] == 0
    print(f"  {w:>2} min: {int((u & none).sum()):>5} of {int(u.sum())} orders ({(u & none).sum() / u.sum():.0%}), {cost[u & none].sum() / cost[u].sum():.0%} of the mesos; "
          f"orders of 1M+: {int((big & none).sum())} of {int(big.sum())} ({(big & none).sum() / max(1, big.sum()):.0%}); stars: "
          f"{int((u & none & np.isin(item // 10000, (207, 233))).sum())} of {int((u & np.isin(item // 10000, (207, 233))).sum())}")
