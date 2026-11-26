from base import *
import statistics as st
off = offers(LAST - 24 * H, LAST)
S = [o for o in off if o["kind"] == "S"]
prof = lambda o: o["units"] * (0.97 * list_price(o["F"]) - o["each"])
live = [o for o in S if stack_buy(o, 0.20, 0)]
B = [o for o in S if stack_buy(o, 0.50, 0)]
add = [o for o in B if not stack_buy(o, 0.20, 0)]
print(f"B adds {len(add)} offers; of them under 10k fair: {sum(o['F'] < 10000 for o in add)}")
# ---- lot sizes of what B buys
c = collections.Counter(min(o["units"], 10) for o in B)
print("units per bought offer (B):", sorted(c.items()), "(10 = 10 or more)")
c = collections.Counter(min(o["units"], 10) for o in B if o["F"] < 10000)
print("  ... under 10k fair:", sorted(c.items()))
# ---- the market's demand: units sold a day at our list price or more, 7 days
sal = [s for s in D["S"] if s[3] not in OURS and s[6] in ITEM and ITEM[s[6]]["kind"] == "S" and s[1] >= LAST - 7 * 24 * H]
dem = collections.defaultdict(lambda: [0.0, 0.0, 0])   # item -> [units at list+ per day, units any price per day, sale events]
sizes = collections.defaultdict(list)
for s in sal:
    iid, t, each, u = s[6], s[1], s[8] / (s[9] or 1), s[10] or 1
    F, _ = fair_at(iid, t)
    dem[iid][1] += u / 7; dem[iid][2] += 1
    if each >= list_price(F):
        dem[iid][0] += u / 7
        sizes[band(F)].append(u)
print("\nmarket sales of stackables at our list price or more, last 7 d, by fair: sales a day, units a day, units per sale (median, mean, share of sales with 5+ units)")
for k, lab in enumerate(BL):
    v = sizes[k]
    if v: print(f"  {lab:8} {len(v)/7:8.0f} {sum(v)/7:9.0f}   median {st.median(v):.0f}, mean {st.mean(v):.1f}, 5+ units {100*sum(x>=5 for x in v)/len(v):.0f}%")
def liq(rows, label):
    by = collections.defaultdict(int)
    for o in rows: by[o["iid"]] += o["units"]
    U = sum(by.values()); Dm = sum(dem[i][0] for i in by)
    ratios = sorted(by[i] / dem[i][0] if dem[i][0] else float("inf") for i in by)
    print(f"  {label}: {len(by)} items, {U} units bought in the day; the market buys {Dm:,.0f} units a day of those items at our list price or more "
          f"({100*U/max(Dm,1):.1f}% of it); items where we'd buy over 25% of a day's demand: {sum(r > 0.25 for r in ratios)}, over 100%: {sum(r > 1 for r in ratios)}; "
          f"median item {100*st.median(ratios):.1f}%")
print("\nliquidation against the market's demand:")
liq(live, "live"); liq(B, "B (floor 0.50)"); liq([o for o in add if o["F"] < 10000], "what B adds under 10k fair"); liq([o for o in add if o["F"] >= 10000], "what B adds at 10k+")
# ---- trips against what they bring
print("\nB's shop visits by expected profit at our list (a visit: every B buy in one shop reading):")
vis = collections.defaultdict(float)
for o in B: vis[o["scan"]] += prof(o)
v = sorted(vis.values(), reverse=True)
for thr in (0, 500, 1000, 2000, 3000, 5000, 10000, 20000):
    k = [x for x in v if x >= thr]
    print(f"  visits bringing {thr:>6,}+: {len(k):4} visits, {sum(k):11,.0f} profit at list in all")
vl = collections.defaultdict(float)
for o in live: vl[o["scan"]] += prof(o)
print(f"  (live rule: {len(vl)} visits, {sum(vl.values()):,.0f}; its visits under 3,000: {sum(x < 3000 for x in vl.values())}, under 1,000: {sum(x < 1000 for x in vl.values())})")
# ---- slots: stacks by what they'd bring back, against a store of 18
print("\nslots: items bought in the day and what each item's lot brings back at our list (units x list x 0.97):")
for label, rows in (("live", live), ("B", B)):
    by = collections.defaultdict(lambda: [0, 0.0])
    for o in rows:
        by[o["iid"]][0] += o["units"]; by[o["iid"]][1] += o["units"] * 0.97 * list_price(o["F"])
    back = sorted((x[1] for x in by.values()), reverse=True)
    print(f"  {label}: {len(by)} different items; lots bringing 50k+: {sum(b >= 50000 for b in back)}, 10-50k: {sum(10000 <= b < 50000 for b in back)}, "
          f"3-10k: {sum(3000 <= b < 10000 for b in back)}, under 3k: {sum(b < 3000 for b in back)}; the 18th biggest lot: {back[17] if len(back) > 17 else 0:,.0f}")
# ---- sold before we saw it: the day's sales at or under each bid
print("\nthe day's stackable SALES (not ours) at or under each rule's bid (most never seen listed):")
day = [s for s in D["S"] if s[3] not in OURS and s[6] in ITEM and ITEM[s[6]]["kind"] == "S" and s[1] >= LAST - 24 * H and s[6] not in UNTR and s[6] in T10 and T10[s[6]] < s[1]]
for name, (lo, minf) in RULES.items():
    k = []
    for s in day:
        F, _ = fair_at(s[6], s[1]); each = s[8] / (s[9] or 1)
        if F >= minf and each <= share(lo, LIVE_S[1], LIVE_S[2], F) * F:
            k.append((s[10] or 1, each, F))
    print(f"  {name:26} {len(k):5} sales, {sum(u for u, e, F in k):6} units, {sum(u*e for u, e, F in k):11,.0f} mesos paid, "
          f"{sum(u*(0.97*list_price(F)-e) for u, e, F in k):11,.0f} profit at our list")
print(f"  (all stackable sales in the day: {len(day):,})")
