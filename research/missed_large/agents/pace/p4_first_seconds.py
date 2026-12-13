# (4) Are deals gone at once? (a) share read unsold by the time since we last saw the spot closed, per period;
# (b) a two-part life (share p gone at once, the rest lives L) with ranges; (c) what the buyer loses in its ~10 s;
# (d) sold while the buyer was inside, and who else was inside (counts only).
import sys, json, math, collections, statistics as st
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large/agents/pace"); from pc import *
X = [d for d in load() if d["t"] >= ts("2026-12-06T06:00:00Z")]
def period(d):
    if d.get("win") == "crawls_1209": return "12-08/09 day (15)"
    if d.get("win") == "crawls_25h": return "12-12/13 before (17)" if d["t"] < RAMP0 else "12-13 ramp" if d["t"] < RAMP1 else "12-13 after (25)"
    return None
W = []
for d in X:
    p = period(d)
    if not p: continue
    if d["cls"] == "set-up seen" and d.get("unread"): g = d["t_read"] - max(d["unread"])
    elif d["cls"] == "new since the last visit" and d.get("t_prev_visit"): g = d["t_read"] - d["t_prev_visit"]
    else: g = None
    d["per"] = p; d["gap"] = g / 60 if g is not None else None; W.append(d)
pers = ["12-08/09 day (15)", "12-12/13 before (17)", "12-13 ramp", "12-13 after (25)"]
print("deals inside the visit-history days:", len(W), "| with a known gap:", sum(d["gap"] is not None for d in W))
print("\nA. PER PERIOD: deals at a shop's first read | class | n | read unsold | median gap since the spot was last seen closed / the room's visit before (min)")
for p in pers:
    for c in ("set-up seen", "new since the last visit", "both"):
        q = [d for d in W if d["per"] == p and (c == "both" or d["cls"] == c) and d["gap"] is not None]
        if not q: continue
        b = [d for d in q if d["big"]]; gs = sorted(d["gap"] for d in q)
        print(f"   {p:22s} {c:24s} n {len(q):4d} {pct(wilson(sum(d['unsold'] for d in q), len(q)))} | large n {len(b):3d} {pct(wilson(sum(d['unsold'] for d in b), len(b))) if b else '   -'} | gap median {gs[len(gs)//2]:.1f}, 25-75% {gs[len(gs)//4]:.1f}-{gs[3*len(gs)//4]:.1f}")
B = [(0, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 5), (5, 8), (8, 1e9)]
def bins(q):
    out = []
    for a, b in B:
        r = [d for d in q if a <= d["gap"] < b]; w = wilson(sum(d["unsold"] for d in r), len(r))
        out.append(f"{a:g}-{b if b < 1e8 else '+':<3}: {len(r):3d} " + (f"{100*w[0]:3.0f}% ({100*w[1]:.0f}-{100*w[2]:.0f})" if r else "  -"))
    return " | ".join(out)
print("\n   read unsold by the gap (min): n, share (95% range)")
for nm, sel in (("all sizes", lambda d: True), ("large", lambda d: d["big"]), ("under 250k", lambda d: not d["big"])):
    for p in pers + [None]:
        q = [d for d in W if (p is None or d["per"] == p) and d["gap"] is not None and sel(d)]
        if len(q) >= 8: print(f"   {nm:10s} {(p or 'all periods'):22s} {bins(q)}")
    for c in ("set-up seen", "new since the last visit"):
        q = [d for d in W if d["cls"] == c and d["gap"] is not None and sel(d)]
        print(f"   {nm:10s} {('all, ' + c)[:22]:22s} {bins(q)}")
# (b) two-part life
def P(g, p, L): g = max(g, 0.2); return min(max((1 - p) * (L / g) * (1 - math.exp(-g / L)), 1e-6), 1 - 1e-6)
def LL(q, p, L): return sum(math.log(P(d["gap"], p, L)) if d["unsold"] else math.log(1 - P(d["gap"], p, L)) for d in q)
PS = [i / 20 for i in range(0, 18)]; LS = (0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 12, 20, 40, 100)
print("\nB. TWO-PART LIFE: a share p is gone at once, the rest lives L min (opening anywhere in the gap). Best fit; the range of p that fits about as well (within 1.92 of the best log-likelihood, any L); the best plain life (p = 0) and how much worse it fits")
for nm, sel in (("12-08/09 day, all", lambda d: d["per"] == pers[0]), ("12-12/13 before, all", lambda d: d["per"] == pers[1]), ("12-13 after, all", lambda d: d["per"] == pers[3]),
                ("12-12/13 whole day, all", lambda d: d["per"] != pers[0]), ("both days, all", lambda d: True), ("both days, large", lambda d: d["big"]), ("both days, under 250k", lambda d: not d["big"]),
                ("both days, set-up seen", lambda d: d["cls"] == "set-up seen"), ("both days, new since last visit", lambda d: d["cls"] == "new since the last visit")):
    q = [d for d in W if d["gap"] is not None and d["gap"] < 30 and sel(d)]
    if len(q) < 15: continue
    grid = {(p, L): LL(q, p, L) for p in PS for L in LS}; (bp, bL), bll = max(grid.items(), key=lambda kv: kv[1])
    ok = [p for p in PS if max(grid[(p, L)] for L in LS) >= bll - 1.92]; l0, L0 = max((grid[(0, L)], L) for L in LS)
    lmax = {p: max(LS, key=lambda L: grid[(p, L)]) for p in (0, 0.2, 0.4)}
    print(f"   {nm:32s} n {len(q):4d} unsold {100*sum(d['unsold'] for d in q)/len(q):3.0f}%: p {bp:.2f}, L {bL:g} | p range {min(ok):.2f}-{max(ok):.2f} | plain life {L0:g} min (worse by {bll-l0:.1f}) | best L at p 0 / 0.2 / 0.4: {lmax[0]:g} / {lmax[0.2]:g} / {lmax[0.4]:g}")
# (c) the buyer's ~10 s
O = [d for d in X if d["unsold"]]
print(f"\nC. THE BUYER'S TRIP (orders 12-06 .. 12-13, crash stars and skipped out): {len(O)}")
print("   entered time known by outcome:", {k: f"{sum(1 for d in O if d['outcome']==k and d.get('entered'))}/{n}" for k, n in collections.Counter(d["outcome"] for d in O).most_common(8)})
def fate(d):
    o = d["outcome"]
    return "bought" if o == "bought" else "sold" if ("sold_before" in o or "sold_inside" in o or "sold before" in (d.get("result") or "").lower()) else "gone" if ("no_shop" in o or "gone" in o or "relisted" in o or "full" in o) else "other"
for d in O:
    d["fate"] = fate(d); e = d.get("entered") or d.get("bought") or d.get("done"); d["dt"] = (e - d["t"]) if e else None
T = [d for d in O if d["fate"] != "other" and d["dt"] is not None and 0 <= d["dt"] < 3600]
def hz(q):
    n = len(q); s = sum(d["fate"] == "sold" for d in q); g = sum(d["fate"] == "gone" for d in q); dts = sorted(d["dt"] for d in q); med = dts[n // 2]
    w = wilson(s, n); L = -med / math.log(1 - s / n) / 60 if 0 < s < n else float("nan")
    Llo = -med / math.log(1 - w[2]) / 60 if w[2] < 1 else 0; Lhi = -med / math.log(1 - w[1]) / 60 if w[1] > 0 else float("inf")
    return f"n {n:4d}, read -> inside median {med:4.1f} s | sold to someone else {s:3d} = {100*w[0]:4.1f}% ({100*w[1]:.1f}-{100*w[2]:.1f}) | shop/offer gone {g:3d} = {100*g/n:4.1f}% | implied life of a deal we read unsold: {L:4.1f} min ({Llo:.1f}-{Lhi:.1f})"
print("   all sizes:  " + hz(T)); print("   large:      " + hz([d for d in T if d["big"]])); print("   under 250k: " + hz([d for d in T if not d["big"]]))
for lo, hi in ((0, 8), (8, 11), (11, 15), (15, 25), (25, 60), (60, 3600)):
    q = [d for d in T if lo <= d["dt"] < hi]
    if len(q) >= 20: print(f"   read -> inside {lo:2d}-{hi:<4d} s: " + hz(q))
print("   per day:")
for day in sorted({d["day"] for d in T}): print(f"     {day}: " + hz([d for d in T if d["day"] == day]))
print("   by depth (price / fair):")
for nm, sel in (("under 0.25", lambda x: x < .25), ("0.25-0.5", lambda x: .25 <= x < .5), ("0.5+", lambda x: x >= .5)):
    q = [d for d in T if d.get("fair") and sel(d["each"] / d["fair"])]; print(f"     {nm:10s}: " + hz(q))
print("   by how fresh the shop was at our read (visit-history days; gap = min since the spot was last seen closed):")
for lo, hi in ((0, 2.5), (2.5, 3.5), (3.5, 5), (5, 1e9)):
    q = [d for d in T if d.get("gap") is not None and lo <= d["gap"] < hi]
    if len(q) >= 10: print(f"     gap {lo:g}-{hi if hi < 1e8 else '+'}: " + hz(q))
# (d) sold while inside; who else was inside
V = {v["order_id"]: v for v in json.load(open(D + "order_verdicts.json"))}
def others(v):
    o = v.get("others")
    if isinstance(o, str):
        try: o = json.loads(o)
        except Exception: o = [o] if o else []
    return list(o or [])
rows = [(d, V[d["id"]]) for d in O if d["id"] in V]
print(f"\nD. INSIDE THE SHOP (orders with a packet verdict: {len(rows)})")
sa = sorted(v["sold_after_s"] for d, v in rows if v["verdict"] == "sold_inside" and v.get("sold_after_s") is not None)
print(f"   sold while our buyer was inside: {sum(1 for d, v in rows if v['verdict']=='sold_inside')} ; seconds after we came in: {[round(x, 1) for x in sa]}")
sb = [(d, v) for d, v in rows if v["verdict"] == "sold_before"]
print("   'sold_before' detail texts (start):", collections.Counter((v.get("detail") or "")[:30] for d, v in sb).most_common(5))
have = [(d, v, others(v)) for d, v in rows if v["verdict"] in ("bought", "sold_before", "sold_inside", "not_bought_inside", "full")]
print(f"   visits where the buyer saw the shop: {len(have)}; the 'others' field filled: {sum(1 for d, v, o in have if v.get('others') is not None)}")
for nm, sel in (("bought", lambda d, v: v["verdict"] == "bought"), ("sold before the buyer got in", lambda d, v: v["verdict"] == "sold_before"), ("sold while inside", lambda d, v: v["verdict"] == "sold_inside"),
                ("large, any of the three", lambda d, v: d["big"]), ("under 250k, any", lambda d, v: not d["big"])):
    q = [(d, v, o) for d, v, o in have if sel(d, v)]
    if q:
        w = wilson(sum(1 for d, v, o in q if o), len(q)); print(f"     {nm:30s} n {len(q):4d}: someone else inside {pct(w)}, mean others {sum(len(o) for d, v, o in q)/len(q):.2f}, 2+ others {100*sum(1 for d, v, o in q if len(o) >= 2)/len(q):.0f}%")
print("   per day: share of buyer visits with someone else inside | mean others")
for day in sorted({d["day"] for d, v, o in have}):
    q = [(d, v, o) for d, v, o in have if d["day"] == day]; print(f"     {day}: n {len(q):4d} {pct(wilson(sum(1 for d, v, o in q if o), len(q)))} | {sum(len(o) for d, v, o in q)/len(q):.2f}")
c = collections.Counter(n for d, v, o in have for n in set(map(str, o)))
tot = len(have); top = c.most_common(10)
print(f"   distinct other visitors: {len(c)}; seen once only: {sum(1 for n, k in c.items() if k == 1)}; the 10 most frequent were in {[k for n, k in top]} of our {tot} visits")
for i, (n, k) in enumerate(top[:5]):
    q = [(d, v) for d, v, o in have if n in map(str, o)]
    print(f"     visitor #{i+1}: {k} visits, {len({d['channel'] for d, v in q})} channels, {len({d['day'] for d, v in q})} days, deals lost to someone in {sum(1 for d, v in q if v['verdict'] in ('sold_before','sold_inside'))} of them, large deals {sum(1 for d, v in q if d['big'])}")
lost = [(d, v, o) for d, v, o in have if v["verdict"] in ("sold_before", "sold_inside")]
cl = collections.Counter(n for d, v, o in lost for n in set(map(str, o)))
print(f"   lost visits (sold to someone else) with someone still inside: {sum(1 for d, v, o in lost if o)} of {len(lost)}; distinct names there {len(cl)}; the most frequent name was at {cl.most_common(1)[0][1] if cl else 0} lost deals; names at 2+ lost deals: {sum(1 for n, k in cl.items() if k >= 2)}")
