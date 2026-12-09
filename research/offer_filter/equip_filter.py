"""The lowest-offer filter on every equipment offer the rule would take (owner, 2026-12-08: "extremely comprehensive
backtest with all quotes and sales data included"), on equip_market.py's lots.
    .venv/bin/python equip_filter.py <repo> <equip_market.npz> <orders.json> <feed items.json>

OFFERS   every first-read offer of every traded group (same item, stats and slots left; 2+ identical sales) at or under
         its base, priced by equip_feed.price as of just before it; and (UNIVERSE B) every identical SALE as if on offer
RULE     today's: price <= equip_feed.share(base) x base, 10,000+ profit at our list of its sell; a copy bought once
FILTER   price <= b x the lowest IDENTICAL copy another seller offered in the last `window` min, read 60 s or more ago;
         a copy is known gone only through a buy the filter let through, 60 s later; none: bought as now
OUTCOME  0.97 x the lower of our list and 0.98 x the middle of the next 5 identical sales of other copies, less the price;
         no later identical sale in the data: never resold (the price paid shown, no profit counted)
"""
import datetime as D
import json
import sys

import numpy as np

repo, npz_p, orders_p, feed_p = sys.argv[1:5]
sys.path.insert(0, repo)
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402

E = dict(np.load(npz_p))
MINUTE = 1 / 1440
qo = np.lexsort((E["q_t"], E["q_gid"]))
qg, qt, qp, qs, qc = (E["q_" + k][qo] for k in ("gid", "t", "price", "seller", "copy"))
ug, u0 = np.unique(qg, return_index=True)
u1 = np.r_[u0[1:], len(qg)]
span = {int(g): (a, b) for g, a, b in zip(ug, u0, u1)}
sp = np.vectorize(lambda f: BR.store_price(f, BR.LIST_AT))
share = np.vectorize(EF.share)
VARIANTS = [(f"b {b:.2f}", b, 30) for b in (0.80, 0.85, 0.87, 0.90, 0.95)] + [(f"b 0.87 window {w}", 0.87, w) for w in (15, 60, 180, 4320)]
M = lambda x: f"{x / 1e6:,.1f}M"   # noqa: E731
jd_utc = lambda j: D.datetime.fromtimestamp((j - 2440587.5) * 86400, D.timezone.utc).strftime("%m-%d %H:%M")   # noqa: E731
print(f"DATA: {len(qg):,} first-read offers of {len(ug):,} traded equipment groups; lots priced: {int((E['side'] == 1).sum()):,} offers at or under base, "
      f"{int((E['side'] == 0).sum()):,} identical sales; {jd_utc(E['t'].min())} to {jd_utc(E['t'].max())} UTC")
names = {r["item_id"]: r["name"] for r in json.load(open(feed_p))["items"]}


def low_of(gid, t, seller, copy, w, gone):
    if gid not in span:
        return None
    a, b = span[gid]
    lo, hi = a + np.searchsorted(qt[a:b], t - w * MINUTE, "right"), a + np.searchsorted(qt[a:b], t - 1 * MINUTE, "right")
    if hi <= lo:
        return None
    m = (qs[lo:hi] != seller) & ((qc[lo:hi] != copy) | (copy < 0))
    if gone:
        m &= np.array([not (c in gone and gone[c] <= t) for c in qc[lo:hi].tolist()], bool)
    return float(qp[lo:hi][m].min()) if m.any() else None


for side, title in ((1, "EVERY EQUIPMENT OFFER WE READ"), (0, "UNIVERSE B: every identical equipment SALE, as if on offer when we read the shop (nothing known gone)")):
    m = E["side"] == side
    o = np.argsort(E["t"][m], kind="stable")
    t, base, sell, price, nxt, copy, seller, gid, item = (E[k][m][o] for k in ("t", "base", "sell", "price", "nxt", "copy", "seller", "gid", "item"))
    lst = sp(sell)
    want = (price <= share(base) * base) & (0.97 * lst - price >= BR.MIN_PROFIT)
    sold = np.isfinite(nxt)
    gain = np.where(sold, 0.97 * np.minimum(lst, 0.98 * np.where(sold, nxt, 0.0)) - price, 0.0)
    idx = np.flatnonzero(want)

    def run(b, w):
        """The buys: the first offer of a copy the rule (and the filter) takes."""
        buy, held, gone = np.zeros(len(t), bool), set(), {}
        for j in idx:
            c = int(copy[j])
            if side == 1 and c >= 0 and c in held:
                continue
            if b is not None:
                low = low_of(int(gid[j]), t[j], seller[j], c, w, gone if side == 1 else None)
                if low is not None and price[j] > b * low:
                    continue
            buy[j] = True
            if side == 1 and c >= 0:
                held.add(c)
                gone[c] = t[j] + 1 * MINUTE
        return buy

    base_buy = run(None, 0)
    days = t.max() - t.min()

    def line(buy):
        r = base_buy & ~buy
        g, bd, un = r & sold & (gain > 0), r & sold & (gain <= 0), r & ~sold
        k = buy & sold
        return (f"{int(buy.sum()):>6} {M(price[buy].sum()):>8} {M(gain[k].sum()):>8} {int((k & (gain <= 0)).sum()):>6} {M(gain[k & (gain <= 0)].sum()):>7} "
                f"{int((buy & ~sold).sum()):>6} {M(price[buy & ~sold].sum()):>7} | {int(g.sum()):>5} {M(gain[g].sum()):>7} | {int(bd.sum()):>5} {M(-gain[bd].sum()):>7} | {int(un.sum()):>5} {M(price[un].sum()):>7}")

    print(f"\n{title}: {len(t):,} lots over {days:.1f} days")
    print(f"  {'':24} {'buys':>6} {'spent':>8} {'profit':>8} {'losers':>6} {'lost':>7} {'never resold, paid':>14} | {'good refused':>13} | {'bad refused':>13} | {'unsold refused':>13}")
    print(f"  {'no filter (today)':<24} " + line(base_buy))
    res = {}
    for nm, b, w in VARIANTS:
        res[nm] = run(b, w)
        print(f"  {nm:<24} " + line(res[nm]))
    if side == 1:
        r = base_buy & ~res["b 0.87"]
        print("  every buy b 0.87 refuses:")
        for j in np.flatnonzero(r):
            low = low_of(int(gid[j]), t[j], seller[j], int(copy[j]), 30, None)
            print(f"    {jd_utc(t[j])} UTC {names.get(int(item[j]), str(int(item[j])))[:26]:<26} {price[j]:>10,.0f} (lowest identical {low or 0:>10,.0f}, base {base[j]:>10,.0f}, list {lst[j]:>10,.0f}) "
                  + (f"profit {gain[j]:+,.0f}" if sold[j] else "never resold"))
        # the real equipment orders against the lots
        ms = lambda s: D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() / 86400 + 2440587.5   # noqa: E731
        feed_eq = {r["item_id"] for r in json.load(open(feed_p))["items"] if r["kind"] == "equip piece"}
        n = f = w_ = 0
        for od in json.load(open(orders_p)):
            if od["item_id"] in feed_eq and od["seen_at"] and od["purpose"] != "npc" and ms(od["seen_at"]) <= t.max():
                n += 1
                k = np.flatnonzero((item == od["item_id"]) & (np.abs(t - ms(od["seen_at"])) <= 4 / 86400) & (np.abs(price - od["price"]) < 1))
                f += len(k) > 0
                w_ += bool(len(k) and base_buy[k].any())
        print(f"  real equipment orders made while the data runs: {n}; found among these offers {f}; the replay buys {w_} of them")
