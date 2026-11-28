"""How close a sales-only fair can get: the next identical sale against the age-weighted median of the sales before it,
by how much the group sells; the demand cut that centres it; and the noise between two consecutive identical sales."""
import sys, math, random
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
random.seed(0)
H = 3 * DAY
def wmed(y, w):
    o = sorted(zip(y, w)); tot = sum(w); acc = 0
    for v, x in o:
        acc += x
        if acc >= tot / 2: return v
rows = []   # (N, next / V0, next / previous sale, hours since the previous sale)
for iid in G:
    for k, g in G[iid].items():
        sa = g["sales"]
        if len(sa) < 4: continue
        idx = list(range(3, len(sa)))
        for j in (random.sample(idx, 80) if len(idx) > 80 else idx):
            t, y = sa[j][0], sa[j][1]
            prev = [s for s in sa[:j] if s[0] < t - 60]
            if len(prev) < 3: continue
            w = [0.5 ** ((t - s[0]) / H) for s in prev]
            rows.append((sum(w), y / 10 ** wmed([math.log10(s[1]) for s in prev], w), y / prev[-1][1], (t - prev[-1][0]) / 3600))
med = st.median
print(f"{len(rows)} next sales")
print(f"{'recent sales (N)':17s} {'sales':>6s} {'next / fair':>11s} {'typical miss':>12s} | centred with a cut of | {'next / previous sale: typical gap':>33s}")
for lo, hi in ((0, 1), (1, 2), (2, 4), (4, 8), (8, 20), (20, 1e9)):
    g = [r for r in rows if lo <= r[0] < hi]
    if len(g) < 30: continue
    m = med(r[1] for r in g)
    print(f"{f'{lo}-{hi}' if hi < 1e9 else f'{lo}+':17s} {len(g):6d} {m:11.2f} {med(abs(math.log(r[1] / m)) for r in g):12.0%} | {1 - m:21.0%} | {med(abs(math.log(r[2])) for r in g):33.0%}")
m = med(r[1] for r in rows)
print(f"{'all':17s} {len(rows):6d} {m:11.2f} {med(abs(math.log(r[1] / m)) for r in rows):12.0%} | {1 - m:21.0%} | {med(abs(math.log(r[2])) for r in rows):33.0%}")
# the demand cut K that centres every bucket best: next / (fair x (1 - K / sqrt(1 + N)))
for K in (0.0, 0.04, 0.07, 0.10, 0.14):
    b = []
    for lo, hi in ((0, 1), (1, 2), (2, 4), (4, 8), (8, 20), (20, 1e9)):
        g = [r[1] / (1 - K / math.sqrt(1 + r[0])) for r in rows if lo <= r[0] < hi]
        if len(g) >= 30: b.append(med(g))
    print(f"cut K = {K:.2f}: next / value by bucket " + " ".join(f"{x:.2f}" for x in b))
same = [abs(math.log(r[2])) for r in rows if r[3] <= 6]
print(f"two identical sales within 6 hours of each other ({len(same)}): typical gap {med(same):.0%}; a quarter differ by over {sorted(same)[3 * len(same) // 4]:.0%}")
