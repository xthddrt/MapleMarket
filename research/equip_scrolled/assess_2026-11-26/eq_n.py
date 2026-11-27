"""Stale identical sales: which one-parameter rule handles them best? Replays the equipment buy rule on every copy listed
Nov 15-25 (fair 40k+, 3+ identical sales by others, ask at or under the S-curve bid on the lower of fair and the cheapest
unsold identical copy of the 3 days before), judged by what identical copies sold for AFTER it (the middle of the next
5 sales by others, however long it took).
Rules (age: hours since the newest identical sale by another seller):
  none        today's rule
  cut H       refuse when age > H (17aeada's FRESH_H)
  low H       when age > H, bid on the lowest of the counted identical sales instead of fair
  decay T     bid on fair x 0.5 ** (age / T): fair halves every T hours since the newest sale
    python eq_n.py <state.db>"""
import bisect, collections, math, sqlite3, sys
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF

st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
H_ = 3600e3
names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute(
    "SELECT item_id, name FROM game_items WHERE category='Equip'"))
sales = collections.defaultdict(list)   # (item, cell) -> [(t, price, seller, serial)]
sold_at = collections.defaultdict(list)
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
    if ser: sold_at[(item, ser)].append(t)
listed = collections.defaultdict(list)
C = []
for item, c, t, p, s, ser, fair, ns in st.execute("SELECT item, cell, t, price, seller, serial, fair, ns FROM e_copy ORDER BY t, cid"):
    listed[(item, c)].append((t, p, s, ser))
    if fair is not None and ns >= 3 and fair >= math.log10(EF.MIN_FAIR) and s not in OURS and p <= EF.share(10 ** fair) * 10 ** fair:
        C.append((item, c, t, p, s, ser, 10 ** fair))
t_end = max(t for g in sales.values() for t, *_ in g)
cands = []
for item, c, t, p, s, ser, f in C:
    if t > t_end - 48 * H_: continue   # (two days left to see a later sale at the least)
    L = listed[(item, c)]
    stood = [q for tt, q, s2, ser2 in L[bisect.bisect_left(L, (t - 72 * H_,)):bisect.bisect_left(L, (t,))]
             if s2 != s and ser2 != ser and not any(x < t for x in sold_at.get((item, ser2), ()))]
    fu = min([f] + stood)
    G = sales[(item, c)]; k = bisect.bisect_left(G, (t,))
    prior = [(tt, q) for tt, q, s2, ser2 in G[:k] if s2 != s and ser2 != ser][-20:]
    if len(prior) < 3: continue
    nxt = [(tt, q) for tt, q, s2, ser2 in G[k:] if s2 != s and ser2 != ser][:5]
    cands.append(dict(p=p, f=f, fu=fu, age=(t - prior[-1][0]) / H_, low=min(q for _, q in prior), low5=min(q for _, q in prior[-5:]), low3=min(q for _, q in prior[-3:]),
                      later=float(np.median([q for _, q in nxt])) if nxt else None,
                      wait=(nxt[0][0] - t) / H_ if nxt else None, name=names.get(item, item), n=len(prior)))
print(f"{len(cands)} copies under the plain bid (Nov 15 - {t_end})")

def bid(v): return EF.share(v) * v
RULES = {"none": lambda x: x["p"] <= bid(x["fu"])}
for H in (24, 48, 96, 168):
    RULES[f"cut {H}"] = lambda x, H=H: x["age"] <= H and x["p"] <= bid(x["fu"])
for H in (0, 12, 24, 36, 48, 96):
    RULES[f"low {H}"] = lambda x, H=H: x["p"] <= bid(x["fu"] if x["age"] <= H else min(x["fu"], x["low"]))
for H in (24, 36):
    RULES[f"low5 {H}"] = lambda x, H=H: x["p"] <= bid(x["fu"] if x["age"] <= H else min(x["fu"], x["low5"]))
for H in (24, 36):
    RULES[f"low3 {H}"] = lambda x, H=H: x["p"] <= bid(x["fu"] if x["age"] <= H else min(x["fu"], x["low3"]))
for T in (48, 96, 168, 336, 672):
    RULES[f"decay {T}"] = lambda x, T=T: x["p"] <= bid(x["fu"] * 0.5 ** (x["age"] / T))

print("rule        buys   paid | judged  lost (mesos)   gain    | not judged (paid) | gain per 1M paid | stale buys (age > 48 h): n, gain")
for nm, rule in RULES.items():
    B = [x for x in cands if rule(x)]
    J = [x for x in B if x["later"] is not None]
    g = np.array([0.98 * x["later"] - x["p"] for x in J])
    paid = sum(x["p"] for x in B); U = [x for x in B if x["later"] is None]
    st_ = [0.98 * x["later"] - x["p"] for x in J if x["age"] > 48]
    print(f"{nm:10s} {len(B):5d} {paid/1e6:6.2f}M | {len(J):5d} {int((g < 0).sum()):4d} ({-g[g < 0].sum()/1e6:5.2f}M) {g.sum()/1e6:+7.2f}M | {len(U):4d} ({sum(x['p'] for x in U)/1e6:5.2f}M)"
          f" | {g.sum() / max(paid, 1) * 1e6 / 1e6:6.2f} | {sum(x['age'] > 48 for x in B):3d}, {sum(st_)/1e6:+6.2f}M")

print("\nstale offers (age > 48 h) under the plain bid: what each rule does")
for x in sorted((x for x in cands if x["age"] > 48 and RULES["none"](x)), key=lambda x: -x["f"])[:40]:
    g = f'{0.98 * x["later"] - x["p"]:+11,.0f} (sold {x["later"]:,.0f} after {x["wait"]:.0f} h)' if x["later"] else "no later sale"
    took = " ".join(k for k in ("low 48", "decay 168", "decay 336") if RULES[k](x))
    print(f'  {x["name"][:24]:24s} n {x["n"]:2d} age {x["age"]:5.0f} h  paid {x["p"]:>10,.0f}  fair {x["f"]:>11,.0f}  low sale {x["low"]:>11,.0f} | {g:42s} | bought by: {took}')

print("\nbuys today's rule makes that a rule drops:")
for k in ("cut 48", "low 24", "decay 168", "decay 336"):
    for x in cands:
        if RULES["none"](x) and not RULES[k](x):
            g = f'{0.98 * x["later"] - x["p"]:+11,.0f} (resold after {x["wait"]:.0f} h)' if x["later"] else "NO later identical sale"
            print(f'  {k:9s} {x["name"][:24]:24s} n {x["n"]:2d} age {x["age"]:4.0f} h  paid {x["p"]:>9,.0f}  fair {x["f"]:>10,.0f}  low {x["low"]:>10,.0f} | {g}')
print("\nSteel Slain at its buy (11-26 08:36: fair 1,299,999, newest sale 76 h, lowest 299,999, paid 499,999) and a +10 Work Gloves"
      " (fair 28,499,999, 216 h, lowest 26,400,000, offered 3M): the bid each rule gives")
for nm, f, age, low in (("Steel Slain", 1_299_999, 76, 299_999), ("Work Gloves +10", 28_499_999, 216, 26_400_000)):
    v = {"none": f, "cut 48": 1 if age > 48 else f, "low 24": min(f, low) if age > 24 else f, "decay 168": f * 0.5 ** (age / 168), "decay 336": f * 0.5 ** (age / 336)}
    print(f"  {nm:16s} " + "  ".join(f"{k} {bid(x):>11,.0f}" for k, x in v.items()))
