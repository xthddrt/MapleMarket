"""How many recent identical sales should the stale rule take the lowest of? Every copy listed Nov 15-25 whose newest
identical sale (by others) is over 24 h old (fair 40k+, 3+ such sales), judged by the middle of the next 5 identical
sales after it. For each window k: how often a later sale comes in under the value (lowest of the last k, capped at
today's fair), how often a buy AT OUR BID on it would lose, how much bid it keeps, and how far back the k sales reach.
    python eq_p.py <state.db>"""
import bisect, collections, math, sqlite3, sys
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF

st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
H_ = 3600e3
KS = (1, 2, 3, 5, 8, 10, 20)
sales = collections.defaultdict(list)
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
t_end = max(t for g in sales.values() for t, *_ in g)
rows = []
for item, c, t, p, s, ser, fair, ns in st.execute("SELECT item, cell, t, price, seller, serial, fair, ns FROM e_copy ORDER BY t, cid"):
    if fair is None or ns < 3 or fair < math.log10(EF.MIN_FAIR) or s in OURS or t > t_end - 48 * H_: continue
    G = sales[(item, c)]; k = bisect.bisect_left(G, (t,))
    prior = [(tt, q) for tt, q, s2, ser2 in G[:k] if s2 != s and ser2 != ser][-20:]
    if len(prior) < 3 or (t - prior[-1][0]) / H_ <= 24: continue
    nxt = [q for tt, q, s2, ser2 in G[k:] if s2 != s and ser2 != ser][:5]
    if not nxt: continue
    f = 10 ** fair
    rows.append((f, float(np.median(nxt)), nxt[0], [min(f, min(q for _, q in prior[-j:])) for j in KS],
                 [(t - prior[-j:][0][0]) / H_ / 24 for j in KS], (item, c)))
f = np.array([r[0] for r in rows]); later = np.array([r[1] for r in rows]); first = np.array([r[2] for r in rows])
V = np.array([r[3] for r in rows]); back = np.array([r[4] for r in rows])
bid = lambda v: np.array([EF.share(x) for x in v]) * v
b0 = bid(f)
print(f"{len(rows):,} stale copies ({len(set(r[5] for r in rows)):,} groups)")
print(f"  today (fair):     next sale under value {(first < f).mean()*100:5.1f}% | loses at bid {(0.98*later < b0).mean()*100:4.1f}% | bid kept 1.00")
for j, k in enumerate(KS):
    v = V[:, j]; b = bid(v)
    print(f"  lowest of last {k:2d}: next sale under value {(first < v).mean()*100:5.1f}% | loses at bid {(0.98*later < b).mean()*100:4.1f}%"
          f" | bid kept {np.median(b / b0):.2f} (mean {np.mean(b / b0):.2f}) | sales reach back {np.median(back[:, j]):4.1f} d (middle)")
