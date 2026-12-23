"""Every sale of our stores kept for good on the server with its exact variant, cuts and discount (owner, 2026-12-15: "i
want to make sure we are saving this realized trades with the item exact variant or item itself and number of cuts and
total discount %"): buyers.realized_rows, keep_realized, realized; buyer_report.with_cuts' key, blend and full price; the
server's own path, a report in and the table out. No game, no network.

    python tests/test_realized_sales.py      ends with FAILURES: n
"""
import json
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = tempfile.mkdtemp(prefix="mm_realized_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("MARKET_OPS_DB", None)
import buyer_report  # noqa: E402
import buyers  # noqa: E402
import central_server as cs  # noqa: E402
import equip_feed  # noqa: E402

checks = []
GLOVE, SCROLL = 1082000, 2048001
A, B, C = "9a415c8fc9f5281c", "f1afe0dde7dddd1d", "33b5e17a1eae4721"   # (three copies of the glove)
stats = lambda cr, left: {"Critical Rate": {"value": cr}, "Weapon Def.": {"value": 6},   # noqa: E731
                          "Remaining Enhancements": {"value": left}}
KEY = {s: f"{GLOVE}|{equip_feed.copy_key(stats(cr, left))}" for s, cr, left in ((A, 2, 5), (B, 3, 0), (C, 1, 7))}

# ---------- the PC's side: a sale's row in its set-up ----------
L = os.path.join(TMP, "pc", "logs")
os.makedirs(L)
T = buyers.utc("2026-12-15T12:00:00Z")
row = {"item_id": GLOVE, "name": "Work Gloves", "kind": "equip", "key": KEY[A], "serial": A, "count": 1, "fair": 1_000_400,
       "at_fair": 999_999, "listed_h": 0.5, "cuts": 1, "price": 959_999}
old = {"item_id": SCROLL, "name": "Scroll", "kind": "scroll", "key": str(SCROLL), "fair": 200_300, "at_fair": 199_999,
       "price": 189_999}   # (a set-up from before the timed cuts)
with open(os.path.join(L, "list_rule.jsonl"), "w") as f:
    f.write(json.dumps({"at": T - 600, "rows": [row, old]}) + "\n")
with open(os.path.join(L, "store_listed.jsonl"), "w") as f:
    f.write(json.dumps({"opened_at": T - 540, "rows": []}) + "\n")
sold = [{"at": "2026-12-15T12:00:00Z", "item_id": GLOVE, "name": "Work Gloves", "units": 1, "paid": 959_999, "net": 931_200, "serial": A},
        {"at": "2026-12-15T12:00:00Z", "item_id": SCROLL, "name": "Scroll", "units": 2, "paid": 379_998, "net": 368_600},
        {"at": "2026-12-15T12:00:00Z", "item_id": SCROLL, "name": "Scroll", "units": 1, "paid": 5, "net": 5}]
got = buyer_report.with_cuts(sold, os.path.join(TMP, "pc"))
checks.append(("with_cuts: the copy's key, blend, full price, cuts and its own hours; before the cuts all but the cuts; a "
               "price no set-up listed: none of them",
               [[s.get(k) for k in ("key", "blend", "full", "cuts", "listed_h")] for s in got],
               [[KEY[A], 1_000_400, 999_999, 1, 0.65], [str(SCROLL), 200_300, 199_999, None, None], [None] * 5]))

# ---------- the server's side ----------
os.makedirs(TMP, exist_ok=True)
db = sqlite3.connect(os.environ["MARKET_DB"])
db.executescript("CREATE TABLE game_items (item_id INTEGER, category TEXT, is_cash INTEGER);"
                 "CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT);"
                 "CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, item_id INTEGER, serial TEXT, stats TEXT, upgrades INTEGER);")
db.executemany("INSERT INTO game_items VALUES (?, ?, 0)", [(GLOVE, "Equip"), (SCROLL, "Use")])
# (reads, some in another zone: B read as we sold it, then scrolled by its buyer, under an earlier row number too; C only
#  after its sale)
db.executemany("INSERT INTO scans VALUES (?, ?)", [(1, "2026-12-15T07:59:00-06:00"), (2, "2026-12-15T14:30:00Z"),
                                                   (3, "2026-12-15T05:00:00Z"), (4, "2026-12-15T16:00:00Z")])
db.executemany("INSERT INTO listings (scan_id, item_id, serial, stats) VALUES (?, ?, ?, ?)",
               [(2, GLOVE, B, json.dumps(stats(9, 0))), (1, GLOVE, B, json.dumps(stats(3, 0))), (3, GLOVE, B, json.dumps(stats(3, 1))),
                (2, GLOVE, B, json.dumps(stats(9, 0))), (4, GLOVE, C, json.dumps(stats(1, 0))), (1, SCROLL, C, json.dumps(stats(1, 7)))])
db.commit()
ops = cs.OPS = sqlite3.connect(cs.OPS_DB_PATH, check_same_thread=False)
ops.executescript(buyers.SCHEMA)
ops.execute("CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, item_id INTEGER, serial TEXT, price REAL, bundle_size INTEGER, "
            "fair REAL, done_at TEXT, result TEXT, claimed_by TEXT)")
ops.execute("INSERT INTO buy_orders (item_id, serial, price, bundle_size, fair, done_at, result) VALUES "
            "(?, ?, 70000, 1, 150000, '2026-11-20T12:00:00Z', 'bought 1 at 70000')", (GLOVE, C))
ops.commit()
first = {"machine": "pc", "account": "Shop", "listed_since": T - 86400,
         "listed": [[SCROLL, "Scroll", T - 7200, T]], "listed_units": [3],
         "buys": [{"at": "2026-12-14T12:00:00Z", "item_id": GLOVE, "units": 1, "price_each": 400_000, "fair": 900_000, "serial": A},
                  {"at": "2026-12-14T12:00:00Z", "item_id": SCROLL, "units": 1, "price_each": 100_000, "fair": 200_000},
                  {"at": "2026-12-15T00:00:00Z", "item_id": SCROLL, "units": 2, "price_each": 130_000, "fair": 230_000}],
         "sales": got[:2] + [dict(got[1], units=1, paid=189_999, net=184_300)]}   # (two scroll sales in one second)
# (a sale from before the timed cuts, in the table from its first day and in the report: not kept, its unit still gone)
early = {"at": "2026-12-15T01:45:59-06:00", "item_id": SCROLL, "name": "Scroll", "units": 1, "paid": 99_999, "net": 97_000}
first["buys"].insert(0, {"at": "2026-12-13T12:00:00Z", "item_id": SCROLL, "units": 1, "price_each": 7, "fair": 9})
first["sales"].insert(0, early)
ops.execute("INSERT INTO realized_sales (account, sold_at, item_id, n, saved_at) VALUES ('Other', '2026-12-15T07:45:59Z', 1, 0, 'x')")
ops.commit()
cols = lambda rs, *c: [[r[k] for k in c] for r in rs]   # noqa: E731
report = lambda b: (buyers.report(ops, b), cs.keep_realized(b), buyers.realized(ops)["sales"])[2]   # noqa: E731
R = report(first)
checks.append(("a report's sales: the glove's exact variant, the scroll's item id; price, cuts, discount",
               cols(R, "item_id", "n", "variant", "units", "sold_each", "full_each", "cuts", "cut_pct"),
               [[GLOVE, 0, KEY[A], 1, 959_999, 999_999, 1, 4.0], [SCROLL, 0, str(SCROLL), 2, 189_999, 199_999, None, 5.0],
                [SCROLL, 1, str(SCROLL), 1, 189_999, 199_999, None, 5.0]]))
checks.append(("... its buy: a stack from two buys at their average, the oldest one's time",
               cols(R, "paid_each", "fair_bought", "bought_at", "held_h", "listed_h", "profit"),
               [[400_000, 900_000, "2026-12-14T12:00:00Z", 24.0, 0.65, 531_200],
                [115_000, 215_000, "2026-12-14T12:00:00Z", 18.0, 2.0, 138_600],
                [130_000, 230_000, "2026-12-15T00:00:00Z", 12.0, 2.0, 54_300]]))
ro, ce = cs._ops_ro(), cs._central_ro()
checks.append(("the same report again: nothing to write", buyers.realized_rows(ro, ce, "Shop", first, lambda i: i == GLOVE), []))
ro.close()

# An older PC's report: no key, blend or full price. Copy B has no buy anywhere while another copy of the glove is held: it
# isn't given that copy's price; copy C's buy is older than the report's 14 days: its order has it.
second = dict(first, buys=[{"at": "2026-12-15T10:00:00Z", "item_id": GLOVE, "units": 2, "price_each": 5, "fair": 9, "serial": "dddddddddd000000"}],
              sales=[{"at": "2026-12-15T14:00:00Z", "item_id": GLOVE, "name": "Work Gloves", "units": 1, "paid": 100_000, "net": 97_000, "serial": B},
                     {"at": "2026-12-15T15:00:00Z", "item_id": GLOVE, "name": "Work Gloves", "units": 1, "paid": 120_000, "net": 116_400, "serial": C}])
R2 = report(second)
checks.append(("a later report without the first one's sales: they stay, as they were", R2[:3], R))
checks.append(("a copy's variant by its serial when the report has none: as last read before the sale, not what its buyer "
               "made of it; read only after the sale: none; another copy's buy never taken for its own",
               cols(R2[3:], "variant", "paid_each", "bought_at", "profit", "full_each", "cut_pct"),
               [[KEY[B], None, None, None, None, None], [None, 70_000, "2026-11-20T12:00:00Z", 46_400, None, None]]))
ops.execute("UPDATE realized_sales SET variant = 'wrong' WHERE serial IN (?, ?)", (B, C))
ops.commit()
checks.append(("a variant worked out wrong stays while the server runs; a restart's first report puts it right",
               (cols(report(second)[3:], "variant"), cs._REALIZED_RUN.clear(), cols(report(second)[3:], "variant")),
               ([["wrong"], ["wrong"]], None, [[KEY[B]], [None]])))
R3 = report(dict(second, sales=[dict(second["sales"][0], blend=150_000, full=149_999, cuts=3), dict(second["sales"][1], key=KEY[C])]))
checks.append(("a later report fills in what wasn't known and changes nothing that was; the PC's own key for a copy",
               cols(R3[3:], "variant", "blend", "full_each", "cuts", "cut_pct", "sold_each"),
               [[KEY[B], 150_000, 149_999, 3, 33.33, 100_000], [KEY[C], None, None, None, None, 120_000]]))
checks.append(("realized(since, until)", [len(buyers.realized(ops, *x)["sales"]) for x in
               (("2026-12-15T13:00:00Z", None), (None, "2026-12-15T13:00:00Z"), ("2026-12-15T08:30:00-06:00", None))], [2, 3, 1]))
keep, buyers.realized_rows = buyers.realized_rows, lambda *a, **k: 1 / 0
try:
    checks.append(("a failure there isn't the report's", (cs.keep_realized(first), cs._REALIZED_LOCK.locked()), (None, False)))
finally:
    buyers.realized_rows = keep

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {g!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
