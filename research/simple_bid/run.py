"""Every item and equipment variant with 1+ identical sale, bought by one line alone, and what the next sales paid (owner,
2026-12-21: "lets run a backtest on all items. if we just had .8* fair floor and removed chance, credible low and identical
sales factors, and also the new-item cut. but kept the .97*list - min profit and we evaluated it using the average of the
next 3 identical sales (if we have that, if we don't use 2, or 1, if none call it not sold)").

  list  the lower of the sales median and the quotes median / premium, refit every 15 minutes (:05 :20 :35 :50) on what
        had been read by then (fair_formula's medians; no palette floor of an NX piece)
  bid   min(0.80 x list, 0.97 x store price(list) - the kind's minimum profit); nothing else: no chance, credible low, 60-min
        cut, 12.5% line, identical-sales share, 5-sales minimum, new-item cut, not-traded or never-buy list
  buys  every unsold offer of a shop opening's first read (nearly all are read once) at or under the bid; one seller's same
        price (a copy: the same serial) seen again within a day of the last time is the same offer
  next  the identical sales seen after it, not the bought offer's own (same seller and price within 7 days; a copy's serial)
Beside each buy, what the live rule knows of it (chance, credible low, the hour's lowest offer, identical sales, a new item's
share), so any filter is judged on the same rows (analyse.py). Never bought: expiring copies, items untradable, our own
stores' and the blocked seller's offers.

    systemd-run --user --scope -p MemoryMax=3G .venv/bin/python research/simple_bid/run.py <out.json>     (the tape: tools/market_tape.py)
"""
import collections, json, math, os, sys, time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402
import market_tape as T  # noqa: E402
import pricing as P  # noqa: E402
import trade_items as TI  # noqa: E402

STEP, OFF = 15 / 1440, 5 / 1440
CAP = 0.80


def step_before(t):
    """The refit a moment t is judged on: the last :05 :20 :35 :50 before it (julian days)."""
    return np.ceil((t - 0.5 - OFF) / STEP - 1e-9) * STEP - STEP + OFF + 0.5


def wmed(v, half):
    """fair_formula.wmedian on an array, oldest first."""
    w = 0.5 ** ((len(v) - 1 - np.arange(len(v))) / half)
    o = np.argsort(v, kind="stable")
    c = np.cumsum(w[o])
    return float(v[o][np.searchsorted(c, c[-1] / 2)])


def half_n(n, lim):
    return min(lim[1], max(lim[0], n / F.N_PER))


def main(out):
    t0 = time.time()
    s, q = T.sales(), T.quotes()
    S0, L = T.load("sales", ("id", "listing_id", "source", "quantity")), T.load("listings", ("expires_at", "listed_quantity", "item_id", "quantity", "bundle_size"))
    sc = T.load("scans", ("seller", "seller_id", "shop_id", "channel", "room"))
    sellers = T.values("scans", "seller")
    code = {x: i for i, x in enumerate(sellers)}
    recode = np.array([code.get(x, -2) for x in T.values("sales", "seller")] + [-3])
    ours = {i for x, i in code.items() if x.lower() in {o.lower() for o in TI.OUR_SELLERS}}
    with T.meta() as db:
        info = {i: (n, c, x, d, u) for i, n, c, x, d, u in db.execute("SELECT item_id, name, category, is_cash, nx_period_days, untradeable FROM game_items")}
        limited = TI.time_limited_ids(db)
        nx_no = {i for i, u in db.execute("SELECT item_id, MAX(untradable) FROM nx_trade_reads GROUP BY item_id") if u}
        can = set(TI.tradeable_ids(db, etc=True)) - limited - nx_no
        listed = set(TI.buy_ids(db)) - nx_no
    exp = np.isfinite(T.num(L["expires_at"]))
    lasting = (np.asarray(L["listed_quantity"]) > 0) & ~exp
    perm = np.unique(np.asarray(L["item_id"])[lasting])
    # the sales: an expiring copy of a lasting item is another product; a scraper's copy of a sale our ledger has is none
    ps = np.searchsorted(np.asarray(S0["id"]), s["id"])
    lid = np.asarray(S0["listing_id"])[ps].astype(np.int64)
    sexp = np.where(lid > 0, exp[np.maximum(lid, 1) - 1], False)
    seller_s = recode[s["seller"]]
    own = np.asarray(S0["source"])[ps] == T.values("sales", "source").index("own")
    mine = np.isin(seller_s, list(ours))
    first_own = s["t"][own].min() if own.any() else np.inf
    ks = (s["group"] != 0) & ~(sexp & np.isin(s["item"], perm)) & ~(mine & ~own & (s["t"] >= first_own))
    qexp = exp[q["id"].astype(np.int64) - 1]
    # a quote: the first read of a shop's opening by its seller and shop ids, as the live fair's (level_store.Packer._first)
    a, b = np.asarray(sc["seller_id"]).astype(np.int64), np.asarray(sc["shop_id"]).astype(np.int64)
    o = np.lexsort((np.arange(len(a)), b, a))
    first = np.ones(len(a), bool)
    first[o[1:]] = (a[o][1:] != a[o][:-1]) | (b[o][1:] != b[o][:-1])
    first |= (a <= 0) | (b <= 0)
    kq = (q["group"] != 0) & ~(qexp & np.isin(q["item"], perm)) & first[q["scan_id"].astype(np.int64) - 1]
    # the NX ids of one name, category and period are one item (sales_fair.same_item)
    pool, to = {}, {}
    for i, (n, c, x, d, _) in info.items():
        if x:
            to[i] = pool.setdefault((n, c, d), i)
    def pooled(g, eq):
        u, inv = np.unique(g, return_inverse=True)
        return np.where(eq, g, np.array([to.get(int(i), int(i)) for i in u])[inv])
    sg, qg = pooled(s["group"][ks], s["equip"][ks]), pooled(q["group"][kq], q["equip"][kq])
    print(f"{len(sg):,} sales, {len(qg):,} quotes kept ({time.time() - t0:.0f} s)", flush=True)
    st, sl, sit, ssel = s["t"][ks], s["lp"][ks], s["item"][ks], seller_s[ks]
    sq = np.maximum(np.asarray(S0["quantity"])[ps][ks], 1)
    sid = np.asarray(s["id"])[ks]
    # only the quotes of groups with a sale that could leave the profit
    o = np.lexsort((st, sg)); sg, st, sl, sit, ssel, sq, sid = (a[o] for a in (sg, st, sl, sit, ssel, sq, sid))
    G, a, n = np.unique(sg, return_index=True, return_counts=True)
    keep = np.isin(qg, G)
    qi = np.flatnonzero(kq)[keep]; qg = qg[keep]
    o = np.lexsort((q["id"][qi], q["t"][qi], qg)); qi, qg = qi[o], qg[o]
    qt, ql, qid, qsc = q["t"][qi], q["lp"][qi], q["id"][qi].astype(np.int64), q["scan_id"][qi].astype(np.int64) - 1
    qx = qexp[qi]; qit = q["item"][qi]
    qsel, qacc = np.asarray(sc["seller"])[qsc], np.asarray(sc["seller_id"])[qsc]
    del q, s, lasting
    qa, qb = np.searchsorted(qg, G, "left"), np.searchsorted(qg, G, "right")
    first_item = {}
    o = np.argsort(st, kind="stable")
    ui, fi = np.unique(sit[o], return_index=True)
    first_item = dict(zip(ui.tolist(), st[o][fi].tolist()))
    data0 = st.min()
    fixed = {int.from_bytes(__import__("hashlib").blake2b(k.encode(), digest_size=8).digest(), "little", signed=True): h for k, h in F.SALES_HALF_FIXED.items()}
    rows, groups = [], 0
    for gi, g in enumerate(G.tolist()):
        i0, i1, j0, j1 = a[gi], a[gi] + n[gi], qa[gi], qb[gi]
        if j0 == j1:
            continue
        it = int(sit[i0]); inf = info.get(it)
        if inf is None:
            continue
        kind = P.fair_kind(it, inf[1], inf[2]); K = P.KINDS[kind]
        if kind != "Equipment" and it not in can and TI.item_group(it, inf[1], inf[2]) != "Setup":
            continue   # (expiring, or untradable)
        if (inf[4] or 0) or it in limited or it in nx_no:
            continue
        top = 10 ** sl[i0:i1].max()
        if P.bid(kind, top, 1.0, fair=top) <= 0:
            continue
        groups += 1
        gt, gl, ht, hl = st[i0:i1], sl[i0:i1], qt[j0:j1], ql[j0:j1]
        if it in F.PRICE_MAX:
            m = np.log10(F.PRICE_MAX[it]); w = gl <= m; gt, gl = gt[w], gl[w]; w = hl <= m
            if not w.all(): continue
        r = step_before(ht)                                 # each quote's refit
        ns_i = np.searchsorted(gt, r, "right")              # the sales it knew
        # S after each number of sales (its N as of the newest of them)
        z = gt[0]; pre = np.cumsum(2.0 ** (gt - z))
        Sof = np.full(len(gt) + 1, np.nan); Nof = np.zeros(len(gt) + 1)
        for k in np.unique(ns_i[ns_i > 0]).tolist():
            Nof[k] = pre[k - 1] * 2.0 ** -(gt[k - 1] - z)
            Sof[k] = wmed(gl[max(0, k - 60):k], fixed.get(g) or half_n(Nof[k], F.SALES))
        S = Sof[ns_i]
        with np.errstate(invalid="ignore"):
            cand = np.flatnonzero((ns_i > 0) & (hl <= S + math.log10(CAP) + 1e-9) & ~qx[j0:j1] & (10 ** hl < 0.97 * 10 ** S - K["min_profit"]))
        if not len(cand):
            continue
        zq = ht[0]; preq = np.cumsum(2.0 ** (ht - zq)); prem = math.log10(K["premium"])
        Qof, had = {}, {}
        for c in cand.tolist():
            k = int(ns_i[c]); m = int(np.searchsorted(ht, r[c], "right"))
            Q = nq = None
            if m:
                if m not in Qof:
                    nq = preq[m - 1] * 2.0 ** -(ht[m - 1] - zq)
                    Qof[m] = (wmed(hl[max(0, m - 300):m], half_n(nq, F.QUOTES)), nq)
                Q, nq = Qof[m]
            lower = 10 ** F.fair_min(S[c], Q, K["premium"])
            each = 10 ** hl[c]
            if each > P.bid(kind, lower, 1.0, fair=lower) * (1 + 1e-9):
                continue
            j = j0 + c
            if int(qsel[j]) in ours or int(qacc[j]) in TI.BLOCKED_SELLER_IDS:
                continue
            serial = EF.serial_key(T.texts("listings", "serial", [qid[j] - 1])[0]) if kind == "Equipment" else None
            t = ht[c]
            key = serial or (int(qsel[j]), round(each, 2))
            last, scan_was, cnt, bought = had.get(key, (-9, None, 0, 0))
            cnt = cnt + 1 if scan_was == qsc[j] else 1       # (several alike in one shop: each its own offer)
            if t - last > 1:
                bought = 0
            new = cnt > bought
            had[key] = (t, qsc[j], cnt, max(bought, cnt))
            if not new:
                continue
            # the next identical sales, not this offer's own
            i = int(np.searchsorted(gt, t, "right"))
            idx = np.arange(i, len(gt))
            own_ = (ssel[i0 + i:i0 + len(gt)] == qsel[j]) & (np.abs(10 ** gl[i:] / each - 1) < 1e-6) & (gt[i:] <= t + 7)
            nx = idx[~own_][:3]
            # what the live rule knows of it
            u = int(np.searchsorted(ht, t - (1.0 if kind == "Equipment" else 1 / 24), "left")); h = int(np.searchsorted(ht, t - 1 / 24, "left"))
            other = lambda lo: [(int(qsel[j0 + x]), 10 ** hl[x]) for x in range(lo, c + 1) if qsel[j0 + x] != qsel[j] and ht[x] <= t]
            by = {}
            for w, p in other(u):
                by[w] = min(p, by.get(w, 9e99))
            low = min((p for _, p in other(h)), default=None)
            ch = P.chance(Nof[k], nq or 0.0, lower)
            cl = P.credible_low(by.values(), P.bargain(kind, lower, ch)) if K["offers"] else None
            fs = first_item[it]; fs = fs if fs > data0 + P.NEW_DATA_DAYS else None
            share = P.new_share(kind, fs * 864e5 if fs else None, t * 864e5)
            Lq, Lb = int(L["quantity"][qid[j] - 1]), max(1, int(L["bundle_size"][qid[j] - 1]))
            units = max(Lb, Lq // Lb * Lb) if kind in ("Use", "Etc", "Scroll") and max(Lq, Lb) > 0 else 1
            rows.append({"g": g, "item": it, "name": inf[0], "kind": kind, "ck": None, "lid": int(qid[j]), "t": float(t), "each": float(each), "units": int(units),
                         "S": 10 ** float(S[c]), "Q": Q and 10 ** (Q - prem), "lower": lower, "ns": float(Nof[k]), "nq": float(nq or 0), "n": k, "age": float(t - gt[k - 1]),
                         "chance": ch, "cl": cl, "low": low, "nasks": len(by), "new": share, "first": float(t - first_item[it]), "seller": sellers[qsel[j]],
                         "on": bool(it in listed) if kind != "Equipment" else it not in EF.excluded(),
                         "next": [[float(gt[x] - t), float(10 ** gl[x]), int(sq[i0 + x])] for x in nx], "later": int(len(gt) - i - own_.sum()),
                         "ch": int(sc["channel"][qsc[j]]), "rm": int(sc["room"][qsc[j]])})
        if gi % 3000 == 0:
            print(f"  {gi:,} / {len(G):,} groups, {len(rows):,} buys ({time.time() - t0:.0f} s)", flush=True)
    st_rows = [r for r in rows if r["kind"] == "Equipment"]
    for r, x in zip(st_rows, T.texts("listings", "stats", [r["lid"] - 1 for r in st_rows])):
        r["ck"] = EF.copy_key(x)
    json.dump({"from": float(data0), "to": float(qt.max()), "groups": groups, "rows": rows}, open(out, "w"))
    print(f"{groups:,} groups that could be bought, {len(rows):,} buys ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main(sys.argv[1])
