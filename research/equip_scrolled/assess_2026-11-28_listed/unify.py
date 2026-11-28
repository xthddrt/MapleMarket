"""Walk-forward: the current equipment valuation chain (equip_feed.price) against one combined formula, each predicting
the next identical sale's price from what was known before it."""
import sys, math, bisect, random
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
random.seed(0)
H = 3 * DAY
def wmed(y, w):
    o = sorted(zip(y, w)); tot = sum(w); acc = 0
    for v, x in o:
        acc += x
        if acc >= tot / 2: return v
res = collections.defaultdict(list)
for iid in G:
    for k, g in G[iid].items():
        sa = g["sales"]
        if len(sa) < 6: continue
        stn = []
        for ser, sight in g["copies"].items():
            if ser.startswith("?"): continue
            for (seller, first, last, p0, p1, n) in stints(sight):
                sold = next((s[0] for s in sa if s[3] == ser and s[2] == seller and first - 3600 <= s[0] <= last + 3 * DAY), None)
                stn.append((ser, seller, first, last, p1, sold))
        idx = list(range(3, len(sa)))
        for j in (random.sample(idx, 60) if len(idx) > 60 else idx):
            t, y, seller, ser = sa[j]
            prev = [s for s in sa[:j] if s[0] < t - 60]
            if len(prev) < 3: continue
            asks = [[p, sl, sr] for sr, sl, f, l, p, sold in stn if f <= t <= l + 0.5 * DAY and (sold is None or sold > t) and not (sr == ser and sl == seller)]
            stood = [[p, sl, sr] for sr, sl, f, l, p, sold in stn if f <= t and l >= t - 3 * DAY and (sold is None or sold > t) and not (sr == ser and sl == seller)]
            grp = {"s": [[p, sl, sr or "", tt * 1000] for tt, p, sl, sr in prev[-20:]], "a": asks, "w": stood}
            cur = EF.price(grp, None, None, now_ms=t * 1000)
            if cur is None: continue
            # the combined formula: sales weighted by age (half-life 3 days); the weights' sum is the demand
            w = [0.5 ** ((t - s[0]) / H) for s in prev]
            ne = sum(w)
            V0 = 10 ** wmed([math.log10(s[1]) for s in prev], w)
            V = V0 * (1 - EF.DEMAND_K / math.sqrt(1 + ne))
            offers = [p for p, _, _ in stood if p > EF.share(V) * V]
            P = min([V] + offers)
            n7 = sum(1 for s in prev if s[0] > t - 7 * DAY)
            lab = "0-2" if n7 <= 2 else "3-9" if n7 <= 9 else "10+"
            for name, pred in (("current: fair used", cur["fair_used"]), ("current: sell (list base)", cur["sell"]), ("raw weighted median", cur["raw"]["fair"]),
                               ("combined: sales by age x demand", V), ("combined + cheapest standing offer", P)):
                res[(lab, name)].append(y / pred); res[("all", name)].append(y / pred)
print(f"{'identical sales in 7 d':22s} {'value':36s} {'sales':>6s} {'next sale / value':>17s} {'typical miss':>12s} {'sold under 0.7x':>15s}")
for lab in ("0-2", "3-9", "10+", "all"):
    for name in ("raw weighted median", "current: sell (list base)", "current: fair used", "combined: sales by age x demand", "combined + cheapest standing offer"):
        r = res[(lab, name)]
        if not r: continue
        print(f"{lab:22s} {name:36s} {len(r):6d} {st.median(r):17.2f} {st.median(abs(math.log(x)) for x in r):12.0%} {sum(x < 0.7 for x in r)/len(r):15.0%}")
