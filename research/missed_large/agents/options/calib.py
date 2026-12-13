# Calibrate the deal life: the replay of what the fleet really did must give the real share of deals read unsold.
# Set-up-seen shops: opening uniform between the last closed sighting and the read. Shops never seen closed: between
# the room's visit before and the read (uniform, and a late-skewed variant). Large (250k+) and small apart.
import sys, json, math, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large/agents/options"); from rp import *
G = collections.defaultdict(list)             # (class, period index) -> gaps of every read new instance
DL = collections.defaultdict(list)            # (class, size, period index) -> [(gap, read unsold, ep, bought)]
for pi, (pn, name, a, b) in enumerate(PERIODS):
    for r in load(name)["rows"]:
        g = gap(r)
        if g is None or (a and r[FR] < a) or (b and r[FR] >= b): continue
        G[(r[CLS], pi)].append(g)
        for x in r[DEALS]:
            if ok(x) and first(x): DL[(r[CLS], "L" if x[1] >= BIG else "s", pi)].append((g, x[0] == "order", x[1], x[2] == "bought"))
def pool(cls, size, pis=(0, 1, 2)): return [x for pi in pis for x in DL[(cls, size, pi)]]
def share(rows): return sum(x[1] for x in rows) / max(len(rows), 1)
print("REAL: deals found at a shop's first read (crash stars, skipped, thin history out): n, read unsold, of the unsold bought")
for cls, cn in (("S", "set-up seen"), ("N", "never seen closed")):
    for size, sn in (("L", "250k+"), ("s", "under 250k")):
        out = []
        for pis, nm in (((0,), "12-08"), ((1,), "12-12 (17)"), ((2,), "12-13 (26)"), ((0, 1, 2), "all")):
            r = pool(cls, size, pis); out.append(f"{nm}: {len(r):3d} {100*share(r):3.0f}% {100*sum(x[3] for x in r)/max(sum(x[1] for x in r),1):3.0f}%")
        r = pool(cls, size); print(f"  {cn:18s} {sn:10s} " + " | ".join(out) + f" | mean profit {sum(x[2] for x in r)/len(r)/1e3:.0f}k, of the ones sold before the read {sum(x[2] for x in r if not x[1])/max(sum(1 for x in r if not x[1]),1)/1e3:.0f}k")
print("\ngaps (min) of the deals vs of every new shop: median, 25-75%")
qq = lambda v, p: sorted(v)[int(p * (len(v) - 1))] / 60
for cls in "SN":
    allg = [g for pi in range(3) for g in G[(cls, pi)]]
    for size in "Ls":
        d = [x[0] for x in pool(cls, size)]
        print(f"  {cls} {size}: deals {qq(d, .5):.1f} ({qq(d, .25):.1f}-{qq(d, .75):.1f}) n {len(d)} | all shops {qq(allg, .5):.1f} ({qq(allg, .25):.1f}-{qq(allg, .75):.1f}) n {len(allg)}")
# --- model share on the real deals' own gaps (the replay of the fleet): mean of (1 - p0) * c(gap, L)
def model(rows, L, p0=0.0, k=1): return (1 - p0) * sum(c_late(x[0], L, k) for x in rows) / max(len(rows), 1)
MODELS = {}
for size, sn in (("L", "250k+"), ("s", "under 250k")):
    S = pool("S", size); N = pool("N", size); n = len(S); p = share(S); se = math.sqrt(p * (1 - p) / n)
    print(f"\n== {sn}: set-up seen, real read unsold {100*p:.0f}% (n {n}; 90% range {100*(p-1.645*se):.0f}-{100*(p+1.645*se):.0f}%)")
    fit = solve(lambda L: model(S, L), p); lo_ = solve(lambda L: model(S, L), p - 1.645 * se); hi_ = solve(lambda L: model(S, L), p + 1.645 * se)
    print(f"   plain life that reproduces it: {fit/60:.2f} min (90% range {lo_/60:.2f} to {hi_/60:.2f} min)")
    for L in (60, 90, 120, 180, 240, 300, 420): print(f"     plain life {L/60:g} min -> the replay reads unsold {100*model(S, L):.0f}%")
    ms = [("plain, short", lo_, 0.0), ("plain, fitted", fit, 0.0), ("plain, long", hi_, 0.0)]
    for p0 in (0.25, 0.4, 0.5):
        L = solve(lambda L: model(S, L, p0), p)
        print(f"   {100*p0:.0f}% gone at once -> the rest lives {L/60:.1f} min" if L else f"   {100*p0:.0f}% gone at once: cannot reproduce {100*p:.0f}% (too many gone)")
        if L: ms.append((f"{100*p0:.0f}% gone at once", L, p0))
    # shops never seen closed, with the set-up-seen life: uniform opening, then the late skew that reproduces them
    pn = share(N); print(f"   never seen closed: real {100*pn:.0f}% (n {len(N)}); the fitted life with a uniform opening gives {100*model(N, fit):.0f}%; late-skew k that reproduces it: ", end="")
    ks = [(abs(model(N, fit, 0, k) - pn), k) for k in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8)]; print(min(ks)[1], {k: f"{100*model(N, fit, 0, k):.0f}%" for _, k in ks})
    # by gap bins (set-up seen): real vs each model
    print("   set-up seen by minutes since the last closed sighting: n, real | " + " | ".join(m[0] for m in ms))
    for a, b in ((0, 2.5), (2.5, 3.5), (3.5, 4.25), (4.25, 5), (5, 8), (8, 1e9)):
        r = [x for x in S if a * 60 <= x[0] < b * 60]
        if r: print(f"     {a:g}-{b if b < 1e8 else '':<5} {len(r):4d} {100*share(r):3.0f}% | " + " | ".join(f"{100*model(r, L, p0):3.0f}%" for _, L, p0 in ms))
    # log-likelihood of each model on the set-up-seen deals (a flat table = the data cannot tell them apart)
    def ll(L, p0):
        s = 0.0
        for x in S:
            c = min(max((1 - p0) * c_uni(x[0], L), 1e-6), 1 - 1e-6); s += math.log(c if x[1] else 1 - c)
        return s
    print("   log-likelihood:", {m[0]: round(ll(m[1], m[2]), 1) for m in ms})
    MODELS[size] = [(nm, round(L, 1), p0) for nm, L, p0 in ms]
# --- the buyer's trip as a second look at the life: orders read unsold, lost to a sale by the delay read -> inside
deals = json.load(open(D + "deals.json"))
crash = lambda d: d["kind"] == "stars" and ts("2026-12-08T18:00:00Z") <= d["t"] <= ts("2026-12-09T18:00:00Z")
O = [d for d in deals if d["src"] == "order" and not crash(d) and d["outcome"] != "skipped" and d["t"] >= ts("2026-12-05T00:00:00Z")]
print(f"\nBUYER'S TRIP (orders since 12-05, crash stars and skipped out): {len(O)}")
print("  outcomes:", collections.Counter(d["outcome"] for d in O).most_common(12))
sold = lambda d: d["outcome"] in ("missed: sold_before", "missed: sold_inside")
for nm, rows in (("under 250k", [d for d in O if d["ep"] < BIG]), ("250k+", [d for d in O if d["ep"] >= BIG])):
    T = []
    for d in rows:
        e = d.get("entered") or d.get("bought")
        if d["outcome"] == "bought" or sold(d):
            T.append(((e - d["t"]) if e and d["t"] else None, sold(d)))
    kn = [x for x in T if x[0] is not None and 0 < x[0] < 3600]; un = [x for x in T if x[0] is None or not 0 < x[0] < 3600]
    print(f"  {nm}: bought or lost to a sale {len(T)}, lost to a sale {sum(x[1] for x in T)} ({100*sum(x[1] for x in T)/len(T):.1f}%); with a known delay {len(kn)} (lost {sum(x[1] for x in kn)}), without {len(un)} (lost {sum(x[1] for x in un)})")
    for a, b in ((0, 8), (8, 10), (10, 12), (12, 16), (16, 30), (30, 3600)):
        r = [x for x in kn if a <= x[0] < b]
        if r: print(f"     delay {a}-{b} s: n {len(r):4d}, lost to a sale {100*sum(x[1] for x in r)/len(r):4.1f}%, mean delay {sum(x[0] for x in r)/len(r):.0f} s")
    if kn:
        tot = sum(x[1] for x in T) * len(kn) / len(T)                    # (the losses without a delay spread over all)
        L = solve(lambda L: -sum(1 - math.exp(-x[0] / L) for x in kn), -tot)
        print(f"     life after our read that gives this loss on these delays: {L/60:.1f} min" if L else "     no life fits")
json.dump(MODELS, open(OUT + "models.json", "w"))
print("\nmodels written:", MODELS)
