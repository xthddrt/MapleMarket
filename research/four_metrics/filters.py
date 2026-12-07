"""Two candidate trading filters on the one-formula fair (owner, 2026-12-07): A total sales mesos under 500k: not traded;
B the quote median more than 10x from the sales median: not traded. Read-only; end of the local copy unless said.

    python filters.py <central.db> <four_metrics.db> <points.db> <replay.json> <buys.jsonl>
"""
import json
import math
import sqlite3
import statistics
import sys

WT = "/home/bob/MapleMarket/.claude/worktrees/four-fair"
sys.path[:0] = [WT, "/home/bob/MapleMarket/research/four_metrics"]
import build  # noqa: E402
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402
import trade_items  # noqa: E402

src, state, points, replay, ledger = sys.argv[1:6]
db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
st = sqlite3.connect(f"file:{state}?mode=ro", uri=True)
pdb = sqlite3.connect(f"file:{points}?mode=ro", uri=True)
A_MIN, GLOVES = 500_000, 2040809
M = lambda v: f"{v / 1e6:,.1f}M"   # noqa: E731

names, cash, cat = {}, {}, {}
for i, n, c, k in db.execute("SELECT item_id, name, category, COALESCE(is_cash, 0) FROM game_items"):
    names[i], cat[i], cash[i] = n, c, k
buy_ids = trade_items.buy_ids(db)
now = st.execute("SELECT MAX(MAX(COALESCE(ns_t, 0)), MAX(COALESCE(nq_t, 0))) FROM grp").fetchone()[0]

# 1. the Gloves Accuracy scroll with no point over 1M
gid = st.execute("SELECT gid FROM grp WHERE item = ? AND variant IS NULL", (GLOVES,)).fetchone()[0]
for cap in (math.inf, 1_000_000):
    med, ns = [], []
    for side, lim in ((0, F.SALES), (1, F.QUOTES)):
        n, nt, lps = 0.0, None, []
        for t, p in pdb.execute("SELECT t, price FROM pts WHERE gid = ? AND side = ? ORDER BY t, id", (gid, side)):
            if p <= cap:
                n, nt = (build.n_at(n, nt, t) + 1.0, t) if nt is None or t >= nt else (n + 0.5 ** ((nt - t) / 4.0), nt)
                lps.append(math.log10(p))
        nn = build.n_at(n, nt, now)
        med.append(F.wmedian(lps, F.half_n(nn, lim)))
        ns.append((nn, len(lps)))
    w = F.weight(ns[0][0], ns[1][0])
    f = 10 ** (w * med[0] + (1 - w) * (med[1] - math.log10(F.PREMIUM["scroll"])))
    print(f"Gloves Accuracy, cap {cap}: sales median {10 ** med[0]:,.0f} ({ns[0][1]} sales, N {ns[0][0]:.1f}), quote median "
          f"{10 ** med[1]:,.0f} ({ns[1][1]} quotes, N {ns[1][0]:.1f}), w {w:.2f}, fair {f:,.0f}")
gl_fair, gl_sm, gl_qm = f, med[0], med[1]

# 2. every group: its fair, total sales mesos (all the data and the last 7 days)
RE = "CASE WHEN item_id / 10000 IN (207, 233) THEN 1 ELSE COALESCE(NULLIF(bundle_size, 0), 1) END"
item_mesos, item_mesos7 = {}, {}
for i, m, m7 in db.execute(f"SELECT item_id, SUM(unit_price * 1.0 / {RE} * quantity), "
                           f"SUM(CASE WHEN julianday(seen_at) >= ? THEN unit_price * 1.0 / {RE} * quantity ELSE 0 END) "
                           "FROM sales WHERE unit_price > 0 AND quantity > 0 GROUP BY item_id", (now - 7,)):
    item_mesos[i], item_mesos7[i] = m or 0, m7 or 0
g_mesos = {g: (m, m7) for g, m, m7 in pdb.execute(
    "SELECT gid, SUM(price), SUM(CASE WHEN t >= ? THEN price ELSE 0 END) FROM pts WHERE side = 0 GROUP BY gid", (now - 7,))}
rows = []
for gid, item, var, sm, s_n, ns, ns_t, qm, q_n, nq, nq_t in st.execute(
        "SELECT gid, item, variant, sm, s_n, ns, ns_t, qm, q_n, nq, nq_t FROM grp"):
    if sm is None:
        continue
    equip = var is not None
    kind = "equipment" if equip else F.kind(item, cat.get(item), cash.get(item))
    if item == GLOVES and not equip:
        sm, qm = gl_sm, gl_qm
    nsn, nqn = build.n_at(ns, ns_t, now), build.n_at(nq, nq_t, now)
    if qm is None:
        f = 10 ** sm
    else:
        w = F.weight(nsn, nqn)
        f = 10 ** (w * sm + (1 - w) * (qm - math.log10(F.PREMIUM[kind])))
    least = (EF.MIN_FAIR if equip else BR.PIECE_MIN_FAIR if kind == "NX" else 0 if item in trade_items.ANY_FAIR else BR.STACK_MIN_FAIR)
    traded = (s_n >= EF.IDENT_MIN if equip else item in buy_ids and s_n >= BR.MIN_SALES) and f >= least
    if not traded:
        continue
    m, m7 = g_mesos.get(gid, (0, 0)) if equip else (item_mesos.get(item, 0), item_mesos7.get(item, 0))
    rows.append({"gid": gid, "item": item, "equip": equip, "kind": kind, "name": names.get(item, str(item)), "var": var, "s": 10 ** sm,
                 "q": None if qm is None else 10 ** qm, "f": f, "x": f / 10 ** sm, "sales": s_n, "mesos": m, "mesos7": m7,
                 "gap": None if qm is None else max(10 ** (qm - sm), 10 ** (sm - qm))})

FILTERS = {"A all data <500k": lambda r: r["mesos"] < A_MIN, "A last 7 d <500k": lambda r: r["mesos7"] < A_MIN,
           "B gap >10x": lambda r: (r["gap"] or 1) > 10, "B gap >5x": lambda r: (r["gap"] or 1) > 5,
           "B gap >3x": lambda r: (r["gap"] or 1) > 3,
           "A or B >10x": lambda r: r["mesos"] < A_MIN or (r["gap"] or 1) > 10,
           "A or B >3x": lambda r: r["mesos"] < A_MIN or (r["gap"] or 1) > 3,
           "A 30d<1M": lambda r: r["mesos"] < 1e6}
print(f"\ntraded now: {sum(not r['equip'] for r in rows)} items, {sum(r['equip'] for r in rows)} equipment variants")
print(f"{'filter':18}{'items cut':>10}{'equip cut':>10}{'equip left':>11}{'mesos cut':>11}{'2x+ left':>9}{'1.5x+ left':>11}{'5x+ left':>9}")
tot = sum(r["mesos"] for r in rows)
over = lambda rs, x: sum(r["x"] >= x for r in rs)   # noqa: E731
print(f"{'none':18}{0:>10}{0:>10}{sum(r['equip'] for r in rows):>11}{'0.0%':>11}{over(rows, 2):>9}{over(rows, 1.5):>11}{over(rows, 5):>9}")
for name, cut in FILTERS.items():
    out = [r for r in rows if cut(r)]
    left = [r for r in rows if not cut(r)]
    print(f"{name:18}{sum(not r['equip'] for r in out):>10}{sum(r['equip'] for r in out):>10}{sum(r['equip'] for r in left):>11}"
          f"{sum(r['mesos'] for r in out) / tot:>11.1%}{over(left, 2):>9}{over(left, 1.5):>11}{over(left, 5):>9}")
for name in ("A all data <500k", "A last 7 d <500k", "B gap >10x"):
    out = sorted((r for r in rows if FILTERS[name](r) and not r["equip"]), key=lambda r: -r["mesos"])
    print(f"\n{name}: items cut ({len(out)}):")
    for r in out[:40]:
        print(f"  {r['name'][:38]:38} {r['kind']:9} sales {r['sales']:>4} median {r['s']:>10,.0f} fair {r['f']:>10,.0f} total {r['mesos']:>10,.0f}")
left = sorted((r for r in rows if r["x"] >= 2 and not FILTERS["A all data <500k"](r)), key=lambda r: -r["x"])
print(f"\n2x+ left after A ({len(left)}): the first 25")
for r in left[:25]:
    print(f"  {r['name'][:30]:30} {(r['var'] or '')[:44]:44} x{r['x']:.1f} sales {r['sales']:>3} S {r['s']:>10,.0f} Q {r['q']:>11,.0f} total {M(r['mesos'])}")
eq = [r for r in rows if r["equip"]]
print("\nequipment variants traded, by total sales mesos: " + ", ".join(
    f"{lab} {sum(lo <= r['mesos'] < hi for r in eq)}" for lab, lo, hi in (("<250k", 0, 25e4), ("250-500k", 25e4, 5e5), ("0.5-1M", 5e5, 1e6),
                                                                         ("1-5M", 1e6, 5e6), ("5M+", 5e6, 1e18))))

# 3. the replay's equipment buys, each filter as of the buy (the group's sales before it), outcome without the copy's own sale
gid_of = dict(st.execute("SELECT key, gid FROM grp WHERE variant IS NOT NULL"))
buys = json.load(open(replay))["buys"]
serial = {}


def sk_of(sale_id):
    if sale_id not in serial:
        r = db.execute("SELECT l.serial FROM sales x LEFT JOIN listings l ON l.id = x.listing_id WHERE x.id = ?", (sale_id,)).fetchone()
        serial[sale_id] = EF.serial_key(r[0]) if r and r[0] else None
    return serial[sale_id]


sales_of = {}
print(f"\nthe 14-day replay's buys ({'rule':4}{'':14}{'buys':>5}{'profit':>9}{'losers':>7}{'lost':>9}{'unsold':>7}{'unsold paid':>12})")
for rule in ("old", "new"):
    recs = []
    for b in buys[rule]:
        g = gid_of.get(b["key"])
        if g not in sales_of:
            sales_of[g] = pdb.execute("SELECT t, id, price FROM pts WHERE gid = ? AND side = 0 ORDER BY t, id", (g,)).fetchall()
        t = b["t"] / 86_400_000 + 2440587.5
        sk = b["copy"].split("|", 1)[1]
        before = [p for s, _, p in sales_of[g] if s < t]
        nxt = [p for s, i, p in sales_of[g] if s > t and sk_of(i) != sk][:5]
        profit = None if not nxt else 0.97 * min(BR.store_price(b["sell"], BR.LIST_AT), 0.98 * statistics.median(nxt)) - b["price"]
        s_med = 10 ** F.wmedian([math.log10(p) for p in before], F.half_n(b["N"], F.SALES)) if before else None
        q = b.get("q_med")
        gap = max(q / s_med, s_med / q) if q and s_med else 1
        recs.append({"profit": profit, "price": b["price"], "mesos": sum(before), "gap": gap, "both": b["both"], "x": b["fair"] / s_med if s_med else 1})
    for name, cut in (("none", lambda r: False), ("A <500k", lambda r: r["mesos"] < A_MIN), ("B >10x", lambda r: r["gap"] > 10),
                      ("B >5x", lambda r: r["gap"] > 5), ("B >3x", lambda r: r["gap"] > 3),
                      ("A or B >3x", lambda r: r["mesos"] < A_MIN or r["gap"] > 3), ("A <1M", lambda r: r["mesos"] < 1e6)):
        keep = [r for r in recs if not cut(r)]
        sold = [r for r in keep if r["profit"] is not None]
        uns = [r for r in keep if r["profit"] is None]
        lose = [r for r in sold if r["profit"] < 0]
        print(f"  {rule:4}{name:14}{len(keep):>5}{M(sum(r['profit'] for r in sold)):>9}{len(lose):>7}{sum(r['profit'] for r in lose):>9,.0f}"
              f"{len(uns):>7}{sum(r['price'] for r in uns):>12,.0f}")
    if rule == "new":
        only = [r for r in recs if not r["both"]]
        cutA = [r for r in recs if r["mesos"] < A_MIN]
        print(f"  new only: {len(only)} buys, A cuts {sum(r['mesos'] < A_MIN for r in only)}; A's cut buys: {len(cutA)}, profit "
              f"{M(sum(r['profit'] for r in cutA if r['profit'] is not None))}, unsold {sum(r['profit'] is None for r in cutA)} "
              f"paid {sum(r['price'] for r in cutA if r['profit'] is None):,.0f}")

# 4. what we really bought (the ledger, non-equipment): how much of it each filter's cut items make
by_item = {r["item"]: r for r in rows if not r["equip"]}
bought = {}
for ln in open(ledger):
    r = json.loads(ln)
    if r.get("skipped") or r.get("kind") not in ("stackable", "NX piece"):
        continue
    b = bought.setdefault(r["item_id"], [0, 0])
    b[0] += 1
    b[1] += r.get("cost") or 0
n, c = sum(b[0] for b in bought.values()), sum(b[1] for b in bought.values())
print(f"\nour real non-equipment buys: {n} buys of {len(bought)} items, {M(c)}")
for name in ("A all data <500k", "A last 7 d <500k", "B gap >10x"):
    hit = [i for i in bought if i in by_item and FILTERS[name](by_item[i])]
    print(f"  {name}: {len(hit)} items, {sum(bought[i][0] for i in hit)} buys, {M(sum(bought[i][1] for i in hit))}: "
          + ", ".join(names.get(i, str(i)) for i in hit[:8]))
print(f"  bought but not in the traded set now: {sum(i not in by_item for i in bought)} items")
