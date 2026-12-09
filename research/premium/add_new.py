"""All data to today for the premium test (owner, 2026-12-09: "you should rebuild test on all data up to today"): the
local central.db ends 2026-12-08 06:38 UTC; the server's rows since come from tools/fetch_rows.py (GET /api/rows).

  quotes  appended to research/four_metrics/extract.py's quote files in <fm folder>: every unsold listing of a shop's
          first read (the server's first_read) of a scan newer than the local database's last, our stores left out
  sales   a small database (<out.db>: game_items and sales) of central.db's sales and the fetched ones of those newer
          scans, for research/four_metrics/fair_table.py to read in place of central.db

    python3 -I research/premium/add_new.py <central.db> <fetched.db> <fm folder> <out.db>
"""
import math
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "four_metrics"))
import extract  # noqa: E402


def main(central, fetched, folder, out):
    db = sqlite3.connect(f"file:{central}?mode=ro", uri=True)
    mx = db.execute("SELECT MAX(id) FROM scans").fetchone()[0]
    equip = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE category = 'Equip' AND COALESCE(is_cash, 0) = 0")}
    ours = {s.lower() for s in extract.trade_items.OUR_SELLERS}
    new = sqlite3.connect(f"file:{fetched}?mode=ro", uri=True)
    # quotes: appended to the extract's files
    files = {(k, e): open(os.path.join(folder, f"quotes_{k}.{e}"), "ab") for k in ("items", "equip") for e in ("g.i8", "t.f8", "lp.f4")}
    from array import array
    cols = {k: (array("q"), array("d"), array("f")) for k in ("items", "equip")}
    n = {"items": 0, "equip": 0}
    for item, price, bundle, t, stats, seller in new.execute(
            "SELECT l.item_id, l.price, l.bundle_size, julianday(c.scanned_at), l.stats, c.seller FROM listings l JOIN scans c "
            "ON c.id = l.scan_id WHERE c.id > ? AND c.first_read = 1 AND l.sold = 0 AND l.price > 0", (mx,)):
        if item is None or t is None or (seller or "").lower() in ours:
            continue
        pe = float(price) if item // 10000 in extract.trade_items.RECHARGE else price / (bundle or 1)
        if not pe > 0:
            continue
        if item in equip:
            g, k = (extract.variant(item, stats) if stats else None), "equip"
            if g is None:
                continue
        else:
            g, k = item, "items"
        for a, v in zip(cols[k], (g, t, math.log10(pe))):
            a.append(v)
        n[k] += 1
    for k, (g, t, lp) in cols.items():
        g.tofile(files[(k, "g.i8")]), t.tofile(files[(k, "t.f8")]), lp.tofile(files[(k, "lp.f4")])
    for f in files.values():
        f.close()
    print(f"local data to scan {mx:,}; quotes added from the newer scans: {n['items']:,} item rows, {n['equip']:,} equipment rows")
    # sales: the two together in a small database
    if os.path.exists(out):
        os.remove(out)
    o = sqlite3.connect(out)
    o.execute(f"ATTACH 'file:{central}?mode=ro' AS c")
    o.execute(f"ATTACH 'file:{fetched}?mode=ro' AS n")
    o.execute("CREATE TABLE game_items AS SELECT * FROM c.game_items")
    o.execute("CREATE TABLE sales AS SELECT item_id, unit_price, bundle_size, seen_at, stats, mesos FROM c.sales")
    before = o.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
    o.execute("INSERT INTO sales SELECT item_id, unit_price, bundle_size, seen_at, stats, mesos FROM n.sales WHERE scan_id > ?", (mx,))
    o.commit()
    after = o.execute("SELECT COUNT(*), MAX(seen_at) FROM sales").fetchone()
    print(f"sales: {before:,} local + {after[0] - before:,} newer = {after[0]:,}, the last seen {after[1]}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
