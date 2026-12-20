"""Last 7 days of the market against the live fair (owner, 2026-12-20: "pull all sales and quotes data for items we
trade. 1. What are all the items where expected profit >=500k that we did not trade on ... 2. what are all the items that
from sales data was sold >= 1.2x fair and >=100k excess of price over fair").

The fair at any moment: fair_formula's live rule replayed refresh by refresh (every STEP) over the whole tape, as
research/smooth_medians/replay.py's "live" (the smoothed blend, k = 1, never under the lower median). Each offer and sale
is judged against the fair as the refresh before it left it.
  offers  every listing of a shop session's first read, unsold, price over 0 (market_tape.quotes plus where/who)
  deals   offers in the window whose expected profit (pricing.profit: our store's price at that fair, after the fee, less
          the price; times the units listed) is DEAL_MIN or more, items we trade only (not_traded.json out)
  high    sales in the window at HIGH_X x fair or more and HIGH_OVER or more over it
Our side from the server: buy_orders (ops.db) and the no-order offers (edge.db), fetched to <out>/orders.json and
<out>/offers.json (see README in the out folder).

    .venv/bin/python research/deals_7d/build.py <out folder> [--days 7]
Not modelled: the 3x ask cap, PRICE_MAX and the Work Gloves' fixed H (the same as replay.py); equipment copies without
readable slots (no group) are left out.
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import fair_formula as F  # noqa: E402
import market_tape as T  # noqa: E402
import pricing as P  # noqa: E402

STEP_D = 15 / 1440      # the refresh every 15 min
DEAL_MIN = 500_000
HIGH_X, HIGH_OVER = 1.2, 100_000


def fade(n, nt, now):
    return 0.0 if nt is None or not n else n * 0.5 ** (max(0.0, now - nt) / F.HALF_D)


def wmed(vals, half):
    if len(vals) == 1:
        return vals[0]
    v = np.asarray(vals)
    w = 0.5 ** ((len(v) - 1 - np.arange(len(v))) / half)
    o = np.argsort(v, kind="stable")
    c = np.cumsum(w[o])
    return float(v[o][np.searchsorted(c, c[-1] / 2)])


def fairs(s_g, s_t, s_lp, q_g, q_t, q_lp, prem_of, want_s, want_q):
    """As it stood before each wanted sale / quote (arrays aligned with the inputs, NaN: none): the live fair (log10),
    the lower (fair_min, log10: what we buy on) and the group's sales before."""
    fs, fq = np.full(len(s_g), np.nan), np.full(len(q_g), np.nan)
    ls, lq = np.full(len(s_g), np.nan), np.full(len(q_g), np.nan)
    ns_s, ns_q = np.zeros(len(s_g), np.int64), np.zeros(len(q_g), np.int64)
    o_s, o_q = np.lexsort((s_t, s_g)), np.lexsort((q_t, q_g))
    gs, gq = s_g[o_s], q_g[o_q]
    groups = np.union1d(gs, gq)
    ss, se = np.searchsorted(gs, groups, "left"), np.searchsorted(gs, groups, "right")
    qs, qe = np.searchsorted(gq, groups, "left"), np.searchsorted(gq, groups, "right")
    ks, kq = F.keep(F.SALES), F.keep(F.QUOTES)
    for gi, g in enumerate(groups.tolist()):
        si, qi = o_s[ss[gi]:se[gi]], o_q[qs[gi]:qe[gi]]
        if not (want_s[si].any() or want_q[qi].any()):
            continue
        prem = prem_of(g)
        st, sl, qt, ql = s_t[si], s_lp[si], q_t[qi], q_lp[qi]
        bs, bq = np.floor(st / STEP_D).astype(np.int64), np.floor(qt / STEP_D).astype(np.int64)
        i = j = 0
        sales, quotes = [], []
        Ns = Nq = 0.0
        Nst = Nqt = None
        cur, low, prev_b, prev_n, nsales = None, None, None, 0.0, 0
        for b in np.union1d(bs, bq).tolist():
            i2, j2 = i, j
            while i2 < len(bs) and bs[i2] == b:
                i2 += 1
            while j2 < len(bq) and bq[j2] == b:
                j2 += 1
            if cur is not None:   # (this bucket's points judged by the fair the refresh before left)
                fs[si[i:i2]], fq[qi[j:j2]] = cur, cur
                ls[si[i:i2]], lq[qi[j:j2]] = low, low
            ns_s[si[i:i2]], ns_q[qi[j:j2]] = nsales, nsales
            nsales += i2 - i
            for k in range(i, i2):
                Ns, Nst = fade(Ns, Nst, st[k]) + 1.0, st[k]
            for k in range(j, j2):
                Nq, Nqt = fade(Nq, Nqt, qt[k]) + 1.0, qt[k]
            sales.extend(sl[i:i2].tolist())
            quotes.extend(ql[j:j2].tolist())
            del sales[:-ks], quotes[:-kq]
            n = (i2 - i) + F.Q_SAY * (j2 - j)
            i, j = i2, j2
            now = (b + 1) * STEP_D
            ns, nq = fade(Ns, Nst, now), fade(Nq, Nqt, now)
            S = wmed(sales, F.half_n(ns, F.SALES)) if sales else None
            Q = wmed(quotes, F.half_n(nq, F.QUOTES)) if quotes else None
            raw = F.fair(S, ns, Q, nq, prem)
            if raw is not None:
                low = F.fair_min(S, Q, prem)
                cur = F.smooth(cur, raw, n, prev_n if prev_b == b - 1 else 0.0, low)
            prev_b, prev_n = b, n
    return fs, fq, ls, lq, ns_s, ns_q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--days", type=float, default=7.0)
    a = ap.parse_args()
    t0 = time.time()
    s, q = T.sales(), T.quotes()
    with T.meta() as db:
        info = {i: (F.kind(i, c, x), n) for i, c, x, n in db.execute("SELECT item_id, category, is_cash, name FROM game_items")}
    eq_groups = set(s["group"][s["equip"]].tolist()) | set(q["group"][q["equip"]].tolist())
    prem_of = lambda g: F.PREMIUM["equipment"] if g in eq_groups else F.PREMIUM[info.get(g, ("NX",))[0]]  # noqa: E731
    end = max(s["t"].max(), q["t"].max())
    lo = end - a.days
    ok_s, ok_q = s["group"] != 0, q["group"] != 0
    want_s, want_q = (s["t"] >= lo) & ok_s, (q["t"] >= lo) & ok_q
    print(f"tape to {end:.4f} (jd); {want_s.sum():,} sales and {want_q.sum():,} offers in the window", flush=True)
    sel_s, sel_q = np.flatnonzero(ok_s), np.flatnonzero(ok_q)
    fs, fq, ls, lq, ns_s, ns_q = fairs(s["group"][sel_s], s["t"][sel_s], s["lp"][sel_s], q["group"][sel_q], q["t"][sel_q], q["lp"][sel_q],
                   prem_of, want_s[sel_s], want_q[sel_q])
    print(f"fairs replayed in {time.time() - t0:.0f} s", flush=True)
    import trade_items
    not_traded = {i for i in set(s["item"].tolist()) | set(q["item"].tolist()) if trade_items.not_traded(i)}

    # -- 2. sales well over fair
    high = []
    for k in np.flatnonzero(want_s[sel_s] & ~np.isnan(fs)):
        r = sel_s[k]
        each, fair = 10 ** s["lp"][r], 10 ** fs[k]
        if ns_s[k] >= 1 and each >= HIGH_X * fair and each - fair >= HIGH_OVER:
            it = int(s["item"][r])
            high.append({"sale_id": int(s["id"][r]), "item_id": it, "name": info.get(it, (None, str(it)))[1],
                         "kind": "equipment" if s["equip"][r] else info.get(it, ("?",))[0], "t": float(s["t"][r]),
                         "each": round(each), "fair": round(fair), "x": round(each / fair, 2), "over": round(each - fair),
                         "mesos": float(s["m"][r]), "traded": it not in not_traded,
                         "sales_before": int(ns_s[k])})

    # -- 1. offers with a large expected profit
    L = T.load("listings", ("id", "quantity", "bundle_size"))
    sc = T.load("scans", ("id", "seller", "channel", "room", "seller_id"))
    sellers = T.values("scans", "seller")
    lid = np.asarray(L["id"], np.int64)
    sid = np.asarray(sc["id"], np.int64)
    deals = []
    for k in np.flatnonzero(want_q[sel_q] & ~np.isnan(fq)):
        r = sel_q[k]
        it = int(q["item"][r])
        if it in not_traded:
            continue
        if ns_q[k] < 1 or np.isnan(lq[k]):
            continue   # (no sale of the group yet: no price we'd buy on)
        each, fair, low = 10 ** q["lp"][r], 10 ** fq[k], 10 ** lq[k]
        if each >= low:
            continue
        li = np.searchsorted(lid, q["id"][r])
        qty = int(L["quantity"][li]) if li < len(lid) and lid[li] == q["id"][r] and L["quantity"][li] > 0 else 1
        units = qty   # (the units on offer: a bundle's items count one each at the price each)
        prof = P.profit(low, each, units)   # (on the lower, as the buy rule)
        if prof < DEAL_MIN:
            continue
        si = np.searchsorted(sid, q["scan_id"][r])
        seller = sellers[sc["seller"][si]] if si < len(sid) and sc["seller"][si] >= 0 else None
        deals.append({"listing_id": int(q["id"][r]), "item_id": it, "name": info.get(it, (None, str(it)))[1],
                      "kind": "equipment" if q["equip"][r] else info.get(it, ("?",))[0], "t": float(q["t"][r]),
                      "each": round(each), "units": units, "fair": round(fair), "low": round(low),
                      "sales_before": int(ns_q[k]), "profit": round(prof),
                      "seller": seller, "channel": int(sc["channel"][si]), "room": int(sc["room"][si])})
    os.makedirs(a.out, exist_ok=True)
    json.dump({"end_jd": float(end), "days": a.days, "deals": deals, "high": high}, open(os.path.join(a.out, "rows.json"), "w"))
    print(f"{len(deals)} offers with {DEAL_MIN:,}+ expected profit; {len(high)} sales at {HIGH_X}x fair and {HIGH_OVER:,} over "
          f"({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
