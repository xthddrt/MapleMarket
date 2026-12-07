"""Equipment buys replayed on the one-formula fair against the fair before it (owner, 2026-12-07: "Yes, build it"; the
scope's gate: equipment goes live only after its replay). The real refresh (research/lean/sales_fair.py) is brought up
in STEP-hour steps over the last DAYS days of the local copy; each step's table (equip_feed.json, as a PC holds it) prices
the equipment copies listed in the next step's scans, by this checkout's equip_feed.decide and by an older checkout's.

    .venv/bin/python research/four_metrics/replay_equip.py <central.db> <work folder> <old checkout> [--days 14] [--step 1]

  offer   an unsold equipment copy in a scan, another seller's, no expiry; each copy at each price once
  buy     decide() says buy and the copy brings buy_rule.MIN_PROFIT at our list; one buy a copy
  profit  0.97 x the lower of our list price and 0.98 x the middle of the next 5 identical sales, less the price paid
  loser   profit under 0;  unsold: no identical sale of another copy after the buy in the data (the price paid at risk)
Both rules read the same table: the old one its sales and asks, the new one its N and quote side too.
"""
import importlib.util
import json
import os
import sqlite3
import statistics
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, "research", "lean"), REPO]
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402
import sales_fair as SF  # noqa: E402
import trade_items  # noqa: E402

OFFERS = """
SELECT l.item_id, l.price, l.serial, l.stats, c.seller, julianday(c.scanned_at)
FROM scans c CROSS JOIN listings l ON l.scan_id = c.id
WHERE c.id > ? AND c.id <= ? AND l.sold = 0 AND l.price > 0 AND l.stats IS NOT NULL AND l.expires_at IS NULL"""
SALES = """
SELECT x.item_id, x.unit_price, julianday(x.seen_at), l.stats, l.serial FROM sales x LEFT JOIN listings l ON l.id = x.listing_id
WHERE x.unit_price > 0 AND l.stats IS NOT NULL"""


def ids_by(db, table, col, edges):
    """For each edge (julian day): the id just under the first row after it: what the server held then. Not the newest
    id of the rows before it: 9 sales seen 11-15 and uploaded 12-04 gave every step the sales to 12-04 (2026-12-07); a
    row uploaded late comes in at the step its id does, as on the server."""
    rows = sorted(db.execute(f"SELECT julianday({col}), id FROM {table} WHERE {col} IS NOT NULL"), reverse=True)
    out, i, low = [], 0, max(r[1] for r in rows) + 1
    for e in reversed(edges):
        while i < len(rows) and rows[i][0] > e:
            low = min(low, rows[i][1])
            i += 1
        out.append(low - 1)
    return out[::-1]


def outcome(after, t, price, sell, sk):
    """(profit or None when no identical sale follows) of the copy sk bought at t for price, our list fair sell. Its own
    sale is no resale (counted, a bargain another buyer took showed as a 5% loser, never as unsold)."""
    nxt = [p for s, p, c in after if s > t and c != sk][:5]
    if not nxt:
        return None
    return 0.97 * min(BR.store_price(sell, BR.LIST_AT), 0.98 * statistics.median(nxt)) - price


def main():
    args = sys.argv[1:]
    opt = lambda name, d: type(d)(args[args.index(name) + 1]) if name in args else d   # noqa: E731
    src, work, old_dir = args[0], args[1], args[2]
    days, step = opt("--days", 14.0), opt("--step", 1.0)
    spec = importlib.util.spec_from_file_location("equip_feed_old", os.path.join(old_dir, "equip_feed.py"))
    OLD = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(OLD)
    rules = {"old": OLD, "new": EF}
    db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    end = db.execute("SELECT julianday(MAX(scanned_at)) FROM scans").fetchone()[0]
    edges = [end - days + k * step / 24 for k in range(int(days * 24 / step) + 1)]
    sale_hi, scan_hi = ids_by(db, "sales", "seen_at", edges), ids_by(db, "scans", "scanned_at", edges)
    equip = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE category = 'Equip' AND COALESCE(is_cash, 0) = 0")}
    ours = {s.lower() for s in trade_items.OUR_SELLERS}
    key_of = {}

    def ck(stats):
        if stats not in key_of:
            key_of[stats] = EF.copy_key(stats)
        return key_of[stats]
    after = {}   # group -> its sales [(t ms, price)] in time order
    for item, price, jd, stats, serial in db.execute(SALES):
        if item in equip and jd is not None and ck(stats) is not None:
            after.setdefault(f"{item}|{ck(stats)}", []).append((SF.jd_ms(jd), price, EF.serial_key(serial)))
    for v in after.values():
        v.sort()
    st, out = SF.open_state(os.path.join(work, "state")), os.path.join(work, "out")
    assert SF.meta(st, "last_sale") is None, "the work folder holds a state already: every step would see the future"
    table_path = os.path.join(out, "equip_deviation_web", "equip_feed.json")
    seen, bought, times = set(), {r: {} for r in rules}, []
    log = lambda m: None   # noqa: E731
    t0 = time.time()
    for k in range(len(edges) - 1):
        t1 = time.time()
        SF.run(db, st, out, log, upto=sale_hi[k], upto_scan=scan_hi[k])
        run_s = time.time() - t1
        times.append(run_s)
        table = json.load(open(table_path, encoding="utf-8"))
        n = 0
        for item, price, serial, stats, seller, jd in db.execute(OFFERS, (scan_hi[k], scan_hi[k + 1])):
            if item not in equip or (seller or "").lower() in ours:
                continue
            sk = EF.serial_key(serial)
            h = hash((item, sk, price))   # (a number a copy and price: a week of them stays small)
            if h in seen:
                continue
            seen.add(h)
            n += 1
            t = SF.jd_ms(jd)
            if t < SF.jd_ms(edges[k]):
                continue   # (a scan uploaded late: this table holds sales from after it)
            for name, mod in rules.items():
                if (item, sk) in bought[name]:
                    continue
                ok, _, p = mod.decide(table, item, stats, price, seller, serial, now_ms=t)
                if ok and BR.lot_pays(False, p["sell"], price):
                    bought[name][(item, sk)] = {"key": f"{item}|{ck(stats)}", "sk": sk, "t": t, "price": price, "sell": p["sell"], "bid": p["bid"],
                                                "fair": p["fair"], "n": p["n"], "N": p["N"], "s_w": p.get("s_w"), "q_med": p.get("q_med")}
        if k < 2 or k % 12 == 0 or k == len(edges) - 2:
            print(f"step {k + 1}/{len(edges) - 1}: refresh {run_s:.1f} s, {n:,} offers priced, bought old {len(bought['old'])} "
                  f"new {len(bought['new'])}, {time.time() - t0:.0f} s in all", flush=True)
    print(f"refresh steps after the first: median {statistics.median(times[1:]):.1f} s, longest {max(times[1:]):.1f} s", flush=True)
    names = dict(db.execute("SELECT item_id, name FROM game_items"))
    res = {}
    for name, buys in bought.items():
        for b in buys.values():
            b["profit"] = outcome(after.get(b["key"], ()), b["t"], b["price"], b["sell"], b["sk"])
            b["name"] = names.get(int(b["key"].split("|")[0]))
        sold = [b for b in buys.values() if b["profit"] is not None]
        lose = [b for b in sold if b["profit"] < 0]
        uns = [b for b in buys.values() if b["profit"] is None]
        res[name] = {"buys": len(buys), "paid": sum(b["price"] for b in buys.values()), "profit": sum(b["profit"] for b in sold),
                     "losers": len(lose), "lost": sum(b["profit"] for b in lose), "unsold": len(uns),
                     "unsold_paid": sum(b["price"] for b in uns)}
    both = set(bought["old"]) & set(bought["new"])
    print(f"\n{days:g} days in {step:g} h steps, {len(seen):,} offers")
    print(f"{'rule':6}{'buys':>6}{'paid':>14}{'profit':>14}{'losers':>8}{'lost':>12}{'unsold':>8}{'unsold paid':>13}")
    for name, r in res.items():
        print(f"{name:6}{r['buys']:>6}{r['paid']:>14,.0f}{r['profit']:>14,.0f}{r['losers']:>8}{r['lost']:>12,.0f}{r['unsold']:>8}"
              f"{r['unsold_paid']:>13,.0f}")
    print(f"bought by both: {len(both)}; only old: {len(bought['old']) - len(both)}; only new: {len(bought['new']) - len(both)}")
    json.dump({"res": res, "buys": {n: [dict(b, copy=f"{k[0]}|{k[1]}", both=k in both) for k, b in v.items()] for n, v in bought.items()}},
              open(os.path.join(work, "replay.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
