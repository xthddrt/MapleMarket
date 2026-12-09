"""Does a line under the cheapest identical ask block equipment buys? (owner, 2026-12-09: a Work Gloves copy at 100k,
fair 800-900k, with a 2k one read in the last 30 min.) On equip_market.py's lots: every offer today's rule would buy
(and every identical sale as if on offer), against the cheapest IDENTICAL copy (same item, stats, slots left) another
seller offered in the window, read 60 s or more before.
    .venv/bin/python equip_cases.py <repo> <equip_market.npz> <four_metrics.db> <central.db>
  other copies   the cheapest other copy; the copy itself listed earlier by someone else (a flip) left out
  with flips     the copy's own earlier listings by another seller counted too (what a rule without serials would see)
  worst case     nothing ever known gone: a cheap copy we bought ourselves still stands as "the cheapest ask"
"""
import datetime as D
import sqlite3
import sys

import numpy as np

repo, npz_p, st_p, db_p = sys.argv[1:5]
sys.path.insert(0, repo)
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402

E = dict(np.load(npz_p))
MIN = 1 / 1440
qo = np.lexsort((E["q_t"], E["q_gid"]))
qg, qt, qp, qs, qc = (E["q_" + k][qo] for k in ("gid", "t", "price", "seller", "copy"))
ug, u0 = np.unique(qg, return_index=True)
span = {int(g): (a, b) for g, a, b in zip(ug, u0, np.r_[u0[1:], len(qg)])}
st = sqlite3.connect(f"file:{st_p}?mode=ro", uri=True)
var = {g: (i, v) for g, i, v in st.execute("SELECT gid, item, variant FROM grp WHERE variant IS NOT NULL")}
names = dict(sqlite3.connect(f"file:{db_p}?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
utc = lambda j: D.datetime.fromtimestamp((j - 2440587.5) * 86400, D.timezone(D.timedelta(hours=-6))).strftime("%m-%d %H:%M")   # noqa: E731
label = lambda g: f"{names.get(var[g][0], var[g][0])} {var[g][1]}"[:62]   # noqa: E731


def low(gid, t, seller, copy, w, flips):
    a, b = span.get(gid, (0, 0))
    lo, hi = a + np.searchsorted(qt[a:b], t - w * MIN, "right"), a + np.searchsorted(qt[a:b], t - MIN, "right")
    m = qs[lo:hi] != seller
    if not flips:
        m &= (qc[lo:hi] != copy) | (copy < 0)
    return (float(qp[lo:hi][m].min()), int(m.sum())) if m.any() else (None, 0)


for side, title in ((1, "EVERY EQUIPMENT OFFER TODAY'S RULE WOULD BUY"), (0, "EVERY IDENTICAL SALE THE RULE WOULD HAVE WANTED, as if on offer")):
    m = E["side"] == side
    t, base, sell, price, copy, seller, gid, nxt = (E[k][m] for k in ("t", "base", "sell", "price", "copy", "seller", "gid", "nxt"))
    lst = np.array([BR.store_price(f, BR.LIST_AT) for f in sell])
    want = np.flatnonzero((price <= np.array([EF.share(b) for b in base]) * base) & (0.97 * lst - price >= BR.MIN_PROFIT))
    print(f"\n{title}: {len(want)} (worst case: nothing known gone)")
    print(f"  {'window':<10}{'an identical copy on offer':>28}{'blocked at 12.5%':>18}{'at 15%':>8}{'at 30%':>8}{'at 50%':>8}   with flips counted: at 15%")
    keep = {}
    for w in (30, 60, 180, 1440, 4320):
        r, rf = [], []
        for j in want:
            l, _ = low(int(gid[j]), t[j], seller[j], int(copy[j]), w, False)
            lf, _ = low(int(gid[j]), t[j], seller[j], int(copy[j]), w, True)
            r.append(price[j] / l if l else 0.0)
            rf.append(price[j] / lf if lf else 0.0)
        r, rf = np.array(r), np.array(rf)
        keep[w] = r
        print(f"  {str(w) + ' min':<10}{int((r > 0).sum()):>20} ({(r > 0).mean():.0%}){int((r > 0.875).sum()):>18}{int((r > 0.85).sum()):>8}{int((r > 0.70).sum()):>8}{int((r > 0.50).sum()):>8}"
              f"{int((rf > 0.85).sum()):>22}")
    r30 = keep[30]
    print("  the closest in 30 min (our price against the cheapest identical ask):")
    for j in np.argsort(-r30)[:6]:
        k = want[j]
        print(f"    {utc(t[k])} {label(int(gid[k])):<62} {price[k]:>9,.0f} vs {price[k] / r30[j] if r30[j] else 0:>10,.0f} ({r30[j]:.2f}); our list {lst[k]:>10,.0f}")
    for w in (180, 1440):
        rr = keep[w]
        bl = np.flatnonzero(rr > 0.85)
        print(f"  blocked at 15% with a {w} min window: {len(bl)}")
        for j in bl[np.argsort(-rr[bl])][:8]:
            k = want[j]
            gain = 0.97 * min(lst[k], 0.98 * nxt[k]) - price[k] if np.isfinite(nxt[k]) else float("nan")
            print(f"    {utc(t[k])} {label(int(gid[k])):<62} {price[k]:>9,.0f} vs {price[k] / rr[j]:>10,.0f} ({rr[j]:.2f}); our list {lst[k]:>10,.0f}; profit {gain:>+10,.0f}")
    if side == 1:
        wg = [j for j in range(len(want)) if var[int(gid[want[j]])][0] == 1082000]
        print(f"  Work Gloves: {len(wg)} offers the rule would buy; the cheapest identical ask from another seller in 30 min / 3 h / 3 days:")
        for j in wg[:40]:
            k = want[j]
            c = [f"{price[k] / keep[w][j]:>10,.0f}" if keep[w][j] else f"{'none':>10}" for w in (30, 180, 4320)]
            print(f"    {utc(t[k])} {var[int(gid[k])][1]:<46} {price[k]:>9,.0f} (list {lst[k]:>9,.0f}) | {c[0]} / {c[1]} / {c[2]}")
