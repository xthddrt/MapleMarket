import sys
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
# at each sale of an identical copy: where its price stood among the identical copies on offer then
rows = []
for iid in G:
    for k, g in G[iid].items():
        if len(g["sales"]) < 3: continue
        st_all = [(ser, x) for ser, sight in g["copies"].items() for x in stints(sight)]
        for t, p, seller, ser in g["sales"]:
            live = [x[4] for s2, x in st_all if x[1] <= t <= x[2] + 0.5 * DAY and not (s2 == ser and x[0] == seller)]
            if len(live) < 2: continue
            cheaper = sum(1 for q in live if q < p)
            rows.append((len(live), cheaper, p / min(live), p / st.median(live)))
n = len(rows)
print(f"sales of an identical copy with 2+ other identical copies on offer: {n}")
print(f"  the sold copy was the cheapest: {sum(r[1] == 0 for r in rows)/n:.0%}; cheapest or 2nd: {sum(r[1] <= 1 for r in rows)/n:.0%}; in the cheaper half: {sum(r[1] < r[0]/2 for r in rows)/n:.0%}")
print(f"  sale price / cheapest other offer: median {st.median(r[2] for r in rows):.2f}; / median other offer: {st.median(r[3] for r in rows):.2f}")
for lo, hi in ((2, 3), (4, 7), (8, 15), (16, 999)):
    g = [r for r in rows if lo <= r[0] <= hi]
    if g: print(f"  with {lo}-{hi} others on offer ({len(g)} sales): cheapest {sum(r[1] == 0 for r in g)/len(g):.0%}, cheaper half {sum(r[1] < r[0]/2 for r in g)/len(g):.0%}, price / median offer {st.median(r[3] for r in g):.2f}")
# chance a listing sells within 1 and 3 days by its price rank when it was first listed
out = collections.defaultdict(lambda: [0, 0, 0])
for iid in G:
    for k, g in G[iid].items():
        if len(g["sales"]) < 3: continue
        st_all = [(ser, x) for ser, sight in g["copies"].items() for x in stints(sight) if not ser.startswith("?")]
        for ser, x in st_all:
            if x[1] > END - 3 * DAY or x[0] == "Brahma": continue
            live = [y[4] for s2, y in st_all if s2 != ser and y[1] <= x[1] <= y[2] + 0.5 * DAY]
            if len(live) < 2: continue
            cheaper = sum(1 for q in live if q < x[3])
            b = "cheapest" if cheaper == 0 else "cheaper half" if cheaper < len(live) / 2 else "dearer half"
            sale = next((s for s in g["sales"] if s[3] == ser and s[2] == x[0] and x[1] - 3600 <= s[0] <= x[2] + 3 * DAY), None)
            out[b][0] += 1
            if sale and sale[0] - x[1] <= DAY: out[b][1] += 1
            if sale and sale[0] - x[1] <= 3 * DAY: out[b][2] += 1
print("a new identical listing by where its price stood on its first day (2+ others on offer):")
for b in ("cheapest", "cheaper half", "dearer half"):
    a = out[b]
    if a[0]: print(f"  {b:13s}: {a[0]:5d} listings, sold within 1 day {a[1]/a[0]:.0%}, within 3 days {a[2]/a[0]:.0%}")
