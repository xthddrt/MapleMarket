"""Put the right serials on listings read from the game server's data before the 2026-11-18 fix of packet_shop.

Before it, a stack of stars or bullets got its serial read 4 bytes late (half the serial and 4 bytes of the next field:
3,632 stacks under 206 values, so different stacks looked like one copy to sales.same_slots), and regular equipment
3 bytes early (one value per copy still, but not the game's serial). Each scan read from the server's data
(scans.source 'server') is found again in the recordings (its shop's header: the same seller_id and shop number, the
nearest in time within MATCH_S), its list read again with today's packet_shop, and each listing's serial set from it
when the slot is the same (position, item id, price). Listings of server scans with no recording left (or that don't
match) get serial NULL: not known, rather than wrong (sales then pair them by item, price and quantity, as screen
readings). Then sales are worked out again (sales.rebuild); sync_client sends the changed rows to the server, whose
sales are worked out again because sales.py changed.

    .venv/bin/python tools/repair_serials.py [RECORDING.jsonl ...]        dry run: what would change
    .venv/bin/python tools/repair_serials.py --apply [RECORDING.jsonl ...]
    .venv/bin/python tools/repair_serials.py --apply --no-rebuild ...   the serials only (safe while the scraper runs:
                                                     small transactions); then, with the scraper stopped:
    .venv/bin/python -c "import sqlite3, sales, shop_reader as sr; sales.rebuild(sqlite3.connect(sr.DB_PATH))"

Recordings: captures/packets/proxy-*.jsonl and the compressed proxy-*.jsonl.gz by default. Make a copy of market.db first (--apply says where it put one).
Run it after the scraper runs today's packet_shop (a scraper started before keeps writing the old serials; run again).
"""
import collections
import glob
import os
import shutil
import sqlite3
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import sales  # noqa: E402
import shop_reader as sr  # noqa: E402
from tools.check_packet_shops import opens  # noqa: E402

MATCH_S = 30     # a scan starts within this long of its shop's header (the click, then the window)
BATCH = 2000     # listings changed per transaction
RECENT_MIN = 10  # scans younger than this are left alone (the scraper may still be writing them)


def plan(db, paths):
    """({listing id: new serial or None}, counts)."""
    c, new = collections.Counter(), {}
    reread = {}   # scan id -> slots read again
    for path in paths:
        for t_ns, head, body in opens(path):
            try:
                header, slots = ps.parse_header(head), ps.parse_items(body)
            except ps.Unknown:
                c["recorded shops not read"] += 1
                continue
            t = datetime.fromtimestamp(t_ns / 1e9).astimezone().isoformat()
            scan = db.execute("SELECT id FROM scans WHERE source = 'server' AND seller_id = ? AND shop_id = ? AND "
                              "abs(julianday(started_at) - julianday(?)) * 86400 < ? "
                              "ORDER BY abs(julianday(started_at) - julianday(?)) LIMIT 1",
                              (header["seller_id"], header["object_id"], t, MATCH_S, t)).fetchone()
            if scan is not None:
                reread[scan[0]] = slots
    # (a scan of the last minutes may still be written, its recording not flushed yet: left for the next run)
    for scan_id, in db.execute("SELECT id FROM scans WHERE source = 'server' AND "
                               "julianday(started_at) < julianday('now') - ? / 1440.0", (RECENT_MIN,)).fetchall():
        rows = db.execute("SELECT id, position, item_id, price, serial FROM listings WHERE scan_id = ?", (scan_id,)).fetchall()
        slots = reread.get(scan_id)
        c["server scans"] += 1
        c["server scans found in a recording"] += slots is not None
        for lid, pos, item_id, price, serial in rows:
            if serial is None:
                continue
            s = slots[pos] if slots is not None and 0 <= pos < len(slots) else None
            if s is not None and (s["item_id"], s["price"]) == (item_id, price):
                right = s["serial"]
                c["listings re-read"] += 1
            else:
                right = None
                c["listings not re-read (serial set to NULL)"] += 1
            if right != serial:
                new[lid] = right
                kind = "stars/bullets" if item_id // 10000 in ps.RECHARGEABLE else "equipment and others"
                c[f"serials changed: {kind}"] += 1
    return new, c


def main(argv):
    apply, rebuild = "--apply" in argv, "--no-rebuild" not in argv
    paths = [p for p in argv if p not in ("--apply", "--no-rebuild")] or sorted(glob.glob(os.path.join(ps.ROOT, "captures", "packets", "proxy-*.jsonl*")))
    db = sqlite3.connect(sr.DB_PATH, timeout=60)
    new, c = plan(db, paths)
    for k, v in sorted(c.items()):
        print(f"{v:>8}  {k}")
    if not apply:
        print("dry run: nothing changed (--apply to change them)")
        return 0
    copy = sr.DB_PATH + datetime.now().strftime(".before-serials-%Y%m%d-%H%M%S")
    db.execute("VACUUM INTO ?", (copy,))
    print("copy of the database before:", copy)
    rows = [(v, k) for k, v in new.items()]
    for i in range(0, len(rows), BATCH):   # (short transactions: a scraper writing meanwhile waits at most ~5 s)
        with db:
            db.executemany("UPDATE listings SET serial = ? WHERE id = ?", rows[i:i + BATCH])
    print(f"{len(new)} serials changed")
    if rebuild:
        print("working out the sales again ...")
        sales.rebuild(db)
    else:
        print("sales not worked out again (--no-rebuild): do it with the scraper stopped (see the top of this file)")
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
