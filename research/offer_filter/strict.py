"""The adversarial rerun of backtest.py (owner, 2026-12-08: "make sure you are not forward snooping on any data"): the same
question, every order decided in time order with only what the server had at that moment.
    .venv/bin/python strict.py <repo> <feed items.json> <pts.npz> <orders.json> <rows.json> <central.db>

Against backtest.py:
  LAG     an offer counts only once it is on the server: read LAG seconds or more before the order (PCs upload every 60 s;
          measured: half within ~25 s, 99% within ~60-80 s). backtest.py counted an offer the second it was read
  GONE    an offer is known gone only through an order the FILTER ITSELF let through (bought, or found sold by the buyer).
          backtest.py took every order we really made, also those the filter refuses (which then never tell us anything)
  SELLER  the order's own seller from the order (its seller id), else from that seller's shop reading at that moment;
          backtest.py mapped names to ids over all the data, later readings too
  ITEMS   an item the arrays lack is read from central.db itself (the server's query), not passed as "no other offer"
The outcome of a buy (rows.json, backtest.py's) is the only thing that looks forward: it is what the buy made afterwards.
"""
import collections
import datetime as D
import json
import sqlite3
import sys
import zlib

import numpy as np

repo, feed_p, pts_p, orders_p, rows_p, db_p = sys.argv[1:7]
sys.path.insert(0, repo)
import trade_items  # noqa: E402
from lowest import Offers  # noqa: E402

ms = lambda s: int(D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
jd = lambda t: t / 86_400_000 + 2440587.5
T0 = ms("2026-12-09T00:20:00Z")
fd = {r["item_id"]: r for r in json.load(open(feed_p))["items"]}
OFF = Offers(pts_p)
db = sqlite3.connect(f"file:{db_p}?mode=ro", uri=True)
DB_END = int((db.execute("SELECT max(julianday(scanned_at)) FROM scans WHERE id > (SELECT max(id) - 2000 FROM scans)").fetchone()[0] - 2440587.5) * 86_400_000)
ours = {s.lower() for s in trade_items.OUR_SELLERS}
profit = {r["id"]: r for r in json.load(open(rows_p))}
WMAX = 180


def seller_key(o, t):
    if o["seller_id"]:
        return o["seller_id"]
    r = db.execute("SELECT seller_id, seller FROM scans WHERE seller = ? COLLATE NOCASE AND julianday(scanned_at) <= ? "
                   "ORDER BY julianday(scanned_at) DESC LIMIT 1", (o["seller"], jd(t) + 5 / 86400)).fetchone()
    return None if r is None else r[0] if r[0] is not None else -1 - zlib.crc32((r[1] or "").encode())


def offers(item, t):
    """(age ms, seller key, price each) of every other offer of the item read in the WMAX minutes up to t, or None (no data)."""
    j = np.searchsorted(OFF.ids, item)
    if j < len(OFF.ids) and OFF.ids[j] == item:
        a, b = OFF.i0[j], OFF.i1[j]
        lo, hi = np.searchsorted(OFF.t[a:b], t - WMAX * 60_000, "right"), np.searchsorted(OFF.t[a:b], t, "right")
        return t - OFF.t[a + lo:a + hi], OFF.sk[a + lo:a + hi], OFF.pe[a + lo:a + hi]
    if t > DB_END:
        return None
    rows = [((jd(t) - at) * 86_400_000, sid if sid is not None else -1 - zlib.crc32((seller or "").encode()), price if item // 10000 in (207, 233) else price / (bundle or 1))
            for price, bundle, at, sid, seller in db.execute(
                "SELECT l.price, l.bundle_size, julianday(c.scanned_at), c.seller_id, c.seller FROM scans c JOIN listings l ON l.scan_id = c.id "
                "WHERE julianday(c.scanned_at) > ? AND julianday(c.scanned_at) <= ? AND l.item_id = ? AND l.sold = 0 AND l.price > 0",
                (jd(t) - WMAX / 1440, jd(t), item)) if (seller or "").lower() not in ours]
    return tuple(np.array([r[k] for r in rows], "f8" if k != 1 else "i8") for k in range(3))


orders = []
for o in json.load(open(orders_p)):
    i = o["item_id"]
    if i not in fd or fd[i]["kind"] == "equip piece" or o["purpose"] == "npc":
        continue
    t = ms(o["seen_at"] or o["created_at"])
    res = o["result"] or ""
    orders.append(dict(id=o["id"], item=i, t=t, pe=o["price"] if i // 10000 in (207, 233) else o["price"] / (o["bundle_size"] or 1), sk=seller_key(o, t),
                       done=ms(o["done_at"]) if o["done_at"] and res.startswith(("bought", "not bought: sold")) else None, off=offers(i, t)))
orders.sort(key=lambda o: o["t"])
bought = [o for o in orders if o["id"] in profit]
print(f"{len(orders)} non-equipment orders in time order, {len(bought)} of them bought; no seller key: {sum(o['sk'] is None for o in bought)}; "
      f"item in the arrays {sum(1 for o in bought if o['off'] is not None and np.searchsorted(OFF.ids, o['item']) < len(OFF.ids) and OFF.ids[np.searchsorted(OFF.ids, o['item'])] == o['item'])}, "
      f"read from the database {sum(1 for o in bought if o['off'] is not None) - sum(1 for o in bought if np.searchsorted(OFF.ids, o['item']) < len(OFF.ids) and OFF.ids[np.searchsorted(OFF.ids, o['item'])] == o['item'] and o['off'] is not None)}, no data {sum(o['off'] is None for o in bought)}")


def run(b, lag_s=60, window=30, gone_mode="filter"):
    """{order id: let through} of every order."""
    gone = collections.defaultdict(list)
    ok = {}
    for o in orders:
        low = None
        if o["off"] is not None:
            age, sk, pe = o["off"]
            m = (age >= lag_s * 1000) & (age < window * 60_000)
            if o["sk"] is not None:
                m &= sk != o["sk"]
            for d, gs, gp in gone[o["item"]] if window <= 30 or gone_mode == "all-windows" else ():
                if d <= o["t"]:
                    m &= ~((sk == gs) & (np.abs(pe - gp) <= 2e-5 * gp))
            low = float(pe[m].min()) if m.any() else None
        ok[o["id"]] = low is None or o["pe"] <= b * low
        if o["done"] and o["sk"] is not None and gone_mode != "none" and (ok[o["id"]] or gone_mode == "every order"):
            gone[o["item"]].append((o["done"], o["sk"], o["pe"]))
    return ok


def score(ok):
    before = [profit[o["id"]] for o in bought if o["t"] < T0]
    lost = [r for r in before if r["profit"] > 0 and not ok[r["id"]]]
    real = [r for r in lost if r["sold"] >= r["n"]]
    los = [r for r in before if r["profit"] <= 0 and not ok[r["id"]]]
    ns = [profit[o["id"]] for o in bought if o["t"] >= T0 and o["item"] // 10000 == 207 and ok[o["id"]]]
    big = collections.Counter(f"{r['name'].split()[0]} {r['pe'] / 1e6:.1f}M" for r in ns if r["pe"] >= 1e6)
    return (f"{len(lost):>4} {sum(r['profit'] for r in lost) / 1e6:>5.1f}M ({sum(r['profit'] for r in lost) / sum(r['profit'] for r in before if r['profit'] > 0):4.1%}; {len(real)} with our own sale, {sum(r['profit'] for r in real) / 1e6:.1f}M) | "
            f"{len(los):>3} | {len(ns):>2} for {sum(r['n'] * r['pe'] for r in ns) / 1e6:>6.1f}M: " + (", ".join(f"{n}x {w}" for w, n in big.items()) or "no set of 1M+"))


print("\ncolumns: good buys lost before the crash (count, profit, share; how many of them we really sold) | losers skipped | crash-night star buys still made")
print("\nAS REPORTED (offer counts the second it is read; every real order tells us what is gone)")
for b in (0.85, 0.87, 0.90):
    print(f"  b {b:.2f}: " + score(run(b, 0, 30, "every order")))
print("\nSTRICT (offer counts 60 s after it is read; gone only through orders the filter lets through)")
for b in (0.80, 0.85, 0.87, 0.90):
    print(f"  b {b:.2f}: " + score(run(b)))
print("\nSTRICT, slower uploads")
for lag in (120, 300, 600):
    for b in (0.85, 0.87):
        print(f"  lag {lag:>3} s, b {b:.2f}: " + score(run(b, lag)))
print("\nSTRICT, nothing ever known gone (the floor: every offer we bought still counts as an offer for its 30 min)")
for b in (0.85, 0.87):
    print(f"  b {b:.2f}: " + score(run(b, 60, 30, "none")))
print("\nSTRICT, other windows (gone offers left out of every window here)")
for w in (15, 30, 60, 180):
    print(f"  window {w:>3} min, b 0.85: " + score(run(0.85, 60, w, "all-windows" if w > 30 else "filter")))
ok = run(0.85)
print("\nthe crash night's star buys under STRICT b 0.85:")
cst = lambda t: D.datetime.fromtimestamp(t / 1000, D.timezone(D.timedelta(hours=-6))).strftime("%H:%M:%S")
for o in bought:
    if o["t"] >= T0 and o["item"] // 10000 == 207:
        age, sk, pe = o["off"]
        m = (age >= 60_000) & (age < 30 * 60_000) & (sk != o["sk"])
        print(f"  {cst(o['t'])} {profit[o['id']]['name'][:14]:<14} {o['pe']:>11,.0f}: {int(m.sum()):>3} other offers on the server, lowest {pe[m].min() if m.any() else 0:>11,.0f} "
              f"(ratio {o['pe'] / pe[m].min() if m.any() else 0:.2f}; read {age[m][np.argmin(pe[m])] / 1000 if m.any() else 0:>5.0f} s before) -> {'BUY' if ok[o['id']] else 'skip'}")

# the star sets of 1M+ we ORDERED that night, bought or not (owner, 2026-12-08: "there was a 14mil steely offer we saw and
# scraped right"): order 2330 at 13,999,999 was never bought (it went stale before the buyer got to it), so no buy to score
print("\nevery star set of 1M+ ordered on the crash night until 19:00, bought or not: the filter's verdict")
res = {o["id"]: (o["result"] or "open")[:34] for o in json.load(open(orders_p))}
v = {b: run(b) for b in (0.85, 0.87)}
for o in orders:
    if T0 <= o["t"] <= T0 + 40 * 60_000 and o["item"] // 10000 == 207 and o["pe"] >= 1e6:
        print(f"  {cst(o['t'])} order {o['id']} {fd[o['item']]['name'].split()[0]:<7} {o['pe']:>11,.0f} | b 0.85: {'BUY ' if v[0.85][o['id']] else 'skip'} | b 0.87: {'BUY ' if v[0.87][o['id']] else 'skip'} | what happened: {res[o['id']]}")
