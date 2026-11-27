"""How good is the value the buy rule bids on, by how old the newest identical sale is? Every copy listed Nov 15-25 (fair
40k+, 3+ identical sales by others), as if offered to us AT OUR BID: does it lose (0.98 x the middle of the next 5
identical sales by others < the bid)? And how much bid does each rule keep (its bid / today's)?
    python eq_o.py <state.db>"""
import bisect, collections, math, sqlite3, sys
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF

st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
H_ = 3600e3
sales = collections.defaultdict(list)
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
t_end = max(t for g in sales.values() for t, *_ in g)
R = []   # (age h, fair, low, later, item, cell, fair_used-free value)
for item, c, t, p, s, ser, fair, ns in st.execute("SELECT item, cell, t, price, seller, serial, fair, ns FROM e_copy ORDER BY t, cid"):
    if fair is None or ns < 3 or fair < math.log10(EF.MIN_FAIR) or s in OURS or t > t_end - 48 * H_: continue
    G = sales[(item, c)]; k = bisect.bisect_left(G, (t,))
    prior = [(tt, q) for tt, q, s2, ser2 in G[:k] if s2 != s and ser2 != ser][-20:]
    nxt = [q for tt, q, s2, ser2 in G[k:] if s2 != s and ser2 != ser][:5]
    if len(prior) < 3 or not nxt: continue
    R.append(((t - prior[-1][0]) / H_, 10 ** fair, min(q for _, q in prior), float(np.median(nxt)), item, c))
A = np.array([r[:4] for r in R]); age, f, low, later = A.T
grp = np.array([hash((r[4], r[5])) for r in R])
bid = lambda v: np.array([EF.share(x) for x in v]) * v
V = {"none": f, "low 48": np.where(age > 48, np.minimum(f, low), f), "low 24": np.where(age > 24, np.minimum(f, low), f),
     "decay 168": f * 0.5 ** (age / 168), "decay 336": f * 0.5 ** (age / 336)}
B = {k: bid(v) for k, v in V.items()}
print(f"{len(R):,} copies judged ({len(set(grp)):,} groups)\n")
print("newest sale age | copies groups | later/fair middle, under 0.5x | LOSES IF BOUGHT AT THE BID: " + "  ".join(f"{k:>9s}" for k in V)
      + " | bid kept vs today: " + "  ".join(f"{k:>9s}" for k in V if k != "none"))
for a, b in ((0, 24), (24, 48), (48, 96), (96, 168), (168, 1e9)):
    m = (age >= a) & (age < b)
    if not m.any(): continue
    r = later[m] / f[m]
    loss = "  ".join(f"{(0.98 * later[m] < B[k][m]).mean() * 100:8.1f}%" for k in V)
    kept = "  ".join(f"{np.median(B[k][m] / B['none'][m]):9.2f}" for k in V if k != "none")
    print(f"  {a:4.0f}-{b if b < 1e9 else '':>4} h     | {int(m.sum()):6d} {len(set(grp[m])):6d} | {np.median(r):5.2f}  {(r < 0.5).mean() * 100:5.1f}%        | {loss} | {kept}")
m = age > 48
print(f"\nstale (> 48 h) by fair: copies | later/fair middle | under 0.5x | loses at today's bid | at 'low 48' bid | bid kept by 'low 48'")
for lo, hi in ((4e4, 2e5), (2e5, 1e6), (1e6, 5e6), (5e6, 1e12)):
    k = m & (f >= lo) & (f < hi)
    if not k.any(): continue
    r = later[k] / f[k]
    print(f"  {lo/1e6:5.2f}-{hi/1e6 if hi < 1e12 else 999:>5.1f}M  {int(k.sum()):6d} | {np.median(r):5.2f} | {(r < .5).mean()*100:5.1f}% | {(0.98*later[k] < B['none'][k]).mean()*100:5.1f}% | {(0.98*later[k] < B['low 48'][k]).mean()*100:5.1f}% | {np.median(B['low 48'][k]/B['none'][k]):.2f}")
