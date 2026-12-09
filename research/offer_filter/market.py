"""Every offer we ever read, through today's buy rule and then the lowest-offer filter (owner, 2026-12-08: "i want an
extremely comprehensive backtest with all quotes and sales data included").

    .venv/bin/python market.py <repo> <feed items.json> <fair_path.npz> <orders.json> <out.npz> <lines.csv.gz> [more ...]

DATA     research/regime_fair/extract_pts.py's lines: every unsold listing of every read of another seller's shop (Q: the
         shop's first read, R: a later read) with its quantity, and every sale (S). The traded non-equipment items of
         the feed. Nothing is sampled and no order of ours is needed to see an offer.
FAIR     the live formula as each hourly refresh built it (research/regime_fair/replay.py's saved path), held by a PC
         from LAG after the refresh; an item is priced from its MIN_SALES-th sale on.
RULE     today's, step by step as buyer.py decides a read listing: a piece's fair 40,000+, a stackable's 10,000+, a new NX
         item's fair cut, the whole offer of a stackable / one piece, 10,000+ profit at our list, price at or under the
         S-curve's bid; never a blocked seller. A listing read again within REPEAT_MIN is the same offer: decided once.
FILTER   buy only if price <= b x the lowest other seller's offer read in the last `window` minutes and on the server
         (read `lag` s or more ago; PCs upload every 60 s). An offer is known gone only through a buy the filter itself
         let through, GONE_S after we saw it. No other offer: bought as now. Decided in time order, item by item.
OUTCOME  each unit: 0.97 x our list price (buy_rule.store_price) at the median of the item's next 5 sales 30+ min later,
         less the price. None later in the data: its last 5 sales, flagged. This is the only forward look.
Also UNIVERSE B: every SOLD listing (someone bought it before we read the shop) as if it had been an offer at that
moment: what faster scrapers would have met. No gone rule there (the floor).
"""
import datetime as D
import gzip
import json
import math
import os
import sys
from array import array

import numpy as np

repo, feed_p, path_p, orders_p, out_p = sys.argv[1:6]
sys.path.insert(0, repo)
import buy_rule as BR  # noqa: E402
import fair_formula as F  # noqa: E402
import trade_items  # noqa: E402

# STORE_CHECK=1: the server's own module (low_offers.py, in <repo>) is fed the same offers in the order the server gets
# them (each `lag` 60 s after its read) and judges the same orders at b 0.85 / 30 min: saved as acc_store beside acc.
STORE_CHECK = bool(os.environ.get("STORE_CHECK"))
if STORE_CHECK:
    import low_offers as L  # noqa: E402
store_acc = []

MIN = 60_000
LAG = 3 * MIN            # a PC holds a refresh's fair this long after it (replay.py's)
REPEAT_MIN, GONE_S, WMAX = 60, 60, 180
VARIANTS = [(f"b {b:.2f}", b, 30, 60, True) for b in (0.80, 0.85, 0.87, 0.90, 0.95)]
for b in (0.85, 0.87):
    VARIANTS += [(f"b {b:.2f} window 15", b, 15, 60, True), (f"b {b:.2f} window 60", b, 60, 60, True), (f"b {b:.2f} window 180", b, 180, 60, True),
                 (f"b {b:.2f} lag 120 s", b, 30, 120, True), (f"b {b:.2f} lag 300 s", b, 30, 300, True), (f"b {b:.2f} nothing known gone", b, 30, 60, False)]
VARIANTS.append(("b 0.875", 0.875, 30, 60, True))   # (owner, 2026-12-08: "what line 10, 12.5, 15 percent would make most money")
VARIANTS += [(f"b 0.875 window {w}", 0.875, w, 60, True) for w in (10, 15, 20, 45, 60, 90)]
# (a tuple of windows: the lowest offer of the shortest window that has one, "now" first, then 30, then 60 min)
VARIANTS += [("b 0.875 chain 10-30-60", 0.875, (10, 30, 60), 60, True), ("b 0.875 chain 15-30-60", 0.875, (15, 30, 60), 60, True)]   # (owner, 2026-12-08: "check if 30min is better or 60min")

# the items the buyer really buys (buyer.traded: trade_items.buy_ids, no time-limited item such as Item Megaphone; the
# first run without this "bought" 1,922 megaphone lots the live rule never orders), less the NX items a tooltip or packet
# read says are untradable after a transaction (buyer.nx_blocked; one never read counts as buyable here)
import sqlite3  # noqa: E402
_g = sqlite3.connect(f"file:{os.environ.get('GAME_DB', '/home/bob/MapleMarket/central/central.db')}?mode=ro", uri=True)
BUY = set(trade_items.buy_ids(_g)) - {i for i, x in dict(_g.execute("SELECT item_id, untradable FROM nx_trade_reads ORDER BY id")).items() if x}
_g.close()
feed = {r["item_id"]: r for r in json.load(open(feed_p))["items"] if r["kind"] != "equip piece" and r["item_id"] in BUY}
COUPON = 2430045   # research/lean/feed.py's PALETTE_COUPON: every NX item's fair is at least its fair / 5 (nx_fair; owner, 2026-12-07)
O = {k: array(c) for k, c in (("lid", "q"), ("item", "q"), ("t", "q"), ("pe", "d"), ("sk", "q"), ("exp", "b"), ("qty", "q"), ("bundle", "q"), ("first", "b"))}
S = {k: array(c) for k, c in (("item", "q"), ("t", "q"), ("pe", "d"), ("qty", "q"), ("sk", "q"), ("exp", "b"))}
perm, seen_all = set(), [0, 0]
for path in sys.argv[6:]:
    for line in gzip.open(path, "rt"):
        c = line[0]
        if c == "Q" or c == "R":
            p = line.rstrip("\n").split(",")
            seen_all[0] += 1
            item = int(p[2])
            if item in feed:
                for k, v in zip(("lid", "item", "t", "pe", "sk", "exp", "qty", "bundle", "first"),
                                (int(p[1]), item, int(p[3]), float(p[4]), int(p[5]), int(p[6]), int(float(p[7])), int(float(p[8])), c == "Q")):
                    O[k].append(v)
        elif c == "S":
            p = line.rstrip("\n").split(",")
            seen_all[1] += 1
            item = int(p[2])
            if item in feed or item == COUPON:
                for k, v in zip(("item", "t", "pe", "qty", "sk", "exp"), (item, int(p[3]), float(p[4]), int(float(p[5])), int(p[6]), int(p[9]))):
                    S[k].append(v)
        elif c == "P":
            perm.add(int(line.rstrip("\n").split(",")[1]))
    print(path.split("/")[-1], f"{len(O['lid']):,} offers, {len(S['item']):,} sales of the traded items so far", flush=True)
O = {k: np.frombuffer(v, dtype=v.typecode) for k, v in O.items()}
S = {k: np.frombuffer(v, dtype=v.typecode) for k, v in S.items()}
permv = np.array(sorted(perm), dtype="q")
cap = lambda items: np.array([F.PRICE_MAX.get(int(i), np.inf) for i in items])   # noqa: E731
ko = ~((O["exp"] == 1) & np.isin(O["item"], permv)) & (O["pe"] > 0) & (O["t"] > 0)
u = np.unique(O["item"])
ko &= O["pe"] <= cap(u)[np.searchsorted(u, O["item"])]
u = np.unique(S["item"])
ks = ~((S["exp"] == 1) & np.isin(S["item"], permv)) & (S["pe"] > 0) & (S["t"] > 0) & (S["pe"] <= cap(u)[np.searchsorted(u, S["item"])])
oo = np.lexsort((O["lid"][ko], O["t"][ko], O["item"][ko]))
O = {k: v[ko][oo] for k, v in O.items()}
os_ = np.lexsort((S["t"][ks], S["item"][ks]))
S = {k: v[ks][os_] for k, v in S.items()}
S["lp"] = np.log10(S["pe"])
P = np.load(path_p)
po = np.lexsort((P["t"], P["item"]))
P_item, P_t, P_lf = P["item"][po], P["t"][po], P["lf"][po]
utc = lambda t: D.datetime.fromtimestamp(t / 1000, D.timezone.utc).strftime("%m-%d %H:%M")   # noqa: E731
print(f"DATA: {seen_all[0]:,} unsold offers and {seen_all[1]:,} sales read in all (every non-equipment item); of the {len(feed)} traded items: "
      f"{len(O['t']):,} offers ({int(O['first'].sum()):,} first reads, {int((O['first'] == 0).sum()):,} later reads) and {len(S['t']):,} sales, "
      f"{utc(int(O['t'].min()))} to {utc(int(O['t'].max()))} UTC; fair path to {utc(int(P_t.max()))}", flush=True)


def span(arr, item):
    return np.searchsorted(arr, item, "left"), np.searchsorted(arr, item, "right")


BLOCK = np.array(sorted(trade_items.BLOCKED_SELLER_IDS), dtype="q")
_a, _b = span(P_item, COUPON)
cp_t, cp_lf = P_t[_a:_b] + LAG, P_lf[_a:_b]
_a, _b = span(S["item"], COUPON)
cs_t, cs_lp = S["t"][_a:_b], S["lp"][_a:_b]
print(f"NX floor: the coupon's fair path has {len(cp_t):,} points, {len(cs_t):,} sales of it", flush=True)
rec = {k: [] for k in ("uni", "item", "t", "pe", "units", "sk", "lid", "first", "fair", "ownfair", "low", "nother", "value", "own", "later", "vol72", "acc", "n10", "n15", "n60")}
for iid, row in sorted(feed.items()):
    a, b = span(O["item"], iid)
    sa, sb = span(S["item"], iid)
    pa, pb = span(P_item, iid)
    if pb == pa or sb == sa:
        continue
    ot, ope, osk = O["t"][a:b], O["pe"][a:b], O["sk"][a:b]
    st, slp, sq = S["t"][sa:sb], S["lp"][sa:sb], S["qty"][sa:sb]
    cq = np.r_[0, np.cumsum(sq)]
    pt, plf = P_t[pa:pb] + LAG, P_lf[pa:pb]
    stack = row["kind"] == "stackable"
    newnx = row["kind"] == "NX piece" and row.get("group", "NX") == "NX"
    first_seen = row.get("first_seen_ms")
    floored = row.get("group") == "NX" and iid // 10000 not in trade_items.RECHARGE and len(cp_t) > 0

    def decide(t, pe, units, sk):
        """The indices the rule orders, in time order."""
        k = np.searchsorted(pt, t, "right") - 1
        fown = fv = np.where(k >= 0, 10 ** plf[np.clip(k, 0, None)], 0.0)
        if floored:   # (an NX item's fair: at least the coupon's / 5)
            kf = np.searchsorted(cp_t, t, "right") - 1
            fv = np.where((k >= 0) & (kf >= 0), np.maximum(fv, 10 ** cp_lf[np.clip(kf, 0, None)] / 5), fv)
        ok = (k >= 0) & (np.searchsorted(st, t, "left") >= BR.MIN_SALES) & (pe <= BR.S_CEILING * fv) & ~np.isin(sk, BLOCK)
        if not stack:
            ok &= fv >= BR.PIECE_MIN_FAIR
        out = []
        for i in np.nonzero(ok)[0]:
            ft = fv[i] * BR.new_nx_share(first_seen, int(t[i])) if newnx else fv[i]
            if (BR.min_fair_ok(stack, fv[i], iid) and BR.lot_pays(stack, ft, pe[i], int(units[i]), iid)
                    and BR.units_trigger(None, stack, int(units[i]), ft, pe[i], None, item_id=iid) > 0):
                out.append(i)
        return np.array(out, dtype="q"), fv, fown

    def outcome(t):
        j = np.searchsorted(st, t + 30 * MIN, "left")
        nxt = slp[j:j + 5]
        later = len(nxt) > 0
        if not later:
            nxt = slp[-5:]
        v72 = cq[np.searchsorted(st, t + 72 * 60 * MIN, "right")] - cq[np.searchsorted(st, t, "right")]
        own = val = 0.97 * BR.store_price(10 ** float(np.median(nxt)), 1.0)
        if floored and len(cs_t):   # (an NX item is worth at least a fifth of the coupon: the next 5 sales of the coupon)
            j = np.searchsorted(cs_t, t + 30 * MIN, "left")
            c = cs_lp[j:j + 5] if j < len(cs_t) else cs_lp[-5:]
            val = max(val, 0.97 * BR.store_price(10 ** float(np.median(c)) / 5, 1.0))
        return val, own, later, int(v72)

    def low_of(t, sk, w, lag, gone):
        lo, hi = np.searchsorted(ot, t - w * MIN, "right"), np.searchsorted(ot, t - lag * 1000, "right")
        if hi <= lo:
            return None, 0
        m = osk[lo:hi] != sk
        for known, gs, gp in gone:
            if known <= t:
                m &= ~((osk[lo:hi] == gs) & (ope[lo:hi] == gp))
        return (float(ope[lo:hi][m].min()), int(m.sum())) if m.any() else (None, 0)

    for uni, (t, pe, sk, units, lid, first) in enumerate((
            (ot, ope, osk, np.where(O["qty"][a:b] > 0, O["qty"][a:b], O["bundle"][a:b]) if stack else np.ones(b - a, "q"), O["lid"][a:b], O["first"][a:b]),
            (st, S["pe"][sa:sb], S["sk"][sa:sb], np.maximum(sq, 1) if stack else np.ones(sb - sa, "q"), np.zeros(sb - sa, "q"), np.ones(sb - sa, "b")))):
        idx, fv, fown = decide(t, pe, units, sk)
        if uni == 0 and len(idx):   # a listing read again within REPEAT_MIN: the same offer
            keep, last = [], {}
            for i in idx:
                key = (int(sk[i]), float(pe[i]))
                if key in last and 0 < t[i] - last[key] <= REPEAT_MIN * MIN:
                    continue
                last[key] = int(t[i])
                keep.append(i)
            idx = np.array(keep, dtype="q")
        if not len(idx):
            continue
        acc = np.ones((len(idx), len(VARIANTS)), dtype=bool)
        for vi, (_, bb, w, lag, use_gone) in enumerate(VARIANTS):
            gone = []
            for n, i in enumerate(idx):
                low = next((x for x in (low_of(int(t[i]), int(sk[i]), w1, lag, gone)[0] for w1 in (w if isinstance(w, tuple) else (w,)))
                            if x is not None), None)
                acc[n, vi] = low is None or pe[i] <= bb * low
                if acc[n, vi] and use_gone and uni == 0:
                    gone.append((int(t[i]) + GONE_S * 1000, int(sk[i]), float(pe[i])))
        if STORE_CHECK:
            sto, j, key = L.Store(), 0, str(iid)
            for i in idx:
                at = int(t[i])
                while j < len(ot) and ot[j] + 60_000 <= at:
                    sto.add_scan(int(ot[j]), int(osk[j]), None, [{"item_id": iid, "price": float(ope[j]), "bundle_size": 1, "sold": 0}])
                    j += 1
                okb = not L.over_line(float(pe[i]), sto.lows(key, at, seller_id=int(sk[i])), 0.85)
                if okb and uni == 0:
                    sto.take(at, int(sk[i]), None, key, float(pe[i]))
                store_acc.append(okb)
        for n, i in enumerate(idx):
            low, nother = low_of(int(t[i]), int(sk[i]), 30, 60, ())
            value, own, later, v72 = outcome(int(t[i]))
            for w1 in (10, 15, 60):   # (how many other sellers' offers each window holds: none = bought as now)
                rec[f"n{w1}"].append(low_of(int(t[i]), int(sk[i]), w1, 60, ())[1])
            for k, v in zip(("uni", "item", "t", "pe", "units", "sk", "lid", "first", "fair", "ownfair", "low", "nother", "value", "own", "later", "vol72"),
                            (uni, iid, int(t[i]), float(pe[i]), int(units[i]), int(sk[i]), int(lid[i]), int(first[i]), float(fv[i]), float(fown[i]), low or 0.0, nother,
                             value, own, later, v72)):
                rec[k].append(v)
            rec["acc"].append(acc[n])

# every real order against the offers: is it in the data, and does the replay order it too
ms = lambda s: int(D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)   # noqa: E731
MATCH_S = 30   # an order's seen_at against its shop read's time (the first run's 3 s left 10 real orders unmatched: 5 to 16 s apart)
keyset = {}
for n in range(len(rec["t"])):
    if rec["uni"][n] == 0:
        keyset.setdefault((rec["item"][n], round(rec["pe"][n])), []).append((rec["t"][n], n))
om = {k: [] for k in ("id", "item", "t", "pe", "fair", "found", "trig", "bought", "rfair")}
for o in json.load(open(orders_p)):
    i = o["item_id"]
    if i not in feed or o["purpose"] == "npc" or not o["seen_at"]:
        continue
    t = ms(o["seen_at"])
    pe = o["price"] if i // 10000 in trade_items.RECHARGE else o["price"] / (o["bundle_size"] or 1)
    a, b = span(O["item"], i)
    lo, hi = a + np.searchsorted(O["t"][a:b], t - MATCH_S * 1000, "left"), a + np.searchsorted(O["t"][a:b], t + MATCH_S * 1000, "right")
    found = bool((np.abs(O["pe"][lo:hi] - pe) <= max(0.5, 1e-6 * pe)).any())
    near = min(keyset.get((i, round(pe)), ()), key=lambda r: abs(r[0] - t), default=None)
    trig = near[1] if near and abs(near[0] - t) <= MATCH_S * 1000 else -1
    for k, v in zip(om, (o["id"], i, t, pe, o["fair"] or 0, found, trig, (o["result"] or "").startswith("bought"), rec["fair"][trig] if trig >= 0 else 0.0)):
        om[k].append(v)
if STORE_CHECK:
    a85 = np.array(rec["acc"], dtype=bool)[:, [v[0] for v in VARIANTS].index("b 0.85")]
    sa = np.array(store_acc, dtype=bool)
    print(f"low_offers.py against the replay's own b 0.85: {int((a85 == sa).sum()):,} of {len(sa):,} verdicts the same; "
          f"store lets through {int((sa & ~a85).sum())} more, refuses {int((~sa & a85).sum())} more", flush=True)
np.savez(out_p, variants=np.array([v[0] for v in VARIANTS]), acc=np.array(rec["acc"], dtype=bool), acc_store=np.array(store_acc, dtype=bool),
         **{k: np.array(v) for k, v in rec.items() if k != "acc"}, **{"o_" + k: np.array(v) for k, v in om.items()},
         data_end=int(O["t"].max()), n_offers=len(O["t"]), n_sales=int((S["item"] != COUPON).sum()))
u = np.array(rec["uni"])
print(f"the rule orders {int((u == 0).sum()):,} of the {len(O['t']):,} offers; and would have wanted {int((u == 1).sum()):,} of the {len(S['t']):,} sold listings; "
      f"real orders checked {len(om['id']):,}: in the data {sum(om['found']):,}")
