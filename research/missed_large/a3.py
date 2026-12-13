# How fast do deals die after their shop opens? Deals found at a shop's first read, inside the two days with room-visit
# history: read unsold (ordered) or already sold (no order), by the time since we last looked at that spot.
import sys, json, collections, math
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
deals = json.load(open(D + "deals.json"))
crash = lambda d: d["kind"] == "stars" and ts("2026-12-08T18:00:00Z") <= d["t"] <= ts("2026-12-09T18:00:00Z")
X = []
for d in deals:
    if not d["win"] or crash(d) or d["outcome"] == "skipped" or "thin" in d["outcome"] or "fewer" in d["outcome"] or "NX item" in d["outcome"]: continue
    if d["cls"] == "set-up seen": gap = d["t_read"] - max(d["unread"])
    elif d["cls"] == "new since the last visit" and d.get("t_prev_visit"): gap = d["t_read"] - d["t_prev_visit"]
    else: gap = None
    X.append((d["win"], d["cls"], gap, d["src"] == "order", d["ep"], d))
print("deals inside the two days:", len(X), collections.Counter((w, c) for w, c, *_ in X).most_common())
def line(rows):
    n = len(rows); c = sum(1 for r in rows if r[3]); m = sum(r[4] for r in rows); mc = sum(r[4] for r in rows if r[3])
    return f"{n:4d} deals, read unsold {100*c/max(n,1):3.0f}% ({100*mc/max(m,1):3.0f}% of {m/1e6:5.1f}M)"
for w in ("crawls_1209", "crawls_25h"):
    print(f"\n== {w}")
    for cls in ("set-up seen", "new since the last visit", "known shop", "edge", "not listed"):
        r = [x for x in X if x[0] == w and x[1] == cls]
        if r: print(f"  {cls:26s} all sizes {line(r)} | 250k+ {line([x for x in r if x[4] >= BIG])}")
B = [(0, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 5), (5, 8), (8, 1e9)]
for title, sel in (("SET-UP SEEN, by minutes since the last sighting of it closed", lambda x: x[1] == "set-up seen"),
                   ("NEW SINCE THE LAST VISIT, by minutes since the room's visit before", lambda x: x[1] == "new since the last visit")):
    print("\n" + title)
    for w in ("crawls_1209", "crawls_25h", None):
        for big in (False, True):
            r = [x for x in X if sel(x) and x[2] is not None and (w is None or x[0] == w) and (x[4] >= BIG) == big]
            out = []
            for a, b in B:
                q = [x for x in r if a * 60 <= x[2] < b * 60]
                out.append(f"{a:g}-{b if b < 1e8 else '':<3}: {len(q):3d} {100*sum(1 for x in q if x[3])/len(q):3.0f}%" if q else f"{a:g}-{b if b < 1e8 else '':<3}:   0   - ")
            print(f"  {(w or 'both days')[:11]:11s} {'250k+' if big else 'under'}: " + " | ".join(out))
# a two-part life: a share p is gone at once (someone waiting at the shop), the rest lives L minutes; the shop opens anywhere in the gap
def fit(rows):
    best = None
    for p in [i / 20 for i in range(0, 17)]:
        for L in (0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 20, 40):
            ll = 0.0
            for x in rows:
                g = max(x[2] / 60, 0.2); c = (1 - p) * (L / g) * (1 - math.exp(-g / L)); c = min(max(c, 1e-6), 1 - 1e-6)
                ll += math.log(c) if x[3] else math.log(1 - c)
            if best is None or ll > best[0]: best = (ll, p, L)
    one = max(((sum(math.log(min(max((L / max(x[2] / 60, 0.2)) * (1 - math.exp(-max(x[2] / 60, 0.2) / L)), 1e-6), 1 - 1e-6)) if x[3]
                     else math.log(1 - min(max((L / max(x[2] / 60, 0.2)) * (1 - math.exp(-max(x[2] / 60, 0.2) / L)), 1e-6), 1 - 1e-6)) for x in rows), L)
               for L in (0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 20, 40)), key=lambda t: t[0])
    return best, one
print("\nfit (gone-at-once share p, life L min of the rest) vs one plain life:")
for name, sel in (("set-up seen, all", lambda x: x[1] == "set-up seen"), ("set-up seen, 250k+", lambda x: x[1] == "set-up seen" and x[4] >= BIG),
                  ("set-up seen, under 250k", lambda x: x[1] == "set-up seen" and x[4] < BIG), ("set-up seen, 12-13 day", lambda x: x[1] == "set-up seen" and x[0] == "crawls_25h"),
                  ("set-up seen, 12-08 day", lambda x: x[1] == "set-up seen" and x[0] == "crawls_1209"), ("new since last visit, all", lambda x: x[1] == "new since the last visit")):
    r = [x for x in X if sel(x) and x[2] is not None and x[2] < 1800]
    (ll, p, L), (ll1, L1) = fit(r)
    print(f"  {name:26s} n {len(r):4d}: p {p:.2f}, L {L:g} min (logL {ll:.1f}) | plain life {L1:g} min (logL {ll1:.1f})")
# the buyer's side: of the deals read unsold, how many were still there when the buyer came
O = [d for d in deals if d["src"] == "order" and not crash(d) and d["t"] >= ts("2026-12-06T19:25:00Z") and d["outcome"] != "skipped"]
for nm, r in (("all sizes", O), ("250k+", [d for d in O if d["ep"] >= BIG])):
    tr = sorted((d["entered"] or d["bought"]) - d["t"] for d in r if (d["entered"] or d["bought"]) and d["t"])
    lost = [d for d in r if d["outcome"] != "bought"]
    print(f"\nordered {nm}: {len(r)}, lost {len(lost)} ({100*len(lost)/len(r):.0f}%); read -> buyer inside/bought: median {tr[len(tr)//2]:.0f} s, 25%-75% {tr[len(tr)//4]:.0f}-{tr[3*len(tr)//4]:.0f} s, 90% {tr[int(.9*len(tr))]:.0f} s (n {len(tr)})")
