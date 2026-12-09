"""(research/scurve_refit/2026-12-08/newfair_equip.py with three additions for the lowest-offer filter's full replay, owner
2026-12-08: every first-read offer of every traded group saved (q_gid, q_t, q_price, q_seller, q_copy), each lot's point
id (lid), and the judge "nxt" for the sale lots too.)

The equipment lots the buy curve is refitted on, priced by main's equip_feed.price on the NEW fair (owner, 2026-12-08:
"refit the buy curves on the new fair ... fit on all data across all traded items").

    .venv/bin/python newfair_equip.py <checkout of main> <out.npz>

  traded  the variants the live rule prices: not on equip_excluded.json, 2+ identical sales by other sellers
          (IDENT_MIN), sell 60k+ (the owner's base copies at any fair)
  group   rebuilt as of each lot from four_metrics_points.db as research/four_metrics/fair3_replay.py does: its last 20
          sales and older ones for the median, sales N, the quote median and N (first reads), "a" the copies listed in
          the last 6 h, "w" those listed in the last 3 days and not seen sold
  lots    every identical sale and every first-read offer at or under base, with equip_feed.price's base and sell as of
          just before it (an offer over max(the last sales, quote median / premium) can't be under base: not priced);
          an offer also with its seller, its copy (serial) and "nxt", the middle of the next 5 identical sales of
          other copies (the replay's judge; NaN: never resold in the data)
"""
import math
import sqlite3
import sys
import time

import numpy as np

repo, out_path = sys.argv[1:3]
sys.path.insert(0, repo)
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402

C = "/home/bob/MapleMarket/central/"
t0 = time.time()
log = lambda m: print(f"{m} ({time.time() - t0:.0f} s)", flush=True)   # noqa: E731
db = sqlite3.connect(f"file:{C}central.db?mode=ro", uri=True)
st = sqlite3.connect(f"file:{C}four_metrics.db?mode=ro", uri=True)
pdb = sqlite3.connect(f"file:{C}four_metrics_points.db?mode=ro", uri=True)
half = lambda dt: 0.5 ** (dt / F.HALF_D)   # noqa: E731
ms = lambda jd: int(round((jd - 2440587.5) * 86_400_000))   # noqa: E731
lo = db.execute("SELECT MIN(id) FROM scans WHERE julianday(scanned_at) >= julianday('2026-12-04T00:00:00Z')").fetchone()[0]
reread = set(i for (i,) in db.execute(
    "SELECT l.id FROM scans c JOIN listings l ON l.scan_id = c.id WHERE c.id >= ? AND c.seller_id IS NOT NULL AND c.shop_id IS NOT NULL "
    "AND EXISTS (SELECT 1 FROM scans c2 INDEXED BY idx_scans_shop WHERE c2.seller_id = c.seller_id AND c2.shop_id = c.shop_id "
    "AND c2.id < c.id)", (lo,)))
exc = EF.excluded()
groups = [(item, key, gid) for item, key, gid, s_n in st.execute("SELECT item, variant, gid, s_n FROM grp WHERE variant IS NOT NULL")
          if s_n >= EF.IDENT_MIN and item not in exc]
log(f"{len(groups):,} groups")
KS, KQ, PREM = F.keep(F.SALES), F.keep(F.QUOTES), F.PREMIUM["equipment"]
L = {k: [] for k in ("item", "gid", "side", "t", "price", "base", "sell", "seller", "copy", "nxt", "base2", "N", "ns", "lid")}
QA = {k: [] for k in ("gid", "t", "price", "seller", "copy")}
n_priced, sellers, copies = 0, {}, {}


def info(sql, ids):
    out = {}
    for a in range(0, len(ids), 900):
        part = ids[a:a + 900]
        out.update({i: (sr, sl) for i, sr, sl in db.execute(sql % ",".join("?" * len(part)), part)})
    return out


for g_i, (item, key, gid) in enumerate(groups):
    allrows = pdb.execute("SELECT side, t, id, price FROM pts WHERE gid = ? ORDER BY t, side, id", (gid,)).fetchall()
    rows = [r for r in allrows if r[0] == 0 or r[2] not in reread]
    base_ok = EF.BASE_ANY_FAIR.get(item) == key
    s_info = info("SELECT x.id, l.serial, c.seller FROM sales x JOIN scans c ON c.id = x.scan_id LEFT JOIN listings l ON l.id = x.listing_id "
                  "WHERE x.id IN (%s)", [r[2] for r in rows if r[0] == 0])
    q_info = info("SELECT l.id, l.serial, c.seller FROM listings l JOIN scans c ON c.id = l.scan_id WHERE l.id IN (%s)",
                  [r[2] for r in allrows if r[0] == 1])
    for side, t, i, pr in allrows:   # (every read of every offer, a shop's later reads too: what "the lowest offer read in 30 min" sees)
        if side == 1:
            serial, sel = q_info.get(i, (None, None))
            sk = EF.serial_key(serial) if serial else None
            for k_, v in (("gid", gid), ("t", t), ("price", pr), ("seller", sellers.setdefault(sel, len(sellers))),
                          ("copy", copies.setdefault((item, sk), len(copies)) if sk else -1)):
                QA[k_].append(v)
    sales, listed, sold_at, mine = [], {}, {}, []
    ns = nq = 0.0
    nt = nqt = None
    lq, q = [], None
    for e, (side, t, i, pr) in enumerate(rows):
        if e % 200 == 199:
            listed = {c: v for c, v in listed.items() if v[0] >= t - EF.STOOD_D}
        serial, sel = (s_info if side == 0 else q_info).get(i, (None, None))
        sk = EF.serial_key(serial) if serial else None
        if len(sales) >= EF.IDENT_MIN and (side == 0 or pr <= max(max(r[0] for r in sales[-KS:]), (q or 0) / PREM)):
            now = ms(t)
            w = [row for c, (tl, row) in listed.items() if tl >= t - EF.STOOD_D and not (c in sold_at and sold_at[c] >= tl - 0.01)]
            a = [row for c, (tl, row) in listed.items() if tl >= t - 0.25]
            p = EF.price({"s": sales[-20:], "s0": sales[-KS:-20], "ns": ns, "nt": ms(nt), "a": a, "w": w,
                          "q": q, "nq": nq, "nqt": ms(nqt) if nqt else None}, sel, serial, now_ms=now)
            n_priced += 1
            # (base2: the base with the chance on the fair's own N, the group's sales less the ones left out, not the last 20 rows')
            b2 = p["base"] / p["chance"] * p["s_n"] / (p["s_n"] + EF.CHANCE_A) if p is not None else None
            if p is not None and (p["sell"] >= EF.MIN_FAIR or base_ok) and (side == 0 or pr <= max(p["base"], b2)):
                for k_, v in (("item", item), ("gid", gid), ("side", side), ("t", t), ("price", pr), ("base", p["base"]), ("sell", p["sell"]),
                              ("seller", sellers.setdefault(sel, len(sellers))),
                              ("copy", copies.setdefault((item, sk), len(copies)) if sk else -1), ("nxt", np.nan),
                              ("base2", b2), ("N", p["N"]), ("ns", p["s_n"]), ("lid", i)):
                    L[k_].append(v)
                mine.append((len(L["t"]) - 1, t, sk))
        if side == 0:
            sales.append([pr, sel, serial, ms(t)])
            ns = (ns * half(t - nt) if nt is not None else 0.0) + 1.0
            nt = t
            if sk:
                sold_at[sk] = t
        else:
            if sk:
                listed[sk] = (t, [pr, sel, serial])
            lq.append(math.log10(pr))
            nq = (nq * half(t - nqt) if nqt is not None else 0.0) + 1.0
            nqt = t
            del lq[:-KQ]
            q = 10 ** F.wmedian(lq, F.half_n(nq, F.QUOTES))
    if mine:   # the judge: the middle of the next 5 identical sales of other copies
        st_t = np.array([r[3] for r in sales]) / 86_400_000 + 2440587.5
        st_k = [EF.serial_key(r[2]) if r[2] else None for r in sales]
        for j, t, sk in mine:
            a = int(np.searchsorted(st_t, t, "right"))
            nx = [sales[b][0] for b in range(a, len(sales)) if st_k[b] != sk][:5]
            if nx:
                L["nxt"][j] = float(np.median(nx))
    if g_i % 1000 == 0:
        log(f"{g_i:,}/{len(groups):,} groups, {n_priced:,} priced, {len(L['t']):,} lots")
np.savez(out_path, **{k: np.array(v) for k, v in L.items()}, **{"q_" + k: np.array(v) for k, v in QA.items()})
side = np.array(L["side"])
log(f"done: {out_path}; lots: {int((side == 0).sum()):,} sales, {int((side == 1).sum()):,} offers at or under base")
