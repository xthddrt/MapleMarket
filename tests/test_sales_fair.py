"""The sales-only fair (research/lean/sales_fair.py; owner, 2026-12-06): runs that each read only the new sales end where
one run over all of them ends; a shop read again replaces its slot's sale; an equipment group in the buyer's table has
its sales and its copies' listings (the cheapest unsold copy caps the bid until it is seen sold; under 10 sales the
cheapest other ask is the price to sell at), and equip_feed.price prices from it. Made-up sales in a temp folder; ends with "FAILURES: n".

    python tests/test_sales_fair.py
"""
import json
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "lean"))
sys.path.insert(0, ROOT)
import equip_feed as EF  # noqa: E402
import sales_fair as SF  # noqa: E402

TMP = tempfile.mkdtemp()
STATS = json.dumps({"STR": {"value": 3}, "Remaining Enhancements": {"value": 5}})


def make_db(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.executescript("""
    CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, is_cash INTEGER, max_stack TEXT, nx_period_days INTEGER,
        untradeable INTEGER, one_of_a_kind INTEGER, info TEXT);
    INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (4000000, 'Ore', 'Etc', 0, '100'),
        (1002000, 'Cap', 'Equip', 0, '1');
    CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, machine TEXT, channel INTEGER, room INTEGER, seller TEXT,
        seller_id INTEGER, shop_id INTEGER);
    CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, position INTEGER, item_id INTEGER, price INTEGER,
        quantity INTEGER, listed_quantity INTEGER, sold INTEGER, serial TEXT, stats TEXT, expires_at TEXT, bundle_size INTEGER);
    CREATE TABLE sales (id INTEGER PRIMARY KEY, scan_id INTEGER, listing_id INTEGER, item_id INTEGER, unit_price REAL,
        bundle_size INTEGER, quantity INTEGER, quantity_assumed INTEGER, seen_at TEXT, sold_after TEXT, kind TEXT,
        channel INTEGER, room INTEGER);
    """)
    return db


def sale(db, i, item, price, seller="s", shop=None, pos=0, stats=None, serial=None):
    t = f"2026-12-01T{i // 60:02d}:{i % 60:02d}:00"
    sid = db.execute("INSERT INTO scans (scanned_at, machine, channel, room, seller, seller_id, shop_id) VALUES (?,?,?,?,?,?,?)",
                     (t, "pc", 1, 2, seller, 7 if shop else None, shop)).lastrowid
    lid = db.execute("INSERT INTO listings (scan_id, position, item_id, price, quantity, listed_quantity, sold, serial, stats) "
                     "VALUES (?,?,?,?,0,1,1,?,?)", (sid, pos, item, price, serial, stats)).lastrowid
    db.execute("INSERT INTO sales (scan_id, listing_id, item_id, unit_price, bundle_size, quantity, seen_at, kind, channel, room) "
               "VALUES (?,?,?,?,1,1,?,'sold_on_first_sight',1,2)", (sid, lid, item, price, t))


def listing(db, i, item, price, seller, stats, serial):
    """A copy read unsold in a shop at minute i."""
    sid = db.execute("INSERT INTO scans (scanned_at, machine, channel, room, seller) VALUES (?,?,?,?,?)",
                     (f"2026-12-01T{i // 60:02d}:{i % 60:02d}:00", "pc", 1, 2, seller)).lastrowid
    db.execute("INSERT INTO listings (scan_id, position, item_id, price, quantity, listed_quantity, sold, serial, stats) "
               "VALUES (?,0,?,?,1,1,0,?,?)", (sid, item, price, serial, stats))


def table(out):
    return {r["key"]: (r["fair"], r["sales"], r["sigma_pct"]) for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}


checks = []
db = make_db(os.path.join(TMP, "c.db"))
prices = [100, 104, 98, 120, 101, 99, 97, 103, 150, 100, 102, 96, 105, 101, 100]
for i, p in enumerate(prices):
    sale(db, i, 4000000, p, seller=f"x{i}")
    sale(db, i, 1002000, 50000 + 1000 * (i % 4), seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
st1, st2 = SF.open_state(os.path.join(TMP, "a")), SF.open_state(os.path.join(TMP, "b"))
SF.run(db, st1, os.path.join(TMP, "oa"), log=lambda m: None)
for upto in (5, 11, 22, None):   # (four runs, each only the sales since the last)
    SF.run(db, st2, os.path.join(TMP, "ob"), log=lambda m: None, upto=upto)
checks.append(("runs on the new sales only end where one run over all ends", table(os.path.join(TMP, "ob")),
               table(os.path.join(TMP, "oa"))))
checks.append(("...Ore's fair: the weighted median of its sales", table(os.path.join(TMP, "oa"))["4000000"][:2], (101, 15)))
eqt = json.load(open(os.path.join(TMP, "oa", "equip_deviation_web", "equip_feed.json")))
g = eqt["items"]["1002000"][EF.copy_key(STATS)]
checks.append(("an equipment group: its last 20 sales, no asks", (len(g["s"]), g["a"], g["w"]), (15, [], [])))
checks.append(("...the buyer prices a copy from it", EF.price(g, "someone", "ffff", now_ms=g["s"][-1][3]) is not None, True))
hist = [json.loads(x) for x in open(os.path.join(TMP, "ob", "fair_web", "hist", "4000000.jsonl"))]
checks.append(("the Fair tab's history: a line a run, every sale once", ([h["r"] for h in hist], sum(len(h["s"]) for h in hist)),
               ([1, 2, 3, 4], 15)))
# a shop read twice: the later read's sale replaces the earlier one of the same slot
db2 = make_db(os.path.join(TMP, "d.db"))
for i in range(5):
    sale(db2, i, 4000000, 100, seller=f"x{i}")
sale(db2, 10, 4000000, 300, seller="z", shop=9, pos=2)
st3 = SF.open_state(os.path.join(TMP, "c"))
SF.run(db2, st3, os.path.join(TMP, "oc"), log=lambda m: None)
sale(db2, 20, 4000000, 300, seller="z", shop=9, pos=2)
SF.run(db2, st3, os.path.join(TMP, "oc"), log=lambda m: None)
checks.append(("a shop read again: its slot's sale counted once", table(os.path.join(TMP, "oc"))["4000000"][1], 6))

# equipment on the Fair tab: a scrolled copy's sale counts as the normal copy's price (its group's fair taken out)
db3 = make_db(os.path.join(TMP, "e.db"))
GOOD = json.dumps({"STR": {"value": 9}, "Remaining Enhancements": {"value": 0}})
for i in range(8):
    sale(db3, i, 1002000, 1000, seller=f"n{i}", stats=STATS, serial=f"{i:016x}")
for i in range(8, 16):
    sale(db3, i, 1002000, 50000, seller=f"g{i}", stats=GOOD, serial=f"{i:016x}")
SF.run(db3, SF.open_state(os.path.join(TMP, "e")), os.path.join(TMP, "oe"), log=lambda m: None)
checks.append(("an equipment item's fair: its normal copy's, scrolled copies' sales adjusted to it (the first 3 left out)",
               table(os.path.join(TMP, "oe"))["1002000"][:2], (1000, 13)))

# the buyer's table: a group's listings. The cheapest copy unsold caps the bid and, under 10 sales, is the price to sell
# at; our own store's copy is an offer to match but no cap; a copy seen sold leaves
db4 = make_db(os.path.join(TMP, "f.db"))
OURS = sorted(SF.trade_items.OUR_SELLERS)[0]
for i in range(5):
    sale(db4, i, 1002000, 500_000, seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
for i, (price, seller) in enumerate(((450_000, "dear"), (200_000, "cheap"), (300_000, OURS))):
    listing(db4, 10 + i, 1002000, price, seller, STATS, f"{0xa0 + i:016x}")
listing(db4, 13, 1002000, 100_000, "other", GOOD, f"{0xb0:016x}")   # (another group's copy: not this one's)
st4, o4 = SF.open_state(os.path.join(TMP, "f")), os.path.join(TMP, "of")
group = lambda: json.load(open(os.path.join(o4, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]   # noqa: E731
SF.run(db4, st4, o4, log=lambda m: None)
g = group()
now = SF.meta(st4, "ask_now")
p = EF.price(g, "x", None, now_ms=now)
checks.append(("a group's unsold copies: each seller's cheapest, ours left out; its live asks: ours too",
               ([w[1] for w in g["w"]], [a[1] for a in g["a"]]), (["cheap", "dear"], ["cheap", OURS, "dear"])))
checks.append(("...the cheapest unsold copy caps the bid", (p["raw"]["stood"], p["bid"] < 200_000 * p["chance"]), (200_000, True)))
checks.append(("...under 10 sales the price to sell at is the cheapest other ask", round(p["sell"]), round(200_000 * p["demand"])))
SF.tabs(db4, st4, o4, log=lambda m: None)
q = json.load(open(os.path.join(o4, "equip_deviation_web", "quotes.json")))
row = next(dict(zip(q["cols"], r)) for r in q["rows"] if r[q["cols"].index("seller")] == "dear")
checks.append(("...the Equipment tab's row of another copy shows both", (row["c1"], row["w"]), (200_000, 200_000)))
sale(db4, 20, 1002000, 200_000, seller="cheap", stats=STATS, serial=f"{0xa1:016x}")
SF.run(db4, st4, o4, log=lambda m: None)
checks.append(("...seen sold, it leaves: the next unsold copy is the cap", [w[:2] for w in group()["w"]], [[450_000, "dear"]]))
for i in range(30, 36):   # (10+ sales: the fair alone to sell at)
    sale(db4, i, 1002000, 500_000, seller=f"z{i}", stats=STATS, serial=f"{i:016x}")
SF.run(db4, st4, o4, log=lambda m: None)
p = EF.price(group(), "x", None, now_ms=now)
checks.append(("...10 sales: our list fair, whatever is asked", p["sell"] == p["fair"] and p["raw"]["c1"] == 300_000, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
