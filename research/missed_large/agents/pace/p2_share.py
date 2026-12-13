# (2) Share of deals read unsold before and after the fleet grew (12-13 00:30-03:30 CST ramp left out), large and all
# sizes, by count and by mesos, with ranges; the earlier model's prediction; how many more days are needed to tell.
import sys, json, math, collections, statistics as st
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large/agents/pace"); from pc import *
X = load(); hours = {int(h): v for h, v in json.load(open(OUT + "hours.json"))["hours"].items()}
raw = json.load(open(D + "deals.json"))
print("orders by purpose:", collections.Counter(d.get("purpose") for d in raw if d["src"] == "order").most_common(6))
sk = [d for d in raw if d["outcome"] == "skipped" and d["t"] >= ts("2026-12-05T18:00:00Z")]
print("skipped orders since 12-05 by day:", sorted(collections.Counter(cst(d["t"], "%m-%d") for d in sk).items()))
print("their reasons:", collections.Counter((d.get("result") or "")[:48] for d in sk).most_common(6))
print("large skipped:", sum(1 for d in sk if d["ep"] >= BIG))
def per(name, lo, hi, hsel=None):
    r = [d for d in X if lo <= d["t"] < hi and (hsel is None or hsel(d))]; return name, r
A0, A1 = ts("2026-12-13T09:30:00Z"), NOW
clock = lambda d: 3.5 <= (d["t"] - 6 * 3600) % 86400 / 3600 < 13.42
P = [per("AFTER: 12-13 03:30-13:23, ~25 scrapers", A0, A1),
     per("ramp 12-13 00:30-03:30 (17 -> 25)", RAMP0, RAMP1),
     per("BEFORE a: 12-12 13:20 - 12-13 00:30, 17", ts("2026-12-12T19:20:00Z"), RAMP0),
     per("BEFORE b: 12-12 03:30-13:23 (same clock hours)", ts("2026-12-12T09:30:00Z"), ts("2026-12-12T19:23:00Z")),
     per("BEFORE c: 12-10 00:00 - 12-13 00:30, 15-17", ts("2026-12-10T06:00:00Z"), RAMP0),
     per("BEFORE d: same, clock hours 03:30-13:23 only", ts("2026-12-10T06:00:00Z"), RAMP0, clock),
     per("BEFORE e: 12-06 00:00 - 12-13 00:30 (crash stars out)", ts("2026-12-06T06:00:00Z"), RAMP0),
     per("BEFORE f: same, clock hours 03:30-13:23 only", ts("2026-12-06T06:00:00Z"), RAMP0, clock)]
def effn(r): return st.mean(hours[d["h"]]["eff"] for d in r if d["h"] in hours) if r else float("nan")
print("\nSHARE READ UNSOLD (an order went out) with 95% ranges; and share BOUGHT")
print("period | scrapers active (deal-weighted) | ALL SIZES n, M | unsold by count | by mesos | bought by count | by mesos || LARGE n, M | unsold by count | by mesos | bought by count | by mesos")
for name, r in P:
    b = [d for d in r if d["big"]]
    f = lambda q: f"{len(q):4d} {sum(d['ep'] for d in q)/1e6:6.1f}M | {pct(wilson(sum(d['unsold'] for d in q), len(q)))} | {pct(boot_share(q, 'unsold'))} | {pct(wilson(sum(d['got'] for d in q), len(q)))} | {pct(boot_share(q, 'got'))}"
    print(f"{name:52s} {effn(r):4.1f} | {f(r)} || {f(b)}")
# two-proportion tests: AFTER vs each BEFORE
def ztest(k1, n1, k2, n2):
    p = (k1 + k2) / (n1 + n2); se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)); z = (k1 / n1 - k2 / n2) / se
    return z, math.erfc(abs(z) / math.sqrt(2))
aft = P[0][1]
print("\nAFTER minus BEFORE, share read unsold by count (difference in points, its 95% range, chance of a gap this big by luck)")
for name, r in P[2:]:
    for nm, sel in (("all sizes", lambda d: True), ("large", lambda d: d["big"])):
        a = [d for d in aft if sel(d)]; b = [d for d in r if sel(d)]; k1, n1, k2, n2 = sum(d["unsold"] for d in a), len(a), sum(d["unsold"] for d in b), len(b)
        if not n1 or not n2: continue
        diff = k1 / n1 - k2 / n2; se = math.sqrt(k1 / n1 * (1 - k1 / n1) / n1 + k2 / n2 * (1 - k2 / n2) / n2); z, pv = ztest(k1, n1, k2, n2)
        print(f"   vs {name[:46]:46s} {nm:9s}: {100*diff:+5.1f} pts ({100*(diff-1.96*se):+.0f} to {100*(diff+1.96*se):+.0f}), p = {pv:.2f}  (n {n1} vs {n2})")
# the earlier model on today's data
def ll(rows, a):
    s = 0.0
    for d in rows:
        n = hours.get(d["h"], {}).get("eff", 0)
        if n < 2: continue
        c = min(max(model(n, a), 1e-6), 1 - 1e-6); s += math.log(c) if d["unsold"] else math.log(1 - c)
    return s
def fit(rows):
    best = max(((ll(rows, a10 / 10), a10 / 10) for a10 in range(30, 900, 5)), key=lambda t: t[0])
    inside = [a10 / 10 for a10 in range(30, 900, 5) if ll(rows, a10 / 10) >= best[0] - 1.92]
    return best[1], min(inside), max(inside)
print("\nTHE EARLIER MODEL: read unsold = (n/a)(1 - exp(-a/n)), n = scrapers active that hour; a was 19.5 on 12-02..12-07")
for n in (15, 16, 17, 25, 26): print(f"   a = 19.5, {n} scrapers: {100*model(n):.1f}%", end="")
print()
sets = [("12-06 .. 12-09 09:00 (before the patch)", [d for d in X if ts("2026-12-06T06:00:00Z") <= d["t"] < PATCH0]),
        ("12-09 14:00 .. 12-13 00:30 (after the patch, 15-17)", [d for d in X if PATCH1 + 1800 <= d["t"] < RAMP0]),
        ("12-10 .. 12-13 00:30", [d for d in X if ts("2026-12-10T06:00:00Z") <= d["t"] < RAMP0]),
        ("AFTER (25 scrapers)", aft)]
fits = {}
for name, r in sets:
    for nm, sel in (("all", lambda d: True), ("large", lambda d: d["big"]), ("under 250k", lambda d: not d["big"])):
        q = [d for d in r if sel(d)]
        if len(q) < 20: continue
        a, lo, hi = fit(q); fits[(name, nm)] = a
        obs = sum(d["unsold"] for d in q) / len(q); pred195 = st.mean(model(hours[d["h"]]["eff"]) for d in q if d["h"] in hours and hours[d["h"]]["eff"] >= 2)
        print(f"   {name:50s} {nm:10s} n {len(q):4d}: read unsold {100*obs:4.1f}% | a = 19.5 says {100*pred195:4.1f}% | best a {a:5.1f} (range {lo:.1f}-{hi:.1f})")
print("\nWHAT THE MODEL SAYS THE GROWTH SHOULD HAVE DONE (a fitted on 12-10 .. 12-13 00:30, then applied to the AFTER hours)")
for nm, sel in (("all", lambda d: True), ("large", lambda d: d["big"]), ("under 250k", lambda d: not d["big"])):
    a = fits[("12-10 .. 12-13 00:30", nm)]; q = [d for d in aft if sel(d)]; base = [d for d in X if ts("2026-12-10T06:00:00Z") <= d["t"] < RAMP0 and sel(d)]
    pred = st.mean(model(hours[d["h"]]["eff"], a) for d in q); pb = sum(d["unsold"] for d in base) / len(base); k = sum(d["unsold"] for d in q); w = wilson(k, len(q))
    # chance of seeing k or fewer unsold of n if the model's share were true (binomial, normal approx.)
    z = (k / len(q) - pred) / math.sqrt(pred * (1 - pred) / len(q)); pv = 0.5 * math.erfc(-z / math.sqrt(2))
    print(f"   {nm:10s}: before {100*pb:4.1f}% (n {len(base)}) -> model {100*pred:4.1f}% (+{100*(pred-pb):.1f}) | measured after {pct(w)} n {len(q)} | chance of a result this low if the model held: {pv:.3f}")
# day-to-day noise and the days needed
print("\nDAYS NEEDED: daily shares 12-06 .. 12-12 (same 15-17 scrapers) and their spread")
days = ["12-06", "12-07", "12-08", "12-09", "12-10", "12-11", "12-12"]
def daily(sel, flag, mes):
    out = []
    for dd in days:
        q = [d for d in X if d["day"] == dd and sel(d)]
        if not q: continue
        out.append(((sum(d["ep"] for d in q if d[flag]) / sum(d["ep"] for d in q)) if mes else sum(d[flag] for d in q) / len(q), len(q)))
    return out
for nm, sel, flag, mes in (("all sizes, read unsold, by count", lambda d: True, "unsold", False), ("all sizes, read unsold, by mesos", lambda d: True, "unsold", True),
                           ("large, read unsold, by count", lambda d: d["big"], "unsold", False), ("large, read unsold, by mesos", lambda d: d["big"], "unsold", True),
                           ("large, bought, by count", lambda d: d["big"], "got", False), ("large, bought, by mesos", lambda d: d["big"], "got", True),
                           ("all sizes, bought, by mesos", lambda d: True, "got", True)):
    x = daily(sel, flag, mes); v = [a for a, _ in x]; sd = st.stdev(v); m = st.mean(v)
    res = []
    for delta in (0.10, 0.05):
        need = None
        for k in range(1, 200):
            if delta >= 2.8 * sd * math.sqrt(1 / k + 1 / len(v)): need = k; break
        res.append(f"+{100*delta:.0f} pts: {need if need else 'never (7 base days are too few)'} days")
    print(f"   {nm:34s}: daily {' '.join(f'{100*a:3.0f}' for a in v)} | mean {100*m:.0f}%, day-to-day spread (SD) {100*sd:.1f} pts, deals a day {st.mean(n for _, n in x):.0f} | days at 26 needed to see {'; '.join(res)}")
