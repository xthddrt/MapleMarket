"""Our store's past equipment sales given the serial of the copy that sold, from the server's reads of our own store
(owner, 2026-12-09: Counterfeits' Blue Sauna Robe paid 560,000 "sold" at 112,999 on the Buyers tab; "yes build it": a
sale is matched to its own copy by serial, buyers.lots_of). Sales logged from now on carry it themselves
(store_policy.record_packet_sales); this gives the ones before.

    .venv/bin/python tools/backfill_sale_serials.py <runner folder> <account> [--days 14] [--db <file>] [--dry]

For each store opening with equipment sales (logs/store_listed.jsonl, logs/store_sales.jsonl): the server's reads
(GET /api/rows, tools/fetch_rows.fetch) of those items from 15 min before the opening to its last sale, into --db (a
scratch database; default logs/sale_serials_rows.db, never pushed). A sale's copy: our own store's listing of the item
(seller = the account) at the sale's price, read in that opening; one copy: it; several (copies listed at one price):
the oldest bought of them not given to another sale. Written to logs/store_sale_serials.json {"<at>|<row>|<item_id>":
serial}, which buyer_report sends with the sales that have none.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyers  # noqa: E402
import sync_client  # noqa: E402
from tools import fetch_rows  # noqa: E402

PAD_S = 900   # (our store read minutes after it opened: the window from a little before the opening)


def ts(iso):
    return datetime.fromisoformat(iso).timestamp()


def jsonl(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def sale_key(s):
    return f"{s.get('at')}|{s.get('row')}|{s.get('item_id')}"


def is_equip(item_id):
    return item_id // 1_000_000 == 1


def sessions(sales, opens, have):
    """{opening time: [sales]} of the equipment sales without a serial (have: keys given already)."""
    starts = sorted(o["opened_at"] for o in opens if isinstance(o.get("opened_at"), (int, float)))
    out = {}
    for s in sales:
        if not is_equip(s["item_id"]) or s.get("serial") or sale_key(s) in have:
            continue
        t = ts(s["at"])
        o = max((x for x in starts if x <= t + 5), default=None)
        if o is not None and t - o < 3 * 86400:
            out.setdefault(o, []).append(s)
    return out


def pick(db, account, opened, sale, buys, taken):
    """The sale's copy's serial (or None) and how: our listings of the item at its price, read since the opening."""
    each = int(sale.get("each") or (sale.get("paid") or 0) // max(1, int(sale.get("units") or 1)))
    rows = db.execute("SELECT c.scanned_at, l.serial FROM listings l JOIN scans c ON c.id = l.scan_id WHERE "
                      "l.item_id = ? AND l.price = ? AND lower(c.seller) = ?", (sale["item_id"], each, account.lower())).fetchall()
    t = ts(sale["at"])
    seen = {buyers._skey(s) for at, s in rows if s and opened - PAD_S <= ts(at) <= t + 60}
    seen.discard(None)
    bought = [b for b in buys if b["item_id"] == sale["item_id"] and buyers._skey(b.get("serial")) in seen
              and ts(b["at"]) <= t and buyers._skey(b.get("serial")) not in taken]
    if not seen:
        return None, "not read in our store at that price"
    if len(seen) == 1:
        s = next(iter(seen))
        return (s, "its one copy") if s not in taken else (None, "its one copy given to another sale")
    if not bought:
        return None, f"{len(seen)} copies at that price, none bought on record"
    b = min(bought, key=lambda b: ts(b["at"]))
    return buyers._skey(b["serial"]), f"{len(seen)} copies at that price: the oldest bought"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root")
    ap.add_argument("account")
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--db", default=None)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    logs = os.path.join(a.root, "logs")
    out_path = os.path.join(logs, "store_sale_serials.json")
    try:
        have = json.load(open(out_path, encoding="utf-8"))
    except (OSError, ValueError):
        have = {}
    since = time.time() - a.days * 86400
    sales = [s for s in jsonl(os.path.join(logs, "store_sales.jsonl")) if s.get("at") and ts(s["at"]) >= since]
    buys = [b for b in jsonl(os.path.join(logs, "buys.jsonl")) if b.get("outcome") == "bought" and b.get("serial")]
    opens = jsonl(os.path.join(logs, "store_listed.jsonl"))
    todo = sessions(sales, opens, have)
    print(f"{a.account}: {sum(map(len, todo.values()))} equipment sales without a serial in {len(todo)} store openings")
    sync_client.CONFIG = os.path.join(a.root, "config.local.json")
    cfg = sync_client.load_config()
    path = a.db or os.path.join(logs, "sale_serials_rows.db")
    taken = {buyers._skey(s.get("serial")) for s in sales if s.get("serial")} | {buyers._skey(v) for v in have.values()}
    got = dict(have)
    hows = {}
    for opened in sorted(todo):
        ss = todo[opened]
        lo, hi = (opened - PAD_S) * 1000, (max(ts(s["at"]) for s in ss) + 60) * 1000
        end, err = None, None
        for k in range(3):   # (the server busy or restarting: 502; again after a pause)
            try:
                end, err, _ = fetch_rows.fetch(cfg, path, int(lo), int(hi), sorted({s["item_id"] for s in ss}),
                                               log=lambda *_: None)
            except Exception as e:   # noqa: BLE001
                end, err = None, repr(e)[:120]
            if end is not None:
                break
            time.sleep(20 * (k + 1))
        if end is None:
            print(f"  {datetime.fromtimestamp(opened):%m-%d %H:%M}: not fetched ({err}); run it again")
            continue
        db = sqlite3.connect(path)
        for s in sorted(ss, key=lambda s: ts(s["at"])):
            serial, how = pick(db, a.account, opened, s, buys, taken)
            hows[how] = hows.get(how, 0) + 1
            if serial:
                got[sale_key(s)] = serial
                taken.add(serial)
        db.close()
        if not a.dry:   # (after each opening: a run cut off keeps what it found)
            tmp = out_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(got, f)
            os.replace(tmp, out_path)
    print(f"  {len(got) - len(have)} given a serial; " + ", ".join(f"{n} {h}" for h, n in sorted(hows.items(), key=lambda x: -x[1])))
    if not a.dry:
        print(f"  written: {out_path}")


if __name__ == "__main__":
    main()
