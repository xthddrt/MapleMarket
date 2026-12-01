"""Offers the buy trigger should have fired on but no PC acted on (owner, 2026-10-15: "check if there is any items that
we did NOT fire a buy trigger when we should have").

Every live offer of a traded item (every stat scroll, tradeable NX) any PC read in the window, against the trigger as
it is now (buy_rule.is_buy, M from strategy) with the item's fair price at that reading (fair_simple, causal: only
what was known before it, as the feed had it, give or take its 15 minutes). An offer is one seller's item at one price
and bundle; it counts as acted on if any PC's log (the server's pc_log) has a decision line for it ("WOULD BUY",
"BUY ORDER sent", "BUY <outcome>", "buy skipped: <reason>") under that seller's shop; the PC it runs on, its own crawl logs
too (the server keeps each PC's last 50,000 lines only). An offer read only by PCs whose log of that time is gone is
"can't be checked", not a miss. Each miss gets the buyer's own reasons it would have passed it over (not read
exactly, fewer than 10 sales known, our own store), else "?". Misses a few % under the limit are within the live
feed's fair vs this after-the-fact fair (2026-10-15: equal at the median, 5% lower for 1 offer in 10).
Seller names are never printed.

Needs the frozen snapshot and the model's events of it (as refresh_scalp makes them):
    .venv/bin/python deploy/fetch_central.py, then the freeze, quote_book.py --pkl-only, harness/data.py --rebuild
    .venv/bin/python tools/missed_triggers.py [--since 2026-10-14T07:21-06:00] [--csv out.csv]
"""
import argparse
import collections
import csv
import datetime
import glob
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
sys.path.insert(0, os.path.join(ROOT, "research", "fairprice"))
sys.path.insert(0, os.path.join(ROOT, "research", "optimize"))
import numpy as np

import buy_rule
import mm_paths
import trade_items

MF = {"fee": 0.03, "loc": 0.94}
OUR_STORES = {"amwf", "thrifty"}
MIN_SALES = 10
MATCH_MIN = 20   # a decision line within this many minutes of one of the offer's readings
HEADER = re.compile(r"^\s*\d\d:\d\d:\d\d (\S+) - ['\"]")
DECISION = re.compile(r"^\s*(WOULD BUY|BUY |buy skipped:|buy check: not a buy:)")
SLOT = re.compile(r" slot (\d+): ")
NOT_A_BUY = "buy check: not a buy:"


def jd_of(text, db):
    return db.execute("SELECT julianday(?)", (text,)).fetchone()[0]


CLOCK = re.compile(r"\b(\d\d):(\d\d):(\d\d)\b")


def local_lines(machine, since_jd, utc_offset_h=-6):
    """(machine, jd, line) of this PC's own crawl logs (logs/crawl_<date>_<time>.log: the whole day, where the server
    keeps only each PC's last 50,000 lines); a line's time is the last clock time printed before it."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "logs", "crawl_*.log"))):
        m = re.search(r"crawl_(\d{4}-\d\d-\d\d)_(\d\d)(\d\d)(\d\d)\.log$", path)
        if not m:
            continue
        day = datetime.date.fromisoformat(m.group(1))
        last = None
        for line in open(path, encoding="utf-8", errors="replace"):
            c = CLOCK.search(line)
            if c:
                t = datetime.time(*map(int, c.groups()))
                if last is not None and t < last.time() and (last.hour - t.hour) >= 12:
                    day += datetime.timedelta(days=1)   # (past midnight)
                last = datetime.datetime.combine(day, t)
            if last is None:
                continue
            jd = (last - datetime.timedelta(hours=utc_offset_h) - datetime.datetime(1970, 1, 1)).total_seconds() / 86400 \
                + 2440587.5
            if jd >= since_jd - 0.05:
                out.append((machine, jd, line.rstrip("\n")))
    return out


def decisions(db, names, since_jd, extra=()):
    """{(seller, item_id): [(jd, machine, line)]} from pc_log. A decision is printed while the shop's pages are read,
    BEFORE its "HH:MM:SS seller - 'title': n items" line: it's put under the next shop line of that PC (and the one
    before, in case the reading was left without one)."""
    out, by_slot = collections.defaultdict(list), collections.defaultdict(list)
    prev, pending = {}, collections.defaultdict(list)
    by_len = sorted(names, key=len, reverse=True)
    rows = list(db.execute("SELECT machine, julianday(at), line FROM pc_log WHERE julianday(at) >= ? - 0.05 "
                           "ORDER BY machine, id", (since_jd,)))
    for machine, at, line in rows + [(m + "/local", t, l) for m, t, l in extra]:
        machine_key = machine   # (the local copy kept apart: its order is its own)
        machine = machine.split("/")[0]
        m = HEADER.match(line)
        if m:
            seller = m.group(1).lower()
            for item, rec in pending.pop(machine_key, []):
                out[(seller, item)].append(rec)
            prev[machine_key] = seller
            continue
        if not DECISION.match(line):
            continue
        name = next((n for n in by_len if f"{n} slot " in line), None)
        if name:
            rec = (at, machine, line.strip())
            slot = SLOT.search(line[line.index(name):])
            if slot:   # (also by PC, item and slot: the shop line before it may be gone from the server's log)
                by_slot[(machine, names[name], int(slot.group(1)))].append(rec)
            pending[machine_key].append((names[name], rec))
            if machine_key in prev:
                out[(prev[machine_key], names[name])].append(rec)
    return out, by_slot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-10-14T07:21:00-06:00", help="the trigger as it is now went live then")
    ap.add_argument("--csv", help="every qualifying offer, acted on or not")
    args = ap.parse_args()
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    since = jd_of(args.since, db)
    log_from = db.execute("SELECT min(julianday(at)) FROM pc_log").fetchone()[0]
    if log_from > since:
        print(f"note: the server's PC logs start at {db.execute('SELECT min(at) FROM pc_log').fetchone()[0]}: "
              "from there on", flush=True)
        since = log_from
    traded = trade_items.buy_ids(db)
    names = {n: i for i, n in db.execute("SELECT item_id, name FROM game_items") if i in traded}

    import harness.data as H
    import fair_simple
    import fair_v3
    import strategy as ST
    ev = fair_v3.item_events(H.load_events(index=False))
    model = fair_simple.FairModel.from_db(t_fit=H.T_END + 1e-6, item_events=ev)
    stack = ST.stackable([str(i) for i in traded], mm_paths.DB)
    sales_t = collections.defaultdict(list)
    s = H.load_events(index=False).sales
    for i, t in zip(s.item_id.astype(int), s.t_known.astype(float)):
        sales_t[i].append(t)
    sales_t = {i: np.sort(np.array(v)) for i, v in sales_t.items()}
    M = float(ST.TRADING_MESOS)

    rows = db.execute(
        "SELECT julianday(s.scanned_at), s.scanned_at, s.machine, s.channel, s.room, lower(s.seller), l.item_id, "
        "l.item_name, l.price, l.bundle_size, l.quantity, l.name_checked, l.price_checked, l.item_id_checked, l.position "
        "FROM scans s JOIN listings l ON l.scan_id = s.id "
        "WHERE julianday(s.scanned_at) >= ? AND l.sold = 0 AND l.price > 0 AND l.bundle_size > 0 "
        "AND l.item_id IS NOT NULL", (since,)).fetchall()
    rows = [r for r in rows if r[6] in traded]
    offers = collections.defaultdict(list)   # (seller, item, price each, bundle) -> readings
    for r in rows:
        offers[(r[5], r[6], round(r[8] / r[9], 2), r[9])].append(r)
    # the fair at each reading, per item at once
    fair_at = {}
    by_item = collections.defaultdict(list)
    for r in rows:
        by_item[r[6]].append(r[0])
    for item, ts in by_item.items():
        ts = np.array(sorted(set(ts)))
        f, _ = model.predict(str(item), ts)
        fair_at.update({(item, t): 10 ** v if np.isfinite(v) else None for t, v in zip(ts, f)})
    try:   # (this PC's own crawl logs, under its machine name: the whole day, not just the server's last lines)
        import sync_client
        me = sync_client.load_config().get("machine")
    except Exception:   # noqa: BLE001
        me = None
    dec, by_slot = decisions(db, names, since, local_lines(me, since) if me else ())
    # where each PC's decisions can be checked from: its first line on the server (it keeps the last 50,000), or the
    # window's start for this PC (its own logs)
    covered = {m: t for m, t in db.execute("SELECT machine, min(julianday(at)) FROM pc_log GROUP BY machine")}
    if me:
        covered[me] = since

    id_name = {i: n for i, n in db.execute("SELECT item_id, name FROM game_items")}
    qualifying, missed, unknown = [], [], []
    for (seller, item, each, bundle), reads in offers.items():
        gname = id_name.get(int(item))   # (a Lesser scroll's own slot charge: OWNER_DECISIONS 46)
        hits = [r for r in reads if fair_at.get((item, r[0])) and
                buy_rule.is_buy(MF, str(item) in stack, fair_at[(item, r[0])], each, M, name=gname, item_id=item)]
        if not hits:
            continue
        first = hits[0]
        fair = fair_at[(item, first[0])]
        lim = buy_rule.limit_price(MF, str(item) in stack, fair, M, gname, item_id=item)
        found = {d for d in dec.get((seller, item), []) if any(abs(d[0] - r[0]) * 1440 <= MATCH_MIN for r in reads)}
        found |= {d for r in reads for d in by_slot.get((r[2], item, r[14] + 1), []) if abs(d[0] - r[0]) * 1440 <= 5}
        lines = [d for d in sorted(found) if not d[2].startswith(NOT_A_BUY)]
        said_no = [d for d in sorted(found) if d[2].startswith(NOT_A_BUY)]
        checkable = [r for r in hits if r[0] >= covered.get(r[2], float("inf"))]
        why = [f"the live feed said not a buy ({d[1]}: {d[2][len(NOT_A_BUY):].strip()[:120]})" for d in said_no[:1]]
        if seller in OUR_STORES:
            why.append("our own store")
        if not any(r[11] and r[12] and r[13] for r in hits):
            why.append("never read exactly (name/price/item not verified)")
        n_sales = int(np.searchsorted(sales_t.get(item, np.array([])), first[0]))
        if n_sales < MIN_SALES:
            why.append(f"fewer than {MIN_SALES} sales known ({n_sales})")
        sold = db.execute(
            "SELECT datetime(seen_at, '-6 hours'), kind, quantity FROM sales WHERE lower(seller) = ? AND item_id = ? "
            "AND abs(1.0 * unit_price / bundle_size - ?) < 0.01 AND julianday(seen_at) BETWEEN ? AND ? + 1 "
            "ORDER BY julianday(seen_at) LIMIT 1", (seller, item, each, first[0] - 1 / 1440, first[0])).fetchone()
        rec = dict(first_seen=first[1], machines=",".join(sorted({r[2] for r in hits})), reads=len(hits),
                   channel=first[3], room=first[4], item=first[7], item_id=item, price_each=each, bundle=bundle,
                   qty=first[10], fair=round(fair), limit=round(lim), below_limit_pct=round(100 * (1 - each / lim), 1) if lim else None,
                   acted=bool(lines), checkable=bool(checkable), action=lines[0][2][:90] if lines else "", reasons="; ".join(why),
                   n_sales=n_sales, last_seen=max(r[1] for r in reads), read_by=",".join(sorted({r[2] for r in reads})),
                   sold_seen=f"{sold[0]} ({sold[1]}, {sold[2]})" if sold else "",
                   actions=" | ".join(f"{d[1]}: {d[2][:110]}" for d in sorted(set(lines))))
        qualifying.append(rec)
        if not lines and checkable:
            missed.append(rec)
        elif not lines:
            unknown.append(rec)

    print(f"window: {args.since} to the last scan; {len(rows):,} readings of traded items' live offers, "
          f"{len(offers):,} distinct offers; {len(qualifying)} qualify under today's trigger (M {M:,.0f})")
    print(f"acted on: {sum(r['acted'] for r in qualifying)}; NOT acted on: {len(missed)}; can't be checked (read only "
          f"by a PC whose log of that time is gone from the server): {len(unknown)}")
    expl = [r for r in missed if r["reasons"]]
    print(f"  of those, explained by the buyer's own rules: {len(expl)}; unexplained: {len(missed) - len(expl)}")
    print()
    for r in sorted(missed, key=lambda r: r["first_seen"]):
        print(f"{r['first_seen'][5:16]} ch{r['channel']:>2} r{r['room']:>2} {r['machines']:<11} x{r['reads']:<2} "
              f"{r['item'][:44]:<44} {r['price_each']:>9,.0f} (bundle {r['bundle']}, qty {r['qty']}) fair {r['fair']:>9,} "
              f"limit {r['limit']:>9,} {r['below_limit_pct']:>5}% under | {r['reasons'] or '?'}")
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(qualifying[0]))
            w.writeheader()
            w.writerows(qualifying)


if __name__ == "__main__":
    main()
