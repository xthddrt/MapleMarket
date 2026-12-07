"""A trading filter from the formula's own numbers (owner, 2026-12-07): a variant's value = fair x combined N, the
combined N = Ns + 10 x Nq / (Nq + 30) (the formula's own: what the quotes count for, in sales); trade a variant with a
least value AND an item (all its variants summed) with a least total. Beside it the same on sales alone: sales median x Ns.
Scored on the 14-day replay's buys as of each buy, and counted against live at the end of the local copy. Read-only.

    python variant_value.py <central.db> <four_metrics.db> <points.db> <replay.json> <equip_feed.json> <live equip_feed.py>
"""
import importlib.util
import json
import math
import sqlite3
import statistics
import sys

import numpy as np

WT = "/home/bob/MapleMarket/.claude/worktrees/four-fair"
sys.path[:0] = [WT]
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402

src, state, points, replay, table_path, live_py = sys.argv[1:7]
db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
st = sqlite3.connect(f"file:{state}?mode=ro", uri=True)
pdb = sqlite3.connect(f"file:{points}?mode=ro", uri=True)
PREM, LP = F.PREMIUM["equipment"], math.log10(F.PREMIUM["equipment"])
M = lambda v: f"{v / 1e6:,.1f}M"   # noqa: E731
comb = lambda ns, nq: ns + F.A * nq / (nq + F.C)   # noqa: E731

gid_of, gids_of = {}, {}
for key, item, gid in st.execute("SELECT key, item, gid FROM grp WHERE variant IS NOT NULL"):
    gid_of[key] = gid
    gids_of.setdefault(item, []).append(gid)
pts = {}


def load(gid):
    if gid not in pts:
        s, q = [], []
        for side, t, p in pdb.execute("SELECT side, t, price FROM pts WHERE gid = ? ORDER BY side, t, id", (gid,)):
            (q if side else s).append((t, math.log10(p)))
        pts[gid] = tuple(np.array(x, dtype=float).reshape(-1, 2) for x in (s, q))
    return pts[gid]


def side_at(a, t, limits):
    """(N, median log10 or None) of one side's points before t (julian day)."""
    i = int(np.searchsorted(a[:, 0], t, side="left"))
    if i == 0:
        return 0.0, None
    n = float(np.sum(0.5 ** ((t - a[:i, 0]) / F.HALF_D)))
    n_new = n * 2 ** ((t - a[i - 1, 0]) / F.HALF_D)   # (the half-life from N as of the newest point, as the server)
    return n, F.wmedian(a[max(0, i - F.keep(limits)):i, 1].tolist(), F.half_n(n_new, limits))


def values(gid, t):
    """(fair x combined N, sales median x Ns, sold ever?) of a variant as of t."""
    s, q = load(gid)
    ns, sm = side_at(s, t, F.SALES)
    nq, qm = side_at(q, t, F.QUOTES)
    if sm is None and qm is None:
        return 0.0, 0.0, False, 0.0
    f = 10 ** F.fair(sm, ns, qm, nq, PREM)
    cn = comb(ns, nq) if qm is not None else ns
    return f * cn, (10 ** sm * ns if sm is not None else 0.0), sm is not None, (10 ** sm * cn if sm is not None else 0.0)


# ---- 1. the replay's buys, each with its variant's and its item's value as of the buy
serial = {}


def sk_of(sale_id):
    if sale_id not in serial:
        r = db.execute("SELECT l.serial FROM sales x LEFT JOIN listings l ON l.id = x.listing_id WHERE x.id = ?", (sale_id,)).fetchone()
        serial[sale_id] = EF.serial_key(r[0]) if r and r[0] else None
    return serial[sale_id]


recs = {}
for rule, buys in json.load(open(replay))["buys"].items():
    out = recs[rule] = []
    for b in buys:
        item, g = int(b["key"].split("|")[0]), gid_of[b["key"]]
        t = b["t"] / 86_400_000 + 2440587.5
        sk = b["copy"].split("|", 1)[1]
        sales = pdb.execute("SELECT t, id, price FROM pts WHERE gid = ? AND side = 0 AND t > ? ORDER BY t, id", (g, t)).fetchall()
        nxt = [p for _, i, p in sales if sk_of(i) != sk][:5]
        profit = None if not nxt else 0.97 * min(BR.store_price(b["sell"], BR.LIST_AT), 0.98 * statistics.median(nxt)) - b["price"]
        vc, vs, _, vm = values(g, t)
        ic = isum = ic_sold = im = 0.0
        for x in gids_of[item]:
            c, s, sold, m = values(x, t)
            ic += c
            isum += s
            im += m
            ic_sold += c if sold else 0.0
        out.append({"profit": profit, "price": b["price"], "vc": vc, "vs": vs, "ic": ic, "is": isum, "ic_sold": ic_sold, "both": b["both"],
                    "vm": vm, "im": im})
    print(f"{rule}: {len(out)} buys scored", flush=True)


def line(rs):
    sold = [r for r in rs if r["profit"] is not None]
    uns = [r for r in rs if r["profit"] is None]
    lose = [r for r in sold if r["profit"] < 0]
    return f"{len(rs):>5}{M(sum(r['profit'] for r in sold)):>8}{len(lose):>4}{len(uns):>5}{M(sum(r['price'] for r in uns)):>7}"


new = recs["new"]
pc = lambda xs, q: float(np.percentile(xs, q))   # noqa: E731
print("\nthe new rule's buys: value as of the buy, by outcome (10th / 25th / 50th percentile)")
for lab, pick in (("resold", lambda r: r["profit"] is not None), ("never resold", lambda r: r["profit"] is None)):
    rs = [r for r in new if pick(r)]
    print(f"  {lab:13}{len(rs):>4} | " + " | ".join(f"{k} {M(pc([r[k] for r in rs], 10))} {M(pc([r[k] for r in rs], 25))} {M(pc([r[k] for r in rs], 50))}"
                                                  for k in ("vc", "vm", "vs", "ic", "im", "is")))
print(f"  item total from never-sold variants: median share {statistics.median(1 - r['ic_sold'] / r['ic'] for r in new if r['ic']):.0%}, "
      f"over half in {sum(r['ic_sold'] < r['ic'] / 2 for r in new)} of {len(new)} buys")
VMIN, IMIN = (0, 250e3, 500e3, 1e6, 2e6), (0, 5e6, 20e6, 50e6)
for lab, kv, ki in (("fair x combined N", "vc", "ic"), ("sales median x combined N", "vm", "im"), ("sales median x sales N", "vs", "is")):
    print(f"\n{lab}: variant min down, item min across; each cell: buys, profit, losers, never resold, their cost   (none: {line(new)})")
    print(f"{'':>10}" + "".join(f"{'item ' + M(i):>31}" for i in IMIN))
    for v in VMIN:
        print(f"{M(v):>10}" + "".join(f"  {line([r for r in new if r[kv] >= v and r[ki] >= i])}" for i in IMIN))

# ---- 2. the end of the copy: every variant's value, and what each rule trades
spec = importlib.util.spec_from_file_location("equip_feed_live", live_py)
OLD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OLD)
table = json.load(open(table_path))
now = table["meta"]["snapshot_ms"]
jd = now / 86_400_000 + 2440587.5
val, item_c, item_s, item_m = {}, {}, {}, {}
for key, item, sm, ns, ns_t, qm, nq, nq_t in st.execute("SELECT key, item, sm, ns, ns_t, qm, nq, nq_t FROM grp WHERE variant IS NOT NULL"):
    nsn = 0.0 if ns_t is None else ns * 0.5 ** (max(0.0, jd - ns_t) / F.HALF_D)
    nqn = 0.0 if nq_t is None else nq * 0.5 ** (max(0.0, jd - nq_t) / F.HALF_D)
    f = 10 ** F.fair(sm, nsn, qm, nqn, PREM)
    cn = comb(nsn, nqn) if qm is not None else nsn
    c, s, m = f * cn, (10 ** sm * nsn if sm is not None else 0.0), (10 ** sm * cn if sm is not None else 0.0)
    val[key] = (c, s, m)
    item_m[item] = item_m.get(item, 0.0) + m
    item_c[item] = item_c.get(item, 0.0) + c
    item_s[item] = item_s.get(item, 0.0) + s
exc, rows = EF.excluded(), []
for item, groups in table["items"].items():
    for key, g in groups.items():
        po, pn = OLD.price(g, "someone", "ffff", now_ms=now), EF.price(g, "someone", "ffff", now_ms=now)
        if po is None and pn is None:
            continue
        ok = lambda p: p is not None and (p["sell"] >= EF.MIN_FAIR or EF.BASE_ANY_FAIR.get(int(item)) == key)   # noqa: E731
        c, s, m = val[f"{item}|{key}"]
        rows.append({"ex": int(item) in exc, "live": ok(po) and int(item) not in exc, "new": ok(pn), "x": pn["sell"] / pn["s_med"] if pn else 0,
                     "vc": c, "vs": s, "ic": item_c[int(item)], "is": item_s[int(item)], "vm": m, "im": item_m[int(item)]})
live = sum(r["live"] for r in rows)
print(f"\nend of the copy: live trades {live:,} variants; the new fair with live's excluded list {sum(r['new'] and not r['ex'] for r in rows):,}")
print("items by total: " + " | ".join(f"{lab} over 5M {sum(v >= 5e6 for v in d.values())}, 20M {sum(v >= 20e6 for v in d.values())}, 50M {sum(v >= 50e6 for v in d.values())}"
                                     for lab, d in (("fair x combined N", item_c), ("sales median x combined N", item_m), ("sales x N", item_s)))
      + f" (of {len(item_c)} items seen; live's list leaves {sum(i not in exc for i in item_c)} of them)")
print(f"{'filter (no excluded list)':44}{'traded':>7}{'added':>7}{'dropped':>8}{'2x+':>5}{'5x+':>5}{'was excluded':>13}")
for lab, kv, ki in (("fair x combined N", "vc", "ic"), ("sales median x combined N", "vm", "im"), ("sales median x sales N", "vs", "is")):
    for v in VMIN:
        for i in IMIN:
            kept = [r for r in rows if r["new"] and r[kv] >= v and r[ki] >= i]
            print(f"{lab + ': variant ' + M(v) + ', item ' + M(i):44}{len(kept):>7}{sum(not r['live'] for r in kept):>7}"
                  f"{live - sum(r['live'] for r in kept):>8}{sum(r['x'] >= 2 for r in kept):>5}{sum(r['x'] >= 5 for r in kept):>5}{sum(r['ex'] for r in kept):>13}")
