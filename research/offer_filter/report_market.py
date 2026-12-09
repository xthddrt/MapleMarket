"""market.py's records into tables (and daily.json for the chart).
    .venv/bin/python report_market.py <repo> <feed items.json> <market.npz> [variant shown in detail, default "b 0.87"]"""
import collections
import datetime as D
import json
import sys

import numpy as np

repo, feed_p, npz_p = sys.argv[1:4]
MAIN = sys.argv[4] if len(sys.argv) > 4 else "b 0.87"
sys.path.insert(0, repo)
Z = dict(np.load(npz_p))
V = [str(v) for v in Z["variants"]]
feed = {r["item_id"]: r for r in json.load(open(feed_p))["items"]}
ms = lambda s: int(D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)   # noqa: E731
T0, T1 = ms("2026-12-09T00:20:00Z"), ms("2026-12-09T06:20:00Z")
utc = lambda t: D.datetime.fromtimestamp(t / 1000, D.timezone.utc).strftime("%m-%d %H:%M")   # noqa: E731
cst = lambda t: D.datetime.fromtimestamp(t / 1000, D.timezone(D.timedelta(hours=-6))).strftime("%m-%d %H:%M")   # noqa: E731
M = lambda x: f"{x / 1e6:,.1f}M"   # noqa: E731
kind_of = lambda i: "stars" if i // 10000 == 207 else "NX" if feed[i]["kind"] != "stackable" else "scrolls" if i // 10000 == 204 else "Etc / Use"   # noqa: E731
uni, item, t, pe, units, low, value, later, vol72, acc = (Z[k] for k in ("uni", "item", "t", "pe", "units", "low", "value", "later", "vol72", "acc"))
if "--own" in sys.argv:   # (an NX item valued by its own later sales only, not the coupon's fifth)
    value = Z["own"]
floor = Z["fair"] > Z["ownfair"] * 1.0001   # ordered on the NX floor: its own fair is under the coupon's fifth
profit = units * (value - pe)
cost = units * pe
kind = np.array([kind_of(int(i)) for i in item])
print(f"DATA: {int(Z['n_offers']):,} unsold offers and {int(Z['n_sales']):,} sales of the traded non-equipment items, to {utc(int(Z['data_end']))} UTC")

# 1. every real order against the data
of, ot, otr, ob, ofair, orf = (Z["o_" + k] for k in ("found", "t", "trig", "bought", "fair", "rfair"))
end = int(Z["data_end"])
inr = ot <= end
print(f"\n1. EVERY REAL ORDER (non-equipment, traded items): {len(of):,}; made while the data runs {int(inr.sum()):,}; found among the offers {int(of[inr].sum()):,} "
      f"({of[inr].mean():.1%}); not found {int((~of[inr]).sum())}")
W0, W1 = ms("2026-12-08T06:10:00Z"), T0
w = inr & (ot >= W0) & (ot < W1)
aw = (uni == 0) & (t >= W0) & (t < W1)
hit = set(int(x) for x in otr[w] if x >= 0)
print(f"   today's rule was live from 12-08 06:10 UTC to the crash (18 h): {int(w.sum())} real orders, the replay orders {int((otr[w] >= 0).sum())} of them ({(otr[w] >= 0).mean():.0%}); "
      f"the replay orders {int(aw.sum())} offers there, {sum(1 for n in np.nonzero(aw)[0] if int(n) in hit)} of them real orders")
both = w & (otr >= 0) & (ofair > 0)
d = np.abs(orf[both] / ofair[both] - 1)
print(f"   the fair in the replay against the fair on the real order, same offers: middle gap {np.median(d):.1%}, 90th pct {np.percentile(d, 90):.1%}")
ro = [n for n in np.nonzero(aw)[0] if int(n) not in hit]
print("   the replay's other orders there, by item:", ", ".join(f"{feed[i]['name'][:24]} {c}" for i, c in collections.Counter(int(item[n]) for n in ro).most_common(8)))
mi = w & (otr < 0)
print("   real orders there the replay does not make:", ", ".join(f"{feed[int(i)]['name'][:20]} {int(p):,} (fair then {int(f):,})" for i, p, f in list(zip(Z["o_item"][mi], Z["o_pe"][mi], ofair[mi]))[:10]))
nw = inr & (ot >= T0)
print(f"   crash night and after: {int(nw.sum())} real orders, found among the offers {int(of[nw].sum())}, the replay orders {int((otr[nw] >= 0).sum())}")


def line(m, a):
    """Of the orders m the filter column a lets through / refuses."""
    k, r = m & a, m & ~a
    good, bad = r & (profit > 0), r & (profit <= 0)
    return (f"{int(k.sum()):>6} {M(cost[k].sum()):>9} {M(profit[k].sum()):>9} {int((k & (profit <= 0)).sum()):>6} {M(profit[k & (profit <= 0)].sum()):>8} | "
            f"{int(good.sum()):>6} {M(profit[good].sum()):>8} | {int(bad.sum()):>6} {M(-profit[bad].sum()):>8}")


HEAD = f"{'':28} {'orders':>6} {'spent':>9} {'profit':>9} {'losers':>6} {'lost':>8} | {'good refused':>15} | {'bad refused':>15}"
ALL = np.ones(len(t), bool)
for U, title in ((0, "2. EVERY UNSOLD OFFER WE READ (what the rule really meets)"), (1, "3. EVERY SOLD LISTING, as if still on offer when we read the shop (what a faster scraper would meet; nothing known gone)")):
    u = uni == U
    print(f"\n{title}")
    for nm, m in (("ALL THE DATA", u), ("before the crash", u & (t < T0)), ("crash night (18:20 on, 6 h)", u & (t >= T0) & (t < T1)), ("after", u & (t >= T1))):
        if not m.any():
            continue
        days = (t[m].max() - t[m].min()) / 86_400_000
        print(f"  {nm}: {days:.1f} days\n  {HEAD}")
        print(f"  {'no filter (today)':<28} " + line(m, ALL))
        for vi, v in enumerate(V):
            if U == 1 and "known gone" in v:
                continue
            if nm != "ALL THE DATA" and vi >= 5 and not v.startswith(MAIN):
                continue
            print(f"  {v:<28} " + line(m, acc[:, vi]))
    vi = V.index(MAIN)
    print(f"  by kind, all the data, no filter -> {MAIN}:")
    for kd in ("scrolls", "Etc / Use", "NX", "stars"):
        m = u & (kind == kd)
        print(f"    {kd:<10} no filter  " + line(m, ALL))
        print(f"    {'':<10} {MAIN:<10} " + line(m, acc[:, vi]))
    fl = u & floor
    print(f"  NX items ordered on the coupon floor: {int(fl.sum())} orders, {M(cost[fl].sum())} spent, profit {M(profit[fl].sum())} valued at a fifth of the coupon "
          f"({M((units[fl] * (Z['own'][fl] - pe[fl])).sum())} by their own later sales); {MAIN} refuses {int((fl & ~acc[:, vi]).sum())} of them")
    nl = u & ~later.astype(bool)
    big = u & (units > np.maximum(vol72, 1))
    print(f"  valued with no later sale in the data: {int(nl.sum())} orders, {M(profit[nl].sum())} of the profit | lots larger than all the units the market sold in the next 3 days: "
          f"{int(big.sum())} orders, {M(profit[big].sum())} of the profit ({M(profit[big & ~acc[:, vi]].sum())} of it refused by {MAIN})")

u, vi = uni == 0, V.index(MAIN)
a = acc[:, vi]
print(f"\n4. THE WORST HOURS WITHOUT A FILTER (one item, one hour; offers we read), and what {MAIN} / b 0.85 leave of them")
grp = collections.defaultdict(list)
for n in np.nonzero(u)[0]:
    grp[(int(item[n]), int(t[n]) // 3_600_000)].append(n)
rows = sorted(((profit[ix].sum(), k, np.array(ix)) for k, ix in grp.items()), key=lambda r: r[0])[:15]
v85 = acc[:, V.index("b 0.85")]
for p, (i, h), ix in rows:
    print(f"   {cst(h * 3_600_000)} Regina {feed[i]['name'][:28]:<28} {len(ix):>3} orders {M(cost[ix].sum()):>8} spent {M(p):>8} | {MAIN}: {int(a[ix].sum()):>3} orders {M(profit[ix][a[ix]].sum()):>7}"
          f" | b 0.85: {int(v85[ix].sum()):>3} orders {M(profit[ix][v85[ix]].sum()):>7}")
print(f"\n5. THE LARGEST GOOD BUYS {MAIN} REFUSES (offers we read)")
r = np.nonzero(u & ~a & (profit > 0))[0]
for n in r[np.argsort(-profit[r])][:15]:
    print(f"   {cst(int(t[n]))} {feed[int(item[n])]['name'][:28]:<28} {int(units[n]):>4} x {pe[n]:>11,.0f} (lowest other offer {low[n]:>11,.0f}, ratio {pe[n] / low[n] if low[n] else 0:.2f}) profit {M(profit[n])}")
day = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0])
for n in np.nonzero(u)[0]:
    dd = day[cst(int(t[n]))[:5]]
    dd[4] += 1
    dd[0] += profit[n]
    if a[n]:
        dd[1] += profit[n]
    elif profit[n] > 0:
        dd[2] += profit[n]
    else:
        dd[3] -= profit[n]
pre, cr = u & (t < T0), u & (t >= T0) & (t < T1)
sweep = [{"name": v, "good_refused": float(profit[pre & ~acc[:, k] & (profit > 0)].sum()), "bad_refused": float(-profit[pre & ~acc[:, k] & (profit <= 0)].sum()),
          "pre_profit": float(profit[pre & acc[:, k]].sum()), "crash_profit": float(profit[cr & acc[:, k]].sum()), "crash_spent": float(cost[cr & acc[:, k]].sum())}
         for k, v in enumerate(V)]
json.dump({"variant": MAIN, "days": sorted(day.items()), "sweep": sweep, "none": {"pre_profit": float(profit[pre].sum()), "crash_profit": float(profit[cr].sum()),
                                                                                  "crash_spent": float(cost[cr].sum())}}, open("daily.json", "w"))
print("\n6. BY DAY (Regina), offers we read: no filter profit | kept by", MAIN, "| good refused | loss avoided | orders")
for k, v in sorted(day.items()):
    print(f"   {k}  {M(v[0]):>8} {M(v[1]):>8} {M(v[2]):>7} {M(v[3]):>7} {v[4]:>5}")
