"""Would "the offer must also be under b x the lowest other offer" have kept our good buys and skipped the star crash?
    .venv/bin/python backtest.py <repo> <feed items.json> <pts.npz> <orders.json> <seller_ids.json> <buyer reports> [central.db]

Every non-equipment order we BOUGHT (ops.db buy_orders, not the NPC ones), with the lowest other offer as lowest.py has
it at the moment the scraper saw the offer. Its outcome: what our stores sold it for after the fee (the buyer reports'
buys and sales, first in first out by item), and for units with no sale on record 0.97 x our list price at the middle
of the item's next 5 market sales 30+ min later (its last 5 when none came later).
"""
import collections
import datetime as D
import json
import re
import sys

import numpy as np

repo, feed_p, pts_p, orders_p, sellers_p, reports_p = sys.argv[1:7]
sys.path.insert(0, repo)
import buy_rule as BR  # noqa: E402
from lowest import NOW_MIN, Offers, low_from_db  # noqa: E402

ms = lambda s: int(D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
cst = lambda t: D.datetime.fromtimestamp(t / 1000, D.timezone(D.timedelta(hours=-6))).strftime("%m-%d %H:%M")
T0 = ms("2026-12-09T00:20:00Z")
fd = {r["item_id"]: r for r in json.load(open(feed_p))["items"]}
sid_of = json.load(open(sellers_p))
OFF = Offers(pts_p)
Z = np.load(pts_p)
s_item, s_t, s_lp = Z["s_item"], Z["s_t"], Z["s_lp"]
kind = lambda i: "stars" if i // 10000 == 207 else "scrolls and Etc" if fd[i]["kind"] == "stackable" else "NX"

O = json.load(open(orders_p))
gone = collections.defaultdict(list)   # item: [(known gone at, seller id, price each)]
rows = []
for o in O:
    i, res = o["item_id"], o["result"] or ""
    if i not in fd or fd[i]["kind"] == "equip piece":
        continue
    sk = o["seller_id"] or sid_of.get((o["seller"] or "").lower())
    pe = o["price"] if i // 10000 in (207, 233) else o["price"] / (o["bundle_size"] or 1)
    if (res.startswith("bought") or res.startswith("not bought: sold")) and o["done_at"] and sk:
        gone[i].append((ms(o["done_at"]), sk, round(pe)))
    m = re.match(r"bought (\d+) at ([\d.e+]+)", res)
    if m and o["purpose"] != "npc":
        rows.append(dict(id=o["id"], item=i, t=ms(o["seen_at"] or o["created_at"]), sk=sk, pe=pe, n=int(m.group(1)), fair=o["fair"], name=fd[i]["name"]))
for r in rows:
    g = {(s, p) for t, s, p in gone[r["item"]] if t <= r["t"]}
    r["low"] = OFF.low(r["item"], r["t"], r["sk"], g)
    r["now_w"] = [OFF.low(r["item"], r["t"], r["sk"], g, (w,), w)[0] for w in (15, 30, 60, 120)]

# outcomes: our own sales first in first out, the rest at the market's next sales
buys, sales = collections.defaultdict(list), collections.defaultdict(list)
for line in open(reports_p):
    body = json.loads(line.rstrip("\n").split("|", 2)[2])
    for b in body["buys"]:
        if b.get("order_id"):
            buys[b["item_id"]].append([ms(b["at"]), b["order_id"], b["units"]])
    for s in body["sales"]:
        sales[s["item_id"]].append((ms(s["at"]), s["units"], s["net"] / max(s["units"], 1)))
got = collections.defaultdict(lambda: [0, 0.0])   # order: [units sold, mesos after the fee]
for i, S in sales.items():
    B = sorted(buys.get(i, []))
    for t, u, each in sorted(S):
        for b in B:
            if u <= 0:
                break
            if b[0] <= t and b[2] > 0:
                k = min(u, b[2])
                b[2] -= k
                u -= k
                got[b[1]][0] += k
                got[b[1]][1] += k * each


def market_value(i, t):
    a, b = np.searchsorted(s_item, i), np.searchsorted(s_item, i, "right")
    j = np.searchsorted(s_t[a:b], t + 30 * 60_000)
    nxt = s_lp[a:b][j:j + 5] if b - a - j > 0 else s_lp[a:b][-5:]
    return 0.97 * BR.store_price(10 ** float(np.median(nxt)), 1.0) if len(nxt) else None


for r in rows:
    su, net = got.get(r["id"], (0, 0.0))
    su = min(su, r["n"])
    mv = market_value(r["item"], r["t"]) if su < r["n"] else 0
    r["sold"] = su
    r["profit"] = net + (r["n"] - su) * (mv if mv is not None else r["pe"]) - r["n"] * r["pe"]
before, night = [r for r in rows if r["t"] < T0], [r for r in rows if r["t"] >= T0]
print(f"{len(rows)} non-equipment buys ({sum(r['n'] * r['pe'] for r in rows) / 1e6:.1f}M): {len(before)} before the crash, {len(night)} from 18:20 on 12-08 "
      f"({sum(1 for r in night if kind(r['item']) == 'stars')} stars); units with our own sale on record: {sum(r['sold'] for r in rows)} of {sum(r['n'] for r in rows)}")
W = ("now", "1 h", "3 h")
print(f"\nTHE CRASH NIGHT'S STAR BUYS: price / fair, and price / the lowest other offer now ({NOW_MIN} min), in 1 h, in 3 h")
for r in night:
    if kind(r["item"]) == "stars":
        print(f"  {cst(r['t'])} {r['name'][:14]:<14} x{r['n']} {r['pe']:>11,.0f}  fair {r['pe'] / r['fair']:.2f} | " +
              "  ".join(f"{w} {r['pe'] / l:.2f} ({l / 1e6:.2f}M)" if l else f"{w}  none" for w, l in zip(W, r["low"])) + f" | {r['profit'] / 1e6:+.2f}M")
ratio = lambda r, k: (r["pe"] / r["low"][k]) if r["low"][k] else None
print("\nBEFORE THE CRASH: price / the lowest other offer, of the buys that made money and of those that lost")
for name, sel in (("made money", [r for r in before if r["profit"] > 0]), ("lost", [r for r in before if r["profit"] <= 0])):
    print(f"  {name}: {len(sel)} buys, {sum(r['profit'] for r in sel) / 1e6:+.1f}M")
    for k in range(3):
        x = np.array([ratio(r, k) for r in sel if ratio(r, k)])
        print(f"     {W[k]:<4} no other offer {len(sel) - len(x):>4}; ratio at the 50 / 75 / 90 / 95 / 99th pct: " + " / ".join(f"{np.percentile(x, p):.2f}" for p in (50, 75, 90, 95, 99)))
print("\nTHE FILTER: buy only if price <= b x the lowest other offer of the window (no other offer there: bought as now)")
print(f"{'window':<6} {'b':>5} | before the crash: {'kept':>5} {'profit kept M':>13} | {'good buys lost':>14} {'M lost':>7} | {'losers skipped':>14} {'M saved':>8} | crash night stars: {'bought':>6} {'M spent':>8} {'M result':>9}  which")
tot = sum(r["profit"] for r in before)
for k in range(3):
    for b in (1.00, 0.97, 0.95, 0.92, 0.90, 0.87, 0.85, 0.80, 0.75):
        ok = lambda r: ratio(r, k) is None or ratio(r, k) <= b
        kept = [r for r in before if ok(r)]
        drop = [r for r in before if not ok(r)]
        gl, ls = [r for r in drop if r["profit"] > 0], [r for r in drop if r["profit"] <= 0]
        ns = [r for r in night if kind(r["item"]) == "stars" and ok(r)]
        which = collections.Counter(f"{r['name'].split()[0]} {r['pe'] / 1e6:.1f}M" if r["pe"] >= 1e6 else r["name"].split()[0] for r in ns)
        print(f"{W[k]:<6} {b:5.2f} |                   {len(kept):>5} {sum(r['profit'] for r in kept) / 1e6:>9.1f} of {tot / 1e6:.0f} | {len(gl):>14} {sum(r['profit'] for r in gl) / 1e6:>7.1f} | {len(ls):>14} {-sum(r['profit'] for r in ls) / 1e6:>8.1f} |"
              f"                    {sum(r['n'] for r in ns):>6} {sum(r['n'] * r['pe'] for r in ns) / 1e6:>8.1f} {sum(r['profit'] for r in ns) / 1e6:>9.1f}  " + ", ".join(f"{n}x {w}" for w, n in which.most_common(4)))
    print()
print("how long \"now\" is (offers read in the last N min, the known gone left out): good buys lost before the crash (count, M) | crash night stars bought")
for wi, w in enumerate((15, 30, 60, 120)):
    for bb in (0.90, 0.87, 0.85, 0.80):
        okw = lambda r: not r["now_w"][wi] or r["pe"] / r["now_w"][wi] <= bb
        gl = [r for r in before if r["profit"] > 0 and not okw(r)]
        ns = [r for r in night if kind(r["item"]) == "stars" and okw(r)]
        print(f"  now = {w:>3} min, b {bb:.2f}: {len(gl):>4} ({sum(r['profit'] for r in gl) / 1e6:5.1f}M = {sum(r['profit'] for r in gl) / tot:5.1%}) | "
              f"{sum(r['n'] for r in ns):>2} for {sum(r['n'] * r['pe'] for r in ns) / 1e6:6.1f}M: " + ", ".join(sorted({f"{r['name'].split()[0]} {r['pe'] / 1e6:.2f}M" for r in ns})))
    print()
print("by kind, before the crash, at 3 h: good buys lost at b 0.95 / 0.90 / 0.85 (count, M)")
for kd in ("scrolls and Etc", "NX", "stars"):
    sel = [r for r in before if kind(r["item"]) == kd]
    print(f"  {kd:<16} {len(sel):>5} buys {sum(r['profit'] for r in sel) / 1e6:>6.1f}M | " + " | ".join(
        f"{sum(1 for r in sel if r['profit'] > 0 and ratio(r, 2) and ratio(r, 2) > b)} ({sum(r['profit'] for r in sel if r['profit'] > 0 and ratio(r, 2) and ratio(r, 2) > b) / 1e6:.1f}M)" for b in (0.95, 0.90, 0.85)))
json.dump([{k: v for k, v in r.items()} for r in rows], open("rows.json", "w"))
if len(sys.argv) > 7:   # the database's own answer against the arrays', on buys its data covers
    import sqlite3
    import trade_items
    db = sqlite3.connect(f"file:{sys.argv[7]}?mode=ro", uri=True)
    ours = {s.lower() for s in trade_items.OUR_SELLERS}
    end = ms("2026-12-08T06:00:00Z")
    same = n = 0
    for r in [r for r in before if ms("2026-11-20T00:00:00Z") < r["t"] < end][::8]:
        d = low_from_db(db, r["item"], r["t"], r["sk"], ours)
        n += 1
        same += all((d[w] is None and l is None) or (d[w] and l and abs(d[w] / l - 1) < 0.002) for w, l in zip((60, 180), r["low"][1:]))
    print(f"\ncentral.db's own answer (low_from_db) against the arrays', 1 h and 3 h: the same on {same} of {n} buys")
