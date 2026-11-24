"""The website's view of rows read from the game server's data (packet_shop, 2026-11-15) on made-up scans in a throwaway
database: the offers views and listing_log end with the new columns (listed_quantity, serial, upgrades, expires_at,
tag, pet_name, pet_level, source, seller_id), /api/quotes and /api/sales return them, and /api/scan gives each copy
with a serial the other listings of the same copy (serial_history). Offline: no game, no server.

    python tests/test_server_data_web.py      ends with FAILURES: n
"""
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import review_server  # noqa: E402
import schema  # noqa: E402

NEW = ["listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name", "pet_level", "source", "seller_id"]
checks = []


def check(name, got, want):
    checks.append((name, got, want))


db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, "
           "req_level INTEGER, nx_price INTEGER, nx_period_days INTEGER, upgrade_slots INTEGER)")
db.execute("INSERT INTO game_items VALUES (1082000, 'Work Gloves', 'Equip', 'Gloves', 0, 10, NULL, NULL, 5), "
           "(2000001, 'Orange Potion', 'Use', 'Potion', 0, 0, NULL, NULL, NULL)")
schema.ensure(db)


def crawl(start, room):
    return db.execute("INSERT INTO crawls (started_at, finished_at, channel, room, shops_found, shops_logged, shops_failed, "
                      "finished_all, server_shop_count) VALUES (?, ?, 1, ?, 1, 1, 0, 1, 3)", (start, start, room)).lastrowid


def scan(crawl_id, at, seller, room, source="server", seller_id=None):
    return db.execute("INSERT INTO scans (scanned_at, started_at, channel, room, seller, shop_title, title_checked, complete, "
                      "crawl_id, sign_x, sign_y, source, seller_id) VALUES (?, ?, 1, ?, ?, 't', 1, 1, ?, 100, 200, ?, ?)",
                      (at, at, room, seller, crawl_id, source, seller_id)).lastrowid


def listing(scan_id, pos, item_id, name, qty, price, sold=0, **kw):
    cols = ["scan_id", "position", "item_id", "item_name", "quantity", "bundle_size", "price", "sold", "name_checked",
            "price_checked", "raw_price"] + list(kw)
    vals = [scan_id, pos, item_id, name, qty, 1, price, sold, 1, 1, f"{price} (server data)"] + list(kw.values())
    return db.execute(f"INSERT INTO listings ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals).lastrowid


GLOVES = {"Remaining Enhancements": {"value": 2}, "Weapon Def.": {"value": 6}}
# Anna's shop in room 1 (earlier, moved since): the gloves, serial abc...; Ben's shop in room 2 now has the same copy
a = scan(crawl("2026-11-15T10:00:00-06:00", 1), "2026-11-15T10:01:00-06:00", "Anna", 1, seller_id=111)
la = listing(a, 0, 1082000, "Work Gloves", 1, 50000, listed_quantity=1, serial="00000000abcdef01", upgrades=2,
             stats=json.dumps(GLOVES), stats_checked=1, tag="Anna")
c2 = crawl("2026-11-15T11:00:00-06:00", 2)
b = scan(c2, "2026-11-15T11:01:00-06:00", "Ben", 2, seller_id=222)
lb = listing(b, 0, 1082000, "Work Gloves", 1, 65000, listed_quantity=1, serial="00000000abcdef01", upgrades=2,
             stats=json.dumps(GLOVES), stats_checked=1, tag="Anna")
lp = listing(b, 1, 2000001, "Orange Potion", 40, 150, listed_quantity=100, expires_at="2026-12-01T00:00:00")
lpet = listing(b, 7, 5000000, "Brown Kitty", 1, 9000000, listed_quantity=1, serial="00000000feed0001", pet_name="Mittens", pet_level=12)
# a screen-read shop: every new column NULL
s = scan(crawl("2026-11-15T11:30:00-06:00", 3), "2026-11-15T11:31:00-06:00", "Cara", 3, source=None)
ls = listing(s, 0, 2000001, "Orange Potion", 5, 160)
# Anna moves to room 4 later: her room-1 listing is previously quoted
scan(None, "2026-11-15T12:00:00-06:00", "Anna", 4, seller_id=111)

cols = [r[1] for r in db.execute("PRAGMA table_info(current_offers)")]
check("current_offers ends with the new columns", cols[-len(NEW):], NEW)
check("previous_offers ends with the new columns", [r[1] for r in db.execute("PRAGMA table_info(previous_offers)")][-len(NEW):], NEW)
check("listing_log ends with the new columns", [r[1] for r in db.execute("PRAGMA table_info(listing_log)")][-len(NEW):], NEW)
row = db.execute(f"SELECT {', '.join(NEW)} FROM current_offers WHERE listing_id = ?", (lp,)).fetchone()
check("the potion: listed 100, time-limited, server, Ben's id", row,
      (100, None, None, "2026-12-01T00:00:00", None, None, None, "server", 222))
row = db.execute(f"SELECT {', '.join(NEW)} FROM current_offers WHERE listing_id = ?", (lpet,)).fetchone()
check("the pet: its name and level", row, (1, "00000000feed0001", None, None, None, "Mittens", 12, "server", 222))
check("a screen-read offer: every new column NULL",
      db.execute(f"SELECT {', '.join(NEW)} FROM current_offers WHERE listing_id = ?", (ls,)).fetchone(), (None,) * len(NEW))
check("previously quoted: Anna's gloves with their serial and upgrades",
      db.execute("SELECT serial, upgrades, tag, source, seller_id FROM previous_offers WHERE listing_id = ?", (la,)).fetchone(),
      ("00000000abcdef01", 2, "Anna", "server", 111))
check("listing_log: the gloves read twice, both with the serial",
      db.execute("SELECT COUNT(*) FROM listing_log WHERE serial = '00000000abcdef01'").fetchone()[0], 2)

db.row_factory = sqlite3.Row
q = {r["listing_id"]: r for r in review_server.quotes_list(db)}
check("/api/quotes: the new fields", {k: q[lb][k] for k in NEW},
      {"listed_quantity": 1, "serial": "00000000abcdef01", "upgrades": 2, "expires_at": None, "tag": "Anna",
       "pet_name": None, "pet_level": None, "source": "server", "seller_id": 222})
pq = {r["listing_id"]: r for r in review_server.quotes_list(db, previous=True)}
check("/api/quotes?set=previous: the new fields", (pq[la]["serial"], pq[la]["source"]), ("00000000abcdef01", "server"))

# a sale of 60 potions seen in Ben's shop (sales.py writes these; made by hand here): the fields come from its listing
db.execute("INSERT INTO sales (kind, quantity, quantity_assumed, unit_price, bundle_size, mesos, seller, channel, room, "
           "item_name, item_id, seen_at, scan_id, listing_id) VALUES ('partial_on_first_sight', 60, 0, 150, 1, 9000, 'Ben', "
           "1, 2, 'Orange Potion', 2000001, '2026-11-15T11:01:00-06:00', ?, ?)", (b, lp))
sale = review_server.sales_list(db)[0]
check("/api/sales: listed quantity, expiry and source from the sold listing",
      (sale["kind"], sale["quantity"], sale["quantity_assumed"], sale["listed_quantity"], sale["expires_at"], sale["source"]),
      ("partial_on_first_sight", 60, 0, 100, "2026-12-01T00:00:00", "server"))

# the tabs' lists as served (made ahead, gzipped, row by row): the same rows as the lists
import gzip  # noqa: E402
for key, want in (("sales", review_server.sales_list(db)), ("quotes", review_server.quotes_list(db)),
                  ("previous", review_server.quotes_list(db, previous=True))):
    whole, head = (json.loads(gzip.decompress(x)) for x in review_server.list_gz(db, key))
    check(f"/api/{key}: the gzipped list is the list", [dict(zip(whole["cols"], v)) for v in whole["rows"]],
          json.loads(json.dumps(want)))
    check(f"/api/{key}?head=1: its total", (head["total"], head["head"]), (len(want), True))


# the head is exactly what the page shows first from the whole list (market.html's sort and "Cheapest per item")
import functools  # noqa: E402
import random  # noqa: E402


def page_sort(rows, k, d):   # market.html filtered()'s sort: blanks last; times as times; ties cheapest each; stable
    def cmp(a, b):
        x, y = a[k], b[k]
        if x is None or y is None:
            return 0 if x is None and y is None else 1 if x is None else -1
        c = (review_server._ms(x) - review_server._ms(y)) if k in ("seen_at", "last_checked") else (x > y) - (x < y)
        pa, pb = a["price_each"] or 0, b["price_each"] or 0   # (JS: null - 5 is -5)
        return c * d or (pa > pb) - (pa < pb)
    return sorted(rows, key=functools.cmp_to_key(cmp))


def page_cheapest(rows):   # market.html filtered(): the lowest each per item, the first checked most recently
    lo, pick = {}, {}
    for r in rows:
        lo[r["item_name"]] = min(lo.get(r["item_name"], math.inf), r["price_each"])
    for r in rows:
        p = pick.get(r["item_name"])
        if r["price_each"] == lo[r["item_name"]] and (p is None or review_server._ms(r["last_checked"]) > review_server._ms(p["last_checked"])):
            pick[r["item_name"]] = r
        elif r["price_each"] == lo[r["item_name"]]:
            pick.setdefault(r["item_name"], r)
    return list(pick.values())


import math  # noqa: E402
rng = random.Random(7)
times = [f"2026-11-{d:02d}T{h:02d}:00:00-06:00" for d in (21, 22) for h in (1, 5, 9)]
fake = [{"item_name": f"item {rng.randrange(40)}", "category": rng.choice(["Use", "Etc", None]),
         "unit_price": rng.choice([10, 20, 50, 100, 100, 200, None]), "bundle_size": 1, "seen_at": rng.choice(times + [None]),
         "last_checked": rng.choice(times)} for _ in range(1500)]
for r in fake:
    r["price_each"] = r["unit_price"] and r["unit_price"] / rng.choice([1, 2])
cols = list(fake[0])
for key in ("sales", "quotes"):
    hd = review_server._Head(key)
    for i, r in enumerate(fake, 1):
        hd.add(i, r, [r[c] for c in cols])
    got = json.loads(hd.json(cols, len(fake)))
    rows = [dict(zip(got["cols"], v)) for v in got["rows"]]
    if key == "sales":
        for k in review_server.HEAD_SORTS:
            first = page_sort(fake, k, -1)[:review_server.HEAD_ROWS]
            check(f"head: the first {review_server.HEAD_ROWS} by {k}, high to low, as from the whole list",
                  page_sort(rows, k, -1)[:review_server.HEAD_ROWS], first)
    else:
        priced = [r for r in fake if r["price_each"] is not None]
        unpriced = {r["item_name"] for r in fake if r["price_each"] is None}
        want = [r for r in page_cheapest(priced) if r["item_name"] not in unpriced]
        n = {}
        for r in fake:
            n[r["item_name"]] = n.get(r["item_name"], 0) + 1
        check("head: each item's cheapest, as the page picks it, in its order, with the item's offers",
              [{k: v for k, v in r.items()} for r in rows], [dict(r, n_offers=n[r["item_name"]]) for r in want])

d = review_server.scan_detail(db, b)
check("/api/scan: the scan's source and seller id", (d["source"], d["seller_id"]), ("server", 222))
by = {x["position"]: x for x in d["listings"]}
check("/api/scan: the gloves' upgrades, game slots and stats", (by[0]["upgrades"], by[0]["upgrade_slots"], by[0]["stats"]),
      (2, 5, GLOVES))
h = by[0]["serial_history"]
check("/api/scan: the gloves were seen before in Anna's shop", [(x["scan_id"], x["seller"], x["room"], x["price"], x["sold"]) for x in h],
      [(a, "Anna", 1, 50000, 0)])
check("/api/scan: the pet's copy seen nowhere else", by[7]["serial_history"], [])
check("/api/scan: no serial, no history", "serial_history" in by[1], False)
check("/api/scan from Anna's side: the copy seen later at Ben's",
      [(x["seller"], x["scanned_at"]) for x in review_server.scan_detail(db, a)["listings"][0]["serial_history"]],
      [("Ben", "2026-11-15T11:01:00-06:00")])
check("many scans at once (the Shops tab): no history", "serial_history" in review_server.scan_detail(db, b, {}, history=False)["listings"][0], False)
check("rooms: the server's shop count beside the signs found",
      [(r["room"], r["shops_found"], r["server_shop_count"]) for r in review_server.rooms(db, 1)], [(1, 1, 3), (2, 1, 3), (3, 1, 3)])

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
