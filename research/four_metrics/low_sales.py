"""A quick equipment buy backtest that also buys variants with 1 or 2 identical sales (owner, 2026-12-07: "see if higher
fair in lower identical sales actually filter out the bad ones and keep the good ones"; "what would be the filters that
makes the most profit and does the least trades"). The real rule prices every offer (equip_feed.price, IDENT_MIN 1) on a
group rebuilt from the research points as of the offer: its sales, its quotes of the last 6 h as asks and of the last 3
days as unsold copies. Offers: the quotes (a shop opening's first read) of the last DAYS days. One buy a copy.

    python low_sales.py <central.db> <four_metrics.db> <points.db> <end ms> <out.json>
  profit  0.97 x the lower of our list price and 0.98 x the middle of the next 5 identical sales of other copies, less
          the price paid;  never resold: no such sale in the data
"""
import json
import math
import sqlite3
import statistics
import sys
import time

import numpy as np

WT = "/home/bob/MapleMarket/.claude/worktrees/four-fair"
sys.path[:0] = [WT]
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402

src, state, points, end_ms, out_path = sys.argv[1:6]
db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
st = sqlite3.connect(f"file:{state}?mode=ro", uri=True)
pdb = sqlite3.connect(f"file:{points}?mode=ro", uri=True)
EF.IDENT_MIN = 1
if len(sys.argv) > 6:   # the quote guard tried: a quote median more than this many times from the sales median counts for nothing
    _fair, _gap = F.fair, math.log10(float(sys.argv[6]))
    F.fair = lambda s, ns, q, nq, prem: s if s is not None and q is not None and abs(q - s) > _gap else _fair(s, ns, q, nq, prem)
DAYS, SLACK, HD = 14.0, 1.15, F.HALF_D
END = float(end_ms) / 86_400_000 + 2440587.5
T0 = END - 40
ms = lambda jd: int(round((jd - 2440587.5) * 86_400_000))   # noqa: E731
CAP, LP = EF.CURVE["cap"], math.log10(F.PREMIUM["equipment"])


def wmed(lps, half):
    """fair_formula.wmedian on a numpy array."""
    lps = lps[-max(int(6 * half), 20):]
    n = len(lps)
    o = np.argsort(lps, kind="stable")
    c = np.cumsum((0.5 ** ((n - 1 - np.arange(n)) / half))[o])
    return float(lps[o][np.searchsorted(c, c[-1] / 2)])


def quote_info(lid, cache):
    if lid not in cache:
        cache[lid] = db.execute("SELECT l.serial, c.seller FROM listings l JOIN scans c ON c.id = l.scan_id WHERE l.id = ?", (lid,)).fetchone() or (None, None)
    return cache[lid]


def sale_info(sid, cache):
    if sid not in cache:
        cache[sid] = db.execute("SELECT l.serial, c.seller FROM sales x JOIN scans c ON c.id = x.scan_id LEFT JOIN listings l ON l.id = x.listing_id "
                                "WHERE x.id = ?", (sid,)).fetchone() or (None, None)
    return cache[sid]


exc = EF.excluded()
groups = [(item, key, gid) for item, key, gid in st.execute("SELECT item, variant, gid FROM grp WHERE variant IS NOT NULL AND s_n >= 1 AND q_n >= 1")
          if item not in exc]
buys, bought, t_start, n_off, n_cand = [], set(), time.time(), 0, 0
for gi, (item, key, gid) in enumerate(groups):
    rows = pdb.execute("SELECT side, t, id, price FROM pts WHERE gid = ? ORDER BY side, t, id", (gid,)).fetchall()
    s_rows, q_rows = [r for r in rows if r[0] == 0], [r for r in rows if r[0] == 1]
    tq = np.array([r[1] for r in q_rows])
    j_lo = int(np.searchsorted(tq, END - DAYS))
    if not s_rows or j_lo == len(tq):
        continue
    ts, sp = np.array([r[1] for r in s_rows]), np.array([r[3] for r in s_rows])
    qp = np.array([r[3] for r in q_rows])
    sid, qid, ls, lq = [r[2] for r in s_rows], [r[2] for r in q_rows], np.log10(sp), np.log10(qp)
    es = np.concatenate([[0.0], np.cumsum(2 ** ((ts - T0) / HD))])
    eq = np.concatenate([[0.0], np.cumsum(2 ** ((tq - T0) / HD))])
    ks, jq = np.searchsorted(ts, tq, side="left"), np.searchsorted(tq, tq, side="left")
    s_cache, q_cache, sc, qc = {}, {}, {}, {}
    for j in range(j_lo, len(tq)):
        k = int(ks[j])
        if k == 0:
            continue
        n_off += 1
        t = float(tq[j])
        dec = 2 ** (-(t - T0) / HD)
        n20 = dec * (es[k] - es[max(0, k - 20)])
        if k not in s_cache:
            ns_new = es[k] * 2 ** (-(ts[k - 1] - T0) / HD)
            s_cache[k] = (wmed(ls[max(0, k - 120):k], F.half_n(ns_new, F.SALES)), ns_new)
        s_med, ns_new = s_cache[k]
        jb = int(jq[j])
        if jb and jb not in q_cache:
            nq_new = eq[jb] * 2 ** (-(tq[jb - 1] - T0) / HD)
            q_cache[jb] = (wmed(lq[max(0, jb - 300):jb], F.half_n(nq_new, F.QUOTES)), nq_new)
        q_med, nq_new = q_cache[jb] if jb else (None, 0.0)
        fair = 10 ** F.fair(s_med, dec * es[k], q_med, dec * eq[jb], F.PREMIUM["equipment"])
        price = float(qp[j])
        # (the rule's bid is never over cap x fair x chance; SLACK: the offer's own seller's sales left out can move both)
        if fair * SLACK < EF.MIN_FAIR or price > SLACK * CAP * fair * n20 / (n20 + EF.CHANCE_A):
            continue
        serial, seller = quote_info(qid[j], qc)
        sk = EF.serial_key(serial)
        if not serial or (item, sk) in bought:
            continue
        n_cand += 1
        t_ms = ms(t)
        sales = [[float(sp[i]), *sale_info(sid[i], sc)[::-1], ms(float(ts[i]))] for i in range(max(0, k - 120), k)]
        sold = {EF.serial_key(sale_info(sid[i], sc)[0]) for i in range(int(np.searchsorted(ts, t - EF.STOOD_D - 0.01)), k)}
        asks, stood = {}, {}
        for i in range(int(np.searchsorted(tq, t - EF.STOOD_D)), j):   # (time order: a copy's latest listing stays)
            c, s = quote_info(qid[i], qc)
            row = [float(qp[i]), s, c]
            if EF.serial_key(c) not in sold:
                stood[EF.serial_key(c)] = row
            if tq[i] >= t - 0.25:
                asks[EF.serial_key(c)] = row
        g = {"s": sales[-20:], "s0": sales[:-20], "a": list(asks.values()), "w": list(stood.values()), "ns": ns_new, "nt": ms(float(ts[k - 1])),
             "q": 10 ** q_med if jb else None, "nq": nq_new, "nqt": ms(float(tq[jb - 1])) if jb else None}
        p = EF.price(g, seller, serial, now_ms=t_ms)
        if p is None or p["sell"] < EF.MIN_FAIR or price > p["bid"] or not BR.lot_pays(False, p["sell"], price):
            continue
        bought.add((item, sk))
        nxt = [float(sp[i]) for i in range(int(np.searchsorted(ts, t, side="right")), len(ts)) if EF.serial_key(sale_info(sid[i], sc)[0]) != sk][:5]
        profit = None if not nxt else 0.97 * min(BR.store_price(p["sell"], BR.LIST_AT), 0.98 * statistics.median(nxt)) - price
        buys.append({"key": f"{item}|{key}", "gid": gid, "t": t_ms, "price": price, "n": p["n"], "N": p["N"], "sell": p["sell"], "fair": p["fair"],
                     "bid": p["bid"], "s_med": p["s_med"], "q_med": p["q_med"], "profit": profit})
    if gi % 4000 == 0:
        print(f"{gi:,}/{len(groups):,} groups, {n_off:,} offers, {n_cand:,} priced by the rule, {len(buys)} buys, {time.time() - t_start:.0f} s", flush=True)
json.dump(buys, open(out_path, "w"))
print(f"done: {n_off:,} offers, {n_cand:,} priced by the rule, {len(buys)} buys, {time.time() - t_start:.0f} s")
