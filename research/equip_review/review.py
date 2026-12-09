"""The equipment buy trigger, checked by eye (owner, 2026-12-09: "pull up the top 50 variants with atleast 1 sale in the
last 7 days and 3 identical sales in its history. and show me plots of its sales and quotes and our fair ... where i can
click a radio box and comment if i think we should have bought something").

  variant  an equipment copy's item, stats and slots left (equip_feed.copy_key); its identical sales: other sellers'
  top 50   by the mesos of its identical sales in the last 7 days, with 1+ there and 3+ in all the data
  replay   the real refresh (research/lean/sales_fair.py) brought up hour by hour over the last DAYS days, as
           research/four_metrics/replay_equip.py: each hour's table (equip_feed.json, what a PC holds) gives the
           variant's line (equip_feed.price: fair, our list price, bid) and judges every other seller's copy listed in
           the next hour's scans (equip_feed.decide and buy_rule.lot_pays, as buyer.on_page): would the trigger fire
  shown    SHOW days of its sales (ours apart) and offers; our buy orders for it come from the server (orders.json)

Sellers are not written out (each offer and sale only says whether it was ours).

    .venv/bin/python research/equip_review/review.py <central.db> <empty work folder> <out.json> [--days 7] [--show 14]
"""
import json
import math
import os
import sqlite3
import sys
import time
from collections import deque

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, "research", "lean"), os.path.join(REPO, "research", "four_metrics"), REPO]
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402
import sales_fair as SF  # noqa: E402
import trade_items  # noqa: E402
from replay_equip import OFFERS, ids_by  # noqa: E402

SALES = """
SELECT x.item_id, x.unit_price, julianday(x.seen_at), l.stats, l.serial, x.seller FROM sales x LEFT JOIN listings l
ON l.id = x.listing_id WHERE x.unit_price > 0 AND l.stats IS NOT NULL"""
TOP, MIN_SALES = 50, 3
LINE = 0.875   # the live buy line (low_offers.LINE)


def bid1(p):
    """Proposal 1's bid: the S-curve on our list fair x chance, no cheapest-unsold-copy cap (shortcut: "sell" is still
    price()'s, whose under-10-sales rival cap reads a bid with the cap; the top variants have 10+ sales)."""
    base = p["sell"] * p["chance"]
    return EF.share(base) * base


def main():
    args = sys.argv[1:]
    opt = lambda name, d: type(d)(args[args.index(name) + 1]) if name in args else d   # noqa: E731
    src, work, out_json = args[:3]
    show = opt("--show", 14.0)
    days = opt("--days", show)   # (owner, 2026-12-09: "i want it to be for the entire timeline")
    fair_table = opt("--fair-table", "")   # (a table as of the end: also the top 50 by its fair; owner, 2026-12-09)
    db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    end = db.execute("SELECT julianday(MAX(scanned_at)) FROM scans").fetchone()[0]
    if show <= 0:   # (--show 0: from the data's first hour; owner, 2026-12-09: "the buy logic for the entire time period")
        show = days = (math.floor((end - db.execute("SELECT julianday(MIN(scanned_at)) FROM scans").fetchone()[0]) * 24) - 1) / 24   # (an hour after the first scan: the job needs one)
    equip = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE category = 'Equip' AND COALESCE(is_cash, 0) = 0")}
    names = dict(db.execute("SELECT item_id, name FROM game_items"))
    ours = {s.lower() for s in trade_items.OUR_SELLERS}
    cks = {}

    def ck(stats):
        if stats not in cks:
            try:
                cks[stats] = EF.copy_key(stats)
            except (ValueError, TypeError, AttributeError):
                cks[stats] = None
        return cks[stats]

    sales = {}   # key -> [(t ms, price, ours?, serial key)]
    for item, price, jd, stats, serial, seller in db.execute(SALES):
        if item in equip and jd is not None and ck(stats) is not None:
            sales.setdefault(f"{item}|{ck(stats)}", []).append(
                (SF.jd_ms(jd), price, (seller or "").lower() in ours, EF.serial_key(serial)))
    t7, t_show, t_end = SF.jd_ms(end - 7), SF.jd_ms(end - show), SF.jd_ms(end)
    rank = []
    for key, v in sales.items():
        other = [s for s in v if not s[2]]
        recent = [s for s in other if s[0] >= t7]
        if len(other) >= MIN_SALES and recent:
            rank.append((sum(s[1] for s in recent), key, len(other), len(recent)))
    rank.sort(reverse=True)
    top = {key for _, key, _, _ in rank[:TOP]}
    by_fair = []
    if fair_table:
        tab = json.load(open(fair_table, encoding="utf-8")).get("items") or {}
        for m, key, n, n7 in rank:
            g = (tab.get(key.split("|", 1)[0]) or {}).get(key.split("|", 1)[1])
            p = EF.price(g, None, None, now_ms=t_end) if g else None
            if p:
                by_fair.append((p["fair"], key))
        by_fair = {key for _, key in sorted(by_fair, reverse=True)[:TOP]}
    rank = [r for r in rank if r[1] in top or r[1] in by_fair]
    pick = {key: {"key": key, "item": int(key.split("|")[0]), "name": names.get(int(key.split("|")[0])),
                  "label": SF._label(key.split("|", 1)[1]), "mesos7": m, "n_all": n, "n7": n7,
                  "excluded": int(key.split("|")[0]) in EF.excluded(), "line": [], "offers": [],
                  "sales": [[t, p, o, sk] for t, p, o, sk in sorted(sales[key]) if t >= t_show]}
            for m, key, n, n7 in rank}
    for key in by_fair:
        pick[key]["top_fair"] = True
    for key in top:
        pick[key]["top_mesos"] = True
    print(f"{len(rank):,} variants pass (1+ sale in 7 days, {MIN_SALES}+ in all); the top {len(pick)} from "
          f"{rank[0][0]:,.0f} to {rank[min(TOP, len(rank)) - 1][0]:,.0f} mesos in 7 days", flush=True)
    items = {v["item"] for v in pick.values()}
    # (offers before the replay's first hour: shown, not judged)
    for item, price, serial, stats, seller, jd in db.execute(
            OFFERS.replace("c.id > ? AND c.id <= ?", "julianday(c.scanned_at) >= ? AND julianday(c.scanned_at) < ?"),
            (end - show, end - days)):
        if item in items and (seller or "").lower() not in ours and f"{item}|{ck(stats)}" in pick:
            pick[f"{item}|{ck(stats)}"]["offers"].append([SF.jd_ms(jd), price, None, None, EF.serial_key(serial)])
    edges = [end - days + k / 24 for k in range(int(days * 24) + 1)]
    sale_hi, scan_hi = ids_by(db, "sales", "seen_at", edges), ids_by(db, "scans", "scanned_at", edges)
    st, out = SF.open_state(os.path.join(work, "state")), os.path.join(work, "out")
    assert SF.meta(st, "last_sale") is None, "the work folder holds a state already: every step would see the future"
    table_path = os.path.join(out, "equip_deviation_web", "equip_feed.json")
    seen, t0, recent = set(), time.time(), {}
    for k in range(len(edges) - 1):
        SF.run(db, st, out, lambda m: None, upto=sale_hi[k], upto_scan=scan_hi[k])
        table = json.load(open(table_path, encoding="utf-8"))
        at = SF.jd_ms(edges[k])
        for v in pick.values():
            item, c = v["key"].split("|", 1)
            g = ((table.get("items") or {}).get(item) or {}).get(c)
            p = EF.price(g, None, None, now_ms=at) if g else None
            v["line"].append([at] + ([round(p[x]) if p[x] is not None else None for x in ("fair", "sell", "bid", "s_med")]
                                     + [round(p["q_med"]) if p.get("q_med") else None, p["n"], round(p["N"], 2), p["stood"] and round(p["stood"]), round(bid1(p))]
                                     if p else [None] * 9))
        rows = sorted((r for r in db.execute(OFFERS, (scan_hi[k], scan_hi[k + 1]))
                       if r[0] in items and (r[4] or "").lower() not in ours), key=lambda r: r[5])
        for item, price, serial, stats, seller, jd in rows:
            key = f"{item}|{ck(stats)}"
            if key not in pick:
                continue
            # the 12.5% buy line's number: the lowest offer by another seller read in the 30 minutes before (every read)
            t, who, q = SF.jd_ms(jd), (seller or "").lower(), recent.setdefault(key, deque())
            while q and q[0][0] < t - 30 * 60_000:
                q.popleft()
            low = min((x for _, s2, x in q if s2 != who), default=None)
            q.append((t, who, price))
            sk = EF.serial_key(serial)
            if (sk, price) in seen:   # (each copy at each price once: its first reading)
                continue
            seen.add((sk, price))
            ok, why, p = EF.decide(table, item, stats, price, seller, serial, now_ms=SF.jd_ms(jd))
            if ok and not BR.lot_pays(False, p["sell"], price):
                ok, why = False, f"brings {BR.list_profit(p['sell'], price):,.0f} at our list, under {BR.MIN_PROFIT:,}"
            # proposal 1 (2026-12-09): the bid without the cheapest-unsold-copy cap, under the 12.5% line
            one = (p is not None and (p["sell"] >= EF.MIN_FAIR or EF.BASE_ANY_FAIR.get(item) == ck(stats))
                   and BR.lot_pays(False, p["sell"], price) and price <= bid1(p))
            pick[key]["offers"].append([SF.jd_ms(jd), price, bool(ok), why, sk, round(p["bid"]) if p else None]
                                       + ([p["stood"] and round(p["stood"]), round(p["sell"]), round(p["chance"], 4)] if p else [None] * 3)
                                       + [low, int(one) + int(one and low is not None and price > LINE * low)])
        if k % 12 == 0 or k == len(edges) - 2:
            print(f"hour {k + 1}/{len(edges) - 1}: {time.time() - t0:.0f} s", flush=True)
    json.dump({"generated": t_end, "days": days, "show": show, "variants": [pick[k] for _, k, _, _ in rank]},
              open(out_json, "w"), separators=(",", ":"))
    fired = sum(1 for v in pick.values() for o in v["offers"] if o[2])
    print(f"done: {len(pick)} variants, {sum(len(v['offers']) for v in pick.values()):,} offers, the trigger fired on {fired}",
          flush=True)


if __name__ == "__main__":
    main()
