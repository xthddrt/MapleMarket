import sys, bisect
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
# a new identical listing: sold within 1 / 3 days, by the group's identical sales in the 7 days before it was listed and
# where its price stood (cheapest / not)
out = collections.defaultdict(lambda: [0, 0, 0])
B = [(0, 0, "0"), (1, 2, "1-2"), (3, 6, "3-6"), (7, 20, "7-20"), (21, 9999, "21+")]
for iid in G:
    for k, g in G[iid].items():
        ts = [s[0] for s in g["sales"]]
        st_all = [(ser, x) for ser, sight in g["copies"].items() for x in stints(sight) if not ser.startswith("?")]
        for ser, x in st_all:
            if x[1] > END - 3 * DAY or x[1] < min(T(r[7]) for r in d["listings"][:1]) + 7 * DAY or x[0] == "Brahma": continue
            n7 = bisect.bisect_left(ts, x[1]) - bisect.bisect_left(ts, x[1] - 7 * DAY)
            live = [y[4] for s2, y in st_all if s2 != ser and y[1] <= x[1] <= y[2] + 0.5 * DAY]
            pos = "alone" if not live else "cheapest" if x[3] <= min(live) else "not cheapest"
            sale = next((s for s in g["sales"] if s[3] == ser and s[2] == x[0] and x[1] - 3600 <= s[0] <= x[2] + 3 * DAY), None)
            lab = next(l for lo, hi, l in B if lo <= n7 <= hi)
            a = out[(lab, pos)]
            a[0] += 1
            if sale and sale[0] - x[1] <= DAY: a[1] += 1
            if sale and sale[0] - x[1] <= 3 * DAY: a[2] += 1
print(f"{'identical sales, 7 d before':28s} {'price':13s} {'listings':>8s} {'sold in 1 d':>11s} {'in 3 d':>7s}")
for lo, hi, lab in B:
    for pos in ("alone", "cheapest", "not cheapest"):
        a = out[(lab, pos)]
        if a[0] >= 20: print(f"{lab:28s} {pos:13s} {a[0]:8d} {a[1]/a[0]:11.0%} {a[2]/a[0]:7.0%}")
