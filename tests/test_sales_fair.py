"""The server's fair (research/lean/sales_fair.py; the one formula, fair_formula.py, since 2026-12-07): runs that each read
only the new sales and scans end where one run over all of them ends; a shop read again replaces its slot's sale; the
quotes (a shop session's first scan, our own stores' as anyone's) pull the fair by the formula; an earlier model's state is
never read on; an equipment group in the buyer's table has
its sales and its copies' listings (the cheapest unsold copy until it is seen sold, for the store's price-down, never
the bid since 2026-12-09, nor the price to sell at since 2026-12-14: OWNER_DECISIONS 219), and equip_feed.price prices
from it (its bid: pricing.bid on its list fair and its chance). Made-up sales in a temp folder; ends with "FAILURES: n".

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
import fair_formula as F  # noqa: E402
import equip_feed as EF  # noqa: E402
import pricing as P  # noqa: E402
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
        seller_id INTEGER, shop_id INTEGER, session_id INTEGER, source TEXT);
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


def listing(db, i, item, price, seller, stats, serial, shop=None):
    """A copy read unsold in a shop at minute i (shop: the shop's id, one opening; none: a scan without one, a shop of its own)."""
    sid = db.execute("INSERT INTO scans (scanned_at, machine, channel, room, seller, seller_id, shop_id) VALUES (?,?,?,?,?,?,?)",
                     (f"2026-12-01T{i // 60:02d}:{i % 60:02d}:00", "pc", 1, 2, seller, 7 if shop else None, shop)).lastrowid
    db.execute("INSERT INTO listings (scan_id, position, item_id, price, quantity, listed_quantity, sold, serial, stats) "
               "VALUES (?,0,?,?,1,1,0,?,?)", (sid, item, price, serial, stats))


def table(out):
    return {r["key"]: (r["fair"], r["sales"], r["sigma_pct"]) for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}


def formula(out):
    """The table's formula numbers, the fair aside: the fair a run writes is smoothed from the one the run before wrote
    (OWNER_DECISIONS 290; tests/test_fair_smoothing.py), so many runs and one run end at the same numbers, not the same fair."""
    return {r["key"]: (r["s_med"], r["s_n"], r["q_med"], r["q_n"], r["sales"], r["sigma_pct"])
            for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}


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
checks.append(("runs on the new sales only end where one run over all ends (the formula's numbers)", formula(os.path.join(TMP, "ob")),
               formula(os.path.join(TMP, "oa"))))
# a run from the first sale reads them in time order (OWNER_DECISIONS 255: our ledger's sales put in late, new ids at
# their own old times): the same sales put in last-first make the same table
dbt = make_db(os.path.join(TMP, "t.db"))
for i, p in reversed(list(enumerate(prices))):
    sale(dbt, i, 1002000, 50000 + 1000 * (i % 4), seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
    sale(dbt, i, 4000000, p, seller=f"x{i}")
SF.run(dbt, SF.open_state(os.path.join(TMP, "t")), os.path.join(TMP, "ot"), log=lambda m: None)
checks.append(("a run from the first sale: in time order, whatever their ids", table(os.path.join(TMP, "ot")),
               table(os.path.join(TMP, "oa"))))
checks.append(("...Ore's fair: the weighted median of its sales", table(os.path.join(TMP, "oa"))["4000000"][:2], (101, 15)))
eqt = json.load(open(os.path.join(TMP, "oa", "equip_deviation_web", "equip_feed.json")))
g = eqt["items"]["1002000"][EF.copy_key(STATS)]
checks.append(("an equipment group: its last 20 sales, no asks", (len(g["s"]), g["a"], g["w"]), (15, [], [])))
checks.append(("...the buyer prices a copy from it", EF.price(g, "someone", "ffff", now_ms=g["s"][-1][3]) is not None, True))
# a group of 1 sale is in the table too (owner, 2026-12-10: "the 3 limit is just to buy it"): a copy we hold is priced
# from it (equip_feed.price_held), and since OWNER_DECISIONS 302 the buyer too (at 1/3 of the bid: here none, 70,000
# can't bring 80,000), IDENT_MIN (3) only for the whole bid
db1 = make_db(os.path.join(TMP, "one.db"))
sale(db1, 0, 1002000, 70000, seller="z0", stats=STATS, serial="00000000000000aa")
SF.run(db1, SF.open_state(os.path.join(TMP, "one")), os.path.join(TMP, "o1"), log=lambda m: None)
g1 = json.load(open(os.path.join(TMP, "o1", "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]
p1 = EF.price(g1, None, "bb", now_ms=g1["s"][-1][3])
checks.append(("a group of 1 sale: in the table; priced for a copy we hold, and for the buyer (OWNER_DECISIONS 302); not by its own seller's",
               (len(g1["s"]), round(EF.price_held({EF.copy_key(STATS): g1}, EF.copy_key(STATS), None, "bb",
                                                  now_ms=g1["s"][-1][3])["fair_formula"]),
                p1 and (p1["n"], round(p1["fair_formula"])), EF.price(g1, "z0", "bb", now_ms=g1["s"][-1][3])), (1, 70000, (1, 70000), None)))
hist = [json.loads(x) for x in open(os.path.join(TMP, "ob", "fair_web", "hist", "4000000.jsonl"))]
checks.append(("the Fair tab's history: a line a run, every sale once", ([h["r"] for h in hist], sum(len(h["s"]) for h in hist)),
               ([1, 2, 3, 4], 15)))
# the server works reads' sales out again (central_server.record_sales: deleted, added anew, new ids; 2026-12-09 the
# sales since Dec 5 moved up 85,639 ids): the next run reads only the new sales, never the old ones again
dbr = make_db(os.path.join(TMP, "r.db"))
for i in range(6):
    sale(dbr, i, 4000000, 100, seller=f"r{i}")
str_ = SF.open_state(os.path.join(TMP, "r"))
SF.run(dbr, str_, os.path.join(TMP, "or"), log=lambda m: None)
cols = "scan_id, listing_id, item_id, unit_price, bundle_size, quantity, seen_at, kind, channel, room"
old = dbr.execute(f"SELECT {cols} FROM sales WHERE id > 2 ORDER BY id").fetchall()
dbr.execute("DELETE FROM sales WHERE id > 2")
dbr.execute(f"INSERT INTO sales (id, {cols}) VALUES (1000, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", old[0])
dbr.executemany(f"INSERT INTO sales ({cols}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", old[1:])
sale(dbr, 30, 4000000, 100, seller="new1")
sale(dbr, 31, 4000000, 100, seller="new2")
said = []
r = SF.run(dbr, str_, os.path.join(TMP, "or"), log=said.append)
checks.append(("sales numbered again: only the 2 new ones read, the 6 before not again",
               (r["sales"], SF.meta(str_, "last_sale"), any("numbered again" in m for m in said)), (2, 1005, True)))
dbr.execute("DELETE FROM sales WHERE id = 1005")   # (the last one read gone: the newest of the reads up to its own)
dbr.execute(f"INSERT INTO sales ({cols}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            dbr.execute(f"SELECT {cols} FROM sales WHERE id = 1004").fetchone())
dbr.execute("DELETE FROM sales WHERE id = 1004")
sale(dbr, 32, 4000000, 100, seller="new3")
r = SF.run(dbr, str_, os.path.join(TMP, "or"), log=lambda m: None)
checks.append(("...the last one read gone: the reads up to its own count as read, the new one read", r["sales"], 1))
r = SF.run(dbr, str_, os.path.join(TMP, "or"), log=lambda m: None)
checks.append(("...nothing new: nothing read", r["sales"], 0))
# NX ids of one item (one name, category and period: White Label Ring 1112100 / 1112222): one fair from all their sales
# (the 2 newest at 900 outweigh the 6 older at 100 at half 2, 2026-12-14); another period (Megaphone 90 / 30 days) stays apart
dbn = make_db(os.path.join(TMP, "same.db"))
dbn.execute("INSERT INTO game_items (item_id, name, category, is_cash, max_stack, nx_period_days) VALUES "
            "(1112222, 'Ring', 'Equip', 1, '1', NULL), (1112100, 'Ring', 'Equip', 1, '1', NULL), "
            "(5070000, 'Mega', 'Cash', 1, '1', 90), (5070020, 'Mega', 'Cash', 1, '1', 30)")
for i in range(6):
    sale(dbn, i, 1112222, 100, seller=f"n{i}")
    sale(dbn, 10 + i, 5070000, 100, seller=f"m{i}")
for i in range(2):
    sale(dbn, 20 + i, 1112100, 900, seller=f"o{i}")
    sale(dbn, 30 + i, 5070020, 900, seller=f"p{i}")
SF.run(dbn, SF.open_state(os.path.join(TMP, "same")), os.path.join(TMP, "osame"), log=lambda m: None)
tn = table(os.path.join(TMP, "osame"))
checks.append(("NX ids of one item: one fair from both ids' 8 sales, on both", (tn["1112100"] == tn["1112222"], tn["1112222"][:2]),
               (True, (900, 8))))
checks.append(("...another period stays apart", (tn["5070000"][:2], tn["5070020"][1]), ((100, 6), 2)))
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
checks.append(("an equipment item's fair: its normal copy's, scrolled copies' sales adjusted to it (the first 3 left out: equip_feed.IDENT_MIN, 3 again since 2026-12-14)",
               table(os.path.join(TMP, "oe"))["1002000"][:2], (1000, 13)))

# the buyer's table: a group's listings. The cheapest copy unsold is kept for the store's price-down: it caps neither the
# bid nor (since 2026-12-14, OWNER_DECISIONS 219: under 10 sales it did) the price to sell at; our own store's copy
# counts as anyone's (OWNER_DECISIONS 251); a copy seen sold leaves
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
checks.append(("...its sales N and its quote side for the formula: the three sellers' first-scan asks, ours one",
               (round(g["ns"]), g["q"], round(g["nq"])), (5, 300_000, 3)))
checks.append(("a group's unsold copies: each seller's cheapest, ours too; its live asks the same",
               ([w[1] for w in g["w"]], [a[1] for a in g["a"]]), (["cheap", OURS, "dear"], ["cheap", OURS, "dear"])))
checks.append(("...the cheapest unsold copy is kept, and doesn't cap the bid: pricing.bid on the list fair and the chance, "
               "no S-curve (here 0.80 x 275,229 x chance, under what leaves 80,000 at our store's 274,999: the chance's bar 400,000 since 2026-12-16)",
               (p["stood"], abs(p["bid"] - P.bid("Equipment", p["sell"], p["chance"])) < 1e-6, round(p["bid"]),
                p["bid"] < 0.97 * 274_999 - 80_000), (200_000, True, round(0.80 * p["sell"] * p["chance"]), True)))
checks.append(("...the price to sell at is the list fair, here the fair Q / 1.09 (275,229), the lower of the two medians "
               "(owner, 2026-12-10 and 12-14); the blend beside it (THE fair) over it; the cheapest other ask is over it",
               (round(p["sell"]), round(p["fair"]), p["blend"] > p["fair"], p["c1"]), (275_229, 275_229, True, 200_000)))
SF.tabs(db4, st4, o4, log=lambda m: None)
q = json.load(open(os.path.join(o4, "equip_deviation_web", "quotes.json")))
row = next(dict(zip(q["cols"], r)) for r in q["rows"] if r[q["cols"].index("seller")] == "dear")
checks.append(("...the Equipment tab's row of another copy shows both", (row["c1"], row["w"]), (200_000, 200_000)))
sale(db4, 20, 1002000, 200_000, seller="cheap", stats=STATS, serial=f"{0xa1:016x}")
SF.run(db4, st4, o4, log=lambda m: None)
checks.append(("...seen sold, it leaves: the next unsold copy is the one kept", [w[:2] for w in group()["w"]], [[300_000, OURS], [450_000, "dear"]]))
for i in range(30, 36):   # (10+ sales: the fair alone to sell at, as under 10 since 2026-12-14)
    sale(db4, i, 1002000, 500_000, seller=f"z{i}", stats=STATS, serial=f"{i:016x}")
SF.run(db4, st4, o4, log=lambda m: None)
p = EF.price(group(), "x", None, now_ms=now)
checks.append(("...10 sales: our list fair, whatever is asked", p["sell"] == p["fair"] and p["c1"] == 300_000, True))

# the credible low of a copy (owner, 2026-12-10: the fair the lower of the formula's and it): the other copies
# of the last 24 h over the bargain line (0.75 x the formula's fair x chance: pricing.bargain), the cheapest with another
# within 15% over it; a bargain left out, ours in (the twin worlds at the end)
dbc = make_db(os.path.join(TMP, "cl.db"))
for i in range(5):
    sale(dbc, i, 1002000, 500_000, seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
for i, (price, seller) in enumerate(((20_000, "bargain"), (440_000, "b1"), (520_000, "b3"))):
    listing(dbc, 10 + i, 1002000, price, seller, STATS, f"{0xc0 + i:016x}")
stc, oc6 = SF.open_state(os.path.join(TMP, "cl")), os.path.join(TMP, "ocl")
grp6 = lambda: json.load(open(os.path.join(oc6, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]   # noqa: E731
SF.run(dbc, stc, oc6, log=lambda m: None)
checks.append(("a copy's credible low: none while no two other copies over the bargain line are within 15%",
               grp6().get("cl"), None))
listing(dbc, 20, 1002000, 470_000, "b2", STATS, f"{0xd0:016x}")
SF.run(dbc, stc, oc6, log=lambda m: None)
g6 = grp6()
p6, f6 = EF.price(g6, "x", None, now_ms=SF.meta(stc, "ask_now")), EF.price(dict(g6, cl=None), "x", None, now_ms=SF.meta(stc, "ask_now"))
checks.append(("...440,000 with 470,000 within 15%: the credible low; it and the cheapest copy over the formula's fair "
               "(431,193): the list fair the blend, under the credible low (OWNER_DECISIONS 207); the bid never over the "
               "formula's fair (OWNER_DECISIONS 220): the lower of 0.80 x 431,193 x chance and what leaves 80,000, the bid "
               "without the credible low",
               (g6.get("cl"), round(f6["fair"]), round(p6["fair"]), p6["fair_formula"] == f6["fair"],
                abs(p6["bid"] - P.bid("Equipment", p6["fair_formula"], p6["chance"])) < 1e-6, p6["bid"] == f6["bid"]),
               (440_000, 431_193, 440_000, True, True, True)))
checks.append(("...the price to sell at is that list fair with under 10 sales too: the copy listed at 435,000, the cheapest "
               "over the bargain line, no longer lowers it (OWNER_DECISIONS 219)",
               (p6["n"], round(p6["sell"]), p6["sell"] == p6["fair"]), (5, 440_000, True)))

# a copy one of our buy orders was sent for, bought or not, is no offer (owner, 2026-12-15): gone from the live asks
# and the unsold copies though no scraper read its shop again, until one reads it listed again; ops.db beside the
# database (central_server's)
os.makedirs(os.path.join(TMP, "bo"))
dbb = make_db(os.path.join(TMP, "bo", "m.db"))
for i in range(3):
    sale(dbb, i, 1002000, 500_000, seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
listing(dbb, 10, 1002000, 300_000, "cheap", STATS, f"{0xb1:016x}")
listing(dbb, 11, 1002000, 450_000, "dear", STATS, f"{0xb2:016x}")
listing(dbb, 12, 1002000, 480_000, "other", STATS, f"{0xb3:016x}")
opsb = sqlite3.connect(os.path.join(TMP, "bo", "ops.db"))
opsb.execute("CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, created_at TEXT, item_id INTEGER, serial TEXT, price INTEGER, result TEXT)")
opsb.executemany("INSERT INTO buy_orders (created_at, item_id, serial, price, result) VALUES (?, 1002000, ?, ?, ?)",
                 [("2026-12-01T00:10:20Z", f"{0xb1:016x}", 300_000, "bought 1 at 300000"),
                  ("2026-12-01T00:11:20Z", f"{0xb2:016x}", 450_000, "not bought: sold before the click")])
opsb.commit()
opsb.close()
stb, ob = SF.open_state(os.path.join(TMP, "bo", "st")), os.path.join(TMP, "bo", "o")
gb = lambda: json.load(open(os.path.join(ob, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]   # noqa: E731
SF.run(dbb, stb, ob, log=lambda m: None)
checks.append(("a copy a buy order was sent for, bought or not: no live ask, no unsold copy; one with no order stays",
               ([a[1] for a in gb()["a"]], [w[1] for w in gb()["w"]]), (["other"], ["other"])))
checks.append(("...nor a quote of the fair (owner, 2026-12-15: \"is it a bug fix it if it is\"): the one other offer is the "
               "quote side, its N one quote's", (gb()["q"], gb()["nq"]), (480_000, 1.0)))
listing(dbb, 20, 1002000, 450_000, "dear", STATS, f"{0xb2:016x}")
SF.run(dbb, stb, ob, log=lambda m: None)
checks.append(("...read listed again after its order: an offer again", [a[1] for a in gb()["a"]], ["dear", "other"]))
checks.append(("...and a quote again (two now)", round(gb()["nq"], 1), 2.0))
# an order made after the run that read its offer: out at the next run; its group's only quote: no quote side again;
# the same copy's earlier ask at another price stays
listing(dbb, 30, 1002001, 90_000, "mid", STATS, f"{0xc1:016x}")
listing(dbb, 31, 1002001, 8_888, "low", STATS, f"{0xc1:016x}")
listing(dbb, 32, 1002002, 7_000, "low", STATS, f"{0xc2:016x}")
for i, item in ((33, 1002001), (34, 1002002)):
    sale(dbb, i, item, 9_000, seller=f"z{i}", stats=STATS, serial=f"{i:016x}")
dbb.executemany("INSERT OR IGNORE INTO game_items (item_id, name, category, is_cash) VALUES (?, ?, 'Equip', 0)", [(1002001, "B"), (1002002, "C")])
SF.run(dbb, stb, ob, log=lambda m: None)
gi_ = lambda item: json.load(open(os.path.join(ob, "equip_deviation_web", "equip_feed.json")))["items"][str(item)][EF.copy_key(STATS)]   # noqa: E731
had = (gi_(1002001)["q"], gi_(1002002)["q"])
opsb = sqlite3.connect(os.path.join(TMP, "bo", "ops.db"))
opsb.executemany("INSERT INTO buy_orders (created_at, item_id, serial, price, result) VALUES (?, ?, ?, ?, 'bought')",
                 [("2026-12-01T00:31:20Z", 1002001, f"{0xc1:016x}", 8_888), ("2026-12-01T00:32:20Z", 1002002, f"{0xc2:016x}", 7_000)])
opsb.commit()
opsb.close()
r_own = SF.run(dbb, stb, ob, log=lambda m: None)
checks.append(("an order made after the run that read its offer: its quote out at the next run, the same copy's earlier ask at "
               "90,000 stays; the only quote gone: no quote side", (had, r_own["own"], gi_(1002001)["q"], round(gi_(1002001)["nq"], 2), gi_(1002002).get("q")),
               ((8_888, 7_000), 2, 90_000, 1.0, None)))
checks.append(("...a run with nothing new takes nothing out twice", SF.run(dbb, stb, ob, log=lambda m: None)["own"], 0))

# the quote side: the unsold listings of a shop's first read, our own store's too (a later read of the same shop
# left out); the fair the blend of the sales median and Q / premium (owner, 2026-12-14: every kind), s_w its weight
db5 = make_db(os.path.join(TMP, "g.db"))
for i in range(4):
    sale(db5, i, 4000000, 100, seller=f"x{i}")
for i, (price, seller, shop) in enumerate(((150, "q1", 1), (150, "q2", 2), (999, "q1", 1), (150, "q3", 3), (5, OURS, 4))):
    listing(db5, 10 + i, 4000000, price, seller, None, None, shop=shop)
st5, o5 = SF.open_state(os.path.join(TMP, "g")), os.path.join(TMP, "og")
r5 = SF.run(db5, st5, o5, log=lambda m: None)
row = next(r for r in json.load(open(os.path.join(o5, "fair_web", "items.json")))["items"] if r["key"] == "4000000")
w5 = 4 / (4 + F.Q_SAY * 4)
want = 100 ** w5 * (150 / F.PREMIUM["stackable"]) ** (1 - w5)
checks.append(("quotes: a shop's first read only, ours one of them (OWNER_DECISIONS 251)", (r5["quotes"], row["q_med"], round(row["q_n"]), round(row["s_n"])),
               (4, 150, 4, 4)))
checks.append(("...the fair: the blend of S and Q / premium", (abs(row["fair"] / want - 1) < 1e-3, abs(row["s_w"] - w5) < 2e-3),
               (True, True)))
checks.append(("...the chance's N (pricing.chance, every kind: OWNER_DECISIONS 224, 226): 4 sales + 4 quotes / 20, as of the "
               "newest sale and quote (never under the table's N as of now)",
               (abs(row["chance_n"] - 4.20) < 5e-3, row["chance_n"] >= row["s_n"] + F.Q_SAY * row["q_n"] - 1e-4),
               (True, True)))
# a state kept while our own points counted twice (2026-12-24 07:37 CST on; OWNER_DECISIONS 318, taken back by 319: our quote
# marked by a 4th field and twice in N, the median by it): the next run counts it once again
nums5 = lambda: {x: next(r for r in json.load(open(os.path.join(o5, "fair_web", "items.json")))["items"] if r["key"] == "4000000")[x]   # noqa: E731
                 for x in ("s_med", "s_n", "q_med", "q_n", "s_w", "chance_n")}
pts5, qn5, qt5 = st5.execute("SELECT pts, n, nt FROM quote WHERE key = '4000000'").fetchone()
once5, pts5 = nums5(), json.loads(pts5)
st5.execute("UPDATE quote SET pts = ?, q = ?, n = ? WHERE key = '4000000'", (json.dumps([p + [1] if p[2] == pts5[-1][2] else p for p in pts5], separators=(",", ":")),
            pts5[-1][2], qn5 + 0.5 ** ((qt5 - pts5[-1][0]) / F.HALF_MS)))
SF.set_meta(st5, "ours", 1)
SF.run(db5, st5, o5, log=lambda m: None)
checks.append(("a state that had our own offer twice: once again, its mark and the switch gone",
               (nums5(), {len(p) for p in json.loads(st5.execute("SELECT pts FROM quote WHERE key = '4000000'").fetchone()[0])}, SF.meta(st5, "ours")), (once5, {3}, None)))
# no ask cap (owner, 2026-12-16; OWNER_DECISIONS 265): every quote counts in Q and Nq, whatever its price beside the sales
dbk = make_db(os.path.join(TMP, "cap.db"))
listing(dbk, 1, 4000000, 999, "early", None, None, shop=9)
for i in range(2, 6):
    sale(dbk, i, 4000000, 100, seller=f"x{i}")
for i, (price, shop) in enumerate(((150, 1), (299, 2), (301, 3), (5_000, 4))):
    listing(dbk, 10 + i, 4000000, price, f"k{i}", None, None, shop=shop)
rk = SF.run(dbk, SF.open_state(os.path.join(TMP, "cap")), os.path.join(TMP, "ocap"), log=lambda m: None)
rowk = next(r for r in json.load(open(os.path.join(TMP, "ocap", "fair_web", "items.json")))["items"] if r["key"] == "4000000")
checks.append(("no ask cap by the sales: 301 counts beside sales at 100, as 150 and 299 do; 999 and 5,000 are over the offers' own median x 1.5 "
               "(OWNER_DECISIONS 330)", (rk["quotes"], rowk["q_n"] < 4, rowk["q_med"]), (5, True, 299)))
# ...an NX item the same numbers: still the blend, S^w x (Q / 1.10)^(1 - w) (owner, 2026-12-10: "for all items except NX")
dbx = make_db(os.path.join(TMP, "x.db"))
dbx.execute("INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (5000000, 'Kitty', 'Cash', 1, '1')")
for i in range(4):
    sale(dbx, i, 5000000, 100, seller=f"x{i}")
for i, (price, seller, shop) in enumerate(((150, "q1", 1), (150, "q2", 2), (150, "q3", 3))):
    listing(dbx, 10 + i, 5000000, price, seller, None, None, shop=shop)
ox = os.path.join(TMP, "ox")
SF.run(dbx, SF.open_state(os.path.join(TMP, "x")), ox, log=lambda m: None)
rx = next(r for r in json.load(open(os.path.join(ox, "fair_web", "items.json")))["items"] if r["key"] == "5000000")
wantx = 100 ** rx["s_w"] * (150 / P.KINDS["NX"]["premium"]) ** (1 - rx["s_w"])
checks.append(("...an NX item: the blend of the four numbers, over the lower of S and Q / premium",
               (abs(rx["fair"] / wantx - 1) < 1e-3, rx["fair"] > min(100, 150 / P.KINDS["NX"]["premium"]) + 1), (True, True)))
st6, o6 = SF.open_state(os.path.join(TMP, "i")), os.path.join(TMP, "oi")
for upto, upto_scan in ((2, 6), (None, None)):
    SF.run(db5, st6, o6, log=lambda m: None, upto=upto, upto_scan=upto_scan)
checks.append(("...two runs, each the new sales and scans only, end where one ends", table(o6), table(o5)))
st7 = SF.open_state(os.path.join(TMP, "h"))
SF.set_meta(st7, "last_sale", 3)   # (a state the sales-only model left: no model named)
try:
    SF.run(db5, st7, os.path.join(TMP, "oh"), log=lambda m: None)
    stopped = False
except SystemExit:
    stopped = True
checks.append(("an earlier model's state: the run stops, nothing rebuilt on its own", (stopped, SF.meta(st7, "last_sale")), (True, 3)))

# the quote cache: groups written out and read back in the middle of a run (QUOTES_HELD) end as when all were held
db8 = make_db(os.path.join(TMP, "j.db"))
for i in range(12):
    listing(db8, i, 4000000 + i % 3, 100 + i, f"s{i}", None, None, shop=100 + i)
for i in range(3):
    sale(db8, 20 + i, 4000000 + i, 100, seller=f"x{i}")


def quote_state(tag, held):
    keep, SF.QUOTES_HELD = SF.QUOTES_HELD, held
    st = SF.open_state(os.path.join(TMP, tag))
    SF.run(db8, st, os.path.join(TMP, "o" + tag), log=lambda m: None)
    SF.QUOTES_HELD = keep
    return st.execute("SELECT key, pts, q, n, nt FROM quote ORDER BY key").fetchall(), table(os.path.join(TMP, "o" + tag))


small, big = quote_state("k", 2), quote_state("l", 3000)
checks.append(("the quote cache: 3 groups through a cache of 2 end as through one that holds them all", (small == big, len(big[0])), (True, 3)))
# a busy copy group (30 sales): the table's "s" its last 20 sales, "s0" the 10 before them (every kept one, 60 at most,
# for its median since 2026-12-14)
db9 = make_db(os.path.join(TMP, "m.db"))
for i in range(30):
    sale(db9, i, 1002000, 500_000, seller=f"z{i}", stats=STATS, serial=f"{i:016x}")
st9, o9 = SF.open_state(os.path.join(TMP, "m")), os.path.join(TMP, "om")
SF.run(db9, st9, o9, log=lambda m: None)
g9 = next(iter(json.load(open(os.path.join(o9, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"].values()))
checks.append(("a busy copy group: the table's last 20 sales, and the 10 before them for its median", (len(g9["s"]), len(g9.get("s0", ())), round(g9["ns"])), (20, 10, 30)))

# the one-off ceiling: no sale or quote of Gloves Accuracy Scroll: Intermediate over 1M counts
db10 = make_db(os.path.join(TMP, "n.db"))
for i in range(12):
    sale(db10, i, 2040809, 200_000, seller=f"x{i}")
for i in range(12, 16):
    sale(db10, i, 2040809, 1_700_000, seller=f"x{i}")
for i in range(16, 40):
    listing(db10, i, 2040809, 1_700_000, f"q{i}", None, None, shop=i)
SF.run(db10, SF.open_state(os.path.join(TMP, "n")), os.path.join(TMP, "on"), log=lambda m: None)
checks.append(("the one-off ceiling: Gloves Accuracy's sales and quotes over 1M left out", table(os.path.join(TMP, "on"))["2040809"][:2], (200_000, 12)))

# the one-off half-life (fair_formula.SALES_HALF_FIXED: Work Gloves WDEF 6, CR 2, 5 left; owner, 2026-12-15): a sale in three
# a throwaway and the newest two of them. Its table group says "sh" 20 and the buyer's median is a real sale; the same
# glove with 4 slots left has no "sh" and its median is a throwaway
dbw = make_db(os.path.join(TMP, "wg.db"))
dbw.execute("INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (1082000, 'Work Gloves', 'Equip', 0, '1')")
for left, base in ((5, 0), (4, 100)):
    glove = json.dumps({"Weapon Def.": {"value": 6}, "Critical Rate": {"value": 2}, "Remaining Enhancements": {"value": left}})
    for i in range(20):
        sale(dbw, base + i, 1082000, 2_000 if i % 3 == 2 or i > 17 else 1_000_000, seller=f"w{i}", stats=glove, serial=f"{base + i:016x}")
SF.run(dbw, SF.open_state(os.path.join(TMP, "wg")), os.path.join(TMP, "owg"), log=lambda m: None)
gw = json.load(open(os.path.join(TMP, "owg", "equip_deviation_web", "equip_feed.json")))["items"]["1082000"]
(k5, g5), (k4, g4) = [(k, g) for left in (5, 4) for k, g in gw.items() if k.endswith(f", {left}]")]
checks.append(("the one-off glove: its group is the one named, with its half-life of 20 sales; its 4-slot twin has none",
               (f"1082000|{k5}" in F.SALES_HALF_FIXED, g5.get("sh"), g4.get("sh")), (True, 20.0, None)))
checks.append(("...the buyer's sales median: a real sale for it, a throwaway for the twin",
               [round(EF.price(g, "someone", "ffff", now_ms=g["s"][-1][3])["s_med"]) for g in (g5, g4)], [1_000_000, 2_000]))
stw = SF.open_state(os.path.join(TMP, "wg"))
checks.append(("...and the refresh's own", [round(10 ** json.loads(stw.execute("SELECT g FROM grp WHERE key = ?", (f"1082000|{k}",)).fetchone()[0])["S"])
                                                          for k in (k5, k4)], [1_000_000, 2_000]))

# twin worlds: one market, one of its shops named ours in the first and a stranger in the second: the same fair, quotes, N,
# chance, credible low and buyer's table (owner, 2026-12-15: "all our sales and quotes are logged without discrimination as
# one of the market"; OWNER_DECISIONS 251)
twin = []
for who in (OURS, "zed"):
    d = make_db(os.path.join(TMP, f"twin_{who}.db"))
    for i in range(6):
        sale(d, i, 4000000, 100 + i, seller=who if i % 2 else f"x{i}")
        sale(d, i, 1002000, 500_000 + 1000 * i, seller=who if i % 2 else f"y{i}", stats=STATS, serial=f"{i:016x}")
    for i, (price, seller, shop) in enumerate(((150, who, 1), (140, who, 2), (130, who, 3), (160, "q1", 4), (120, who, 1))):
        listing(d, 10 + i, 4000000, price, seller, None, None, shop=shop)
    for i, (price, seller) in enumerate(((470_000, "b1"), (440_000, who), (700_000, "b2"))):
        listing(d, 20 + i, 1002000, price, seller, STATS, f"{0xe0 + i:016x}")
    o = os.path.join(TMP, f"otwin_{who}")
    ran = SF.run(d, SF.open_state(os.path.join(TMP, f"stwin_{who}")), o, log=lambda m: None)
    items = {r["key"]: {k: r.get(k) for k in ("fair", "s_med", "s_n", "q_med", "q_n", "chance_n", "sales")}
             for r in json.load(open(os.path.join(o, "fair_web", "items.json")))["items"]}
    e = json.load(open(os.path.join(o, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]
    twin.append((ran["quotes"], items, json.loads(json.dumps(e).replace(f'"{who}"', '"them"')),
                 {k: v for k, v in EF.price(e, "x", None, now_ms=e["s"][-1][3]).items()}))
checks.append(("our shop and a stranger's: every number the same", twin[0], twin[1]))
checks.append(("... 4 first reads of the item and 3 copies quoted, our 440,000 the credible low with the 470,000",
               (twin[0][0], twin[0][3]["cl"]), (7, 440_000)))

# our own sales once each (owner, 2026-12-16; OWNER_DECISIONS 263): a kept fair with our ledger's copy and a scraper's of
# the same sales, the scraper's since out of the sales: one run leaves the fair as if they had never been in
def ours(db, i, item, price, stats=None, serial=None):
    sale(db, i, item, price, seller="Brahma", stats=stats, serial=serial)
    db.execute("UPDATE scans SET source = 'own', machine = NULL WHERE id = (SELECT MAX(id) FROM scans)")


def state_of(st, out):
    g = {k: json.loads(x) for k, x in st.execute("SELECT key, g FROM grp ORDER BY key")}
    hist = {k: sorted(r[:8] for x in open(os.path.join(out, "fair_web", "hist", f"{k}.jsonl")) for r in json.loads(x).get("s", ()))
            for k in ("4000000", "1002000")}
    return ({k: ([r[:6] for r in v["s"]], v["n"], round(v["N"], 6), round(v["S"], 9), round(v["f"], 9)) for k, v in g.items()}, hist,
            {r["key"]: {x: r[x] for x in ("s_med", "s_n", "chance_n", "sales", "sales_24h", "units_24h", "mesos_24h")}
             for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]},
            # (the fair shown, an item's "fair" and a copy's "bl" / "bl0", is smoothed from what the run before showed:
            #  OWNER_DECISIONS 290)
            {i: {ck: {x: v for x, v in e.items() if x not in ("bl", "bl0")} for ck, e in cs.items()}
             for i, cs in json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"].items()})


both = []
for doubled in (False, True):
    d = make_db(os.path.join(TMP, f"once_{doubled}.db"))
    for i in range(8):
        sale(d, i, 4000000, 100 + i, seller=f"x{i}")
        sale(d, i, 1002000, 500_000 + 1000 * i, seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
    for i, price in ((20, 140), (21, 150), (21, 150)):
        ours(d, i, 4000000, price)
    ours(d, 22, 1002000, 600_000, STATS, f"{99:016x}")
    sale(d, 24, 4000000, 170, seller="brahma", shop=70, pos=3)   # (no sale of the ledger's at 170: kept)
    if doubled:
        n = d.execute("SELECT MAX(id) FROM sales").fetchone()[0]
        for i, price, pos in ((23, 140, 0), (23, 150, 1), (23, 150, 2)):
            sale(d, i, 4000000, price, seller="brahma", shop=70, pos=pos)
        sale(d, 25, 1002000, 600_000, seller="brahma", shop=71, pos=0, stats=STATS, serial=f"{99:016x}")
    st, o = SF.open_state(os.path.join(TMP, f"sonce_{doubled}")), os.path.join(TMP, f"oonce_{doubled}")
    SF.run(d, st, o, log=lambda m: None)
    was = state_of(st, o)
    if doubled:
        d.execute("DELETE FROM sales WHERE id > ?", (n,))
    d.execute("DELETE FROM sales WHERE unit_price = 170")   # (out as the server left every one of them out)
    st.execute("DELETE FROM meta WHERE k = 'once'")   # (a state from before)
    said = []
    SF.run(d, st, o, log=said.append)
    now = state_of(st, o)
    SF.run(d, st, o, log=said.append)
    both.append((was, now, state_of(st, o), [m for m in said if "once each" in m]))
clean, twice = both
checks.append(("doubled before: 4 sales more than there were", sum(v[1] for k, v in twice[0][0].items() if "|" not in k)
               - sum(v[1] for k, v in clean[0][0].items() if "|" not in k), 4))
checks.append(("our sales once each: every group, the Fair tab's sales, its table and the buyer's as if never doubled",
               twice[1], clean[1]))
checks.append(("...a state with none doubled: nothing changed; the read with no sale in the ledger kept", (clean[1], clean[1][0]["4000000"][1]),
               (clean[0], 12)))
checks.append(("...done once: the next run does nothing of it", (twice[2], len(twice[3])), (twice[1], 1)))

# our own store's sales marked "o" in the Fair tab's rows, its hover "Our sale" (owner, 2026-12-21: "when hovered it will say
# our buys. or our sales"); "a" (quantity assumed) as before
dbo = make_db(os.path.join(TMP, "o.db"))
sale(dbo, 1, 4000000, 100, seller="x1")
sale(dbo, 2, 4000000, 101, seller=OURS)
sale(dbo, 3, 4000000, 102, seller=OURS.lower())
SF.run(dbo, SF.open_state(os.path.join(TMP, "os")), os.path.join(TMP, "oo"), log=lambda m: None)
_rows = [r for x in open(os.path.join(TMP, "oo", "fair_web", "hist", "4000000.jsonl")) for r in json.loads(x).get("s", ())]
checks.append(("the Fair tab's sale rows: our own store's marked o (its seller's name in any case), the rest not",
               [(r[3], r[9]) for r in _rows], [(100, ""), (101, "o"), (102, "o")]))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
