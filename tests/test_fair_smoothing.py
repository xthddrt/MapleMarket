"""The fair blend smoothed between refreshes (owner, 2026-12-18: "I want us to implement k = 1 smoothing for fair price blend
going forward. we don't need to backfill and refit the old fair blend"; OWNER_DECISIONS 290; fair_formula.smooth).

Through the server's refresh (research/lean/sales_fair.run) on made-up sales and offers in a temp folder:
  - a run from the first sale writes the blend itself (no backfill)
  - a run with one new sale after it moves the fair half way to the blend (k = 1: 1 / (1 + 0 + 1)); the Fair tab's line gets
    the run's point, the sale's "fair before" is the fair that stood
  - a run with nothing new moves it on as much, until it is at the blend; a run of offers alone the same quarter
  - a jump that lifts both medians over the smoothed fair: the fair is the lower of the two, never under it
  - an equipment copy: the buyer's table carries the smoothed "bl" over "bl0", the blend it was smoothed from, and
    equip_feed.price's blend is the smoothed one, its bid as before
and the Variants tab's line (variants.smoothed) the same on a 15-minute clock. Ends with "FAILURES: n".

    python tests/test_fair_smoothing.py
"""
import json
import math
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "lean"))
sys.path.insert(0, ROOT)
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402
import sales_fair as SF  # noqa: E402
import variants  # noqa: E402
import sqlite3  # noqa: E402

TMP = tempfile.mkdtemp()
STATS = json.dumps({"STR": {"value": 3}, "Remaining Enhancements": {"value": 5}})


# (the made-up tables of tests/test_sales_fair.py)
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


lg = math.log10
checks = []


def rows(out):
    return {r["key"]: r for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}


def blend(r, prem=1.06):
    """The formula's blend (log) of a table row's own numbers (rounded as the table has them)."""
    return F.fair(lg(r["s_med"]), r["s_n"], lg(r["q_med"]) if r["q_med"] else None, r["q_n"], prem)


def near(a, b, tol=2e-5):
    return abs(a - b) <= tol * max(abs(a), abs(b))


db = make_db(os.path.join(TMP, "s.db"))
sale(db, 0, 4000000, 100, seller="x0")   # (one sale: the next one moves the sales median, 100 -> 150)
for i in range(10):
    listing(db, i, 4000000, 106, f"q{i}", None, None)
    sale(db, i, 1002000, 50_000, seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
st, out = SF.open_state(os.path.join(TMP, "st")), os.path.join(TMP, "out")
SF.run(db, st, out, log=lambda m: None)
r1 = rows(out)["4000000"]
checks.append(("a run from the first sale writes the blend itself", near(lg(r1["fair"]), blend(r1)), True))
eq1 = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]
checks.append(("...an equipment copy's smoothed blend is its blend", eq1["bl"] == eq1["bl0"] and eq1["bl"] > 0, True))

# one new sale: PULL of the way (owner, 2026-12-25: "let's make it 25% instead our current smoothness logic"; OWNER_DECISIONS 332)
sale(db, 30, 4000000, 150, seller="z")
SF.run(db, st, out, log=lambda m: None)
r2 = rows(out)["4000000"]
raw2, f1 = blend(r2), lg(r1["fair"])
want = max(f1 + F.PULL * (raw2 - f1), F.fair_min(lg(r2["s_med"]), lg(r2["q_med"]), 1.06))
checks.append(("one new sale: the fair a quarter of the way from the last one to the blend", near(lg(r2["fair"]), want), True))
checks.append(("...short of the blend", r2["fair"] < 10 ** raw2, True))
hist = [json.loads(x) for x in open(os.path.join(out, "fair_web", "hist", "4000000.jsonl"))]
checks.append(("...the Fair tab's line: the run's point, the smoothed fair (its 4 digits)", hist[-1]["f"][-1][1], SF.rnd(r2["fair"])))
checks.append(("...the sale's fair before it: the fair that stood", hist[-1]["s"][-1][8], r1["fair"]))

# nothing new: on its way still, to the blend, and there it stays (owner, 2026-12-25: "Fix all stale fairs"; OWNER_DECISIONS 336)
SF.run(db, st, out, log=lambda m: None)
r3 = rows(out)["4000000"]
want = max(lg(r2["fair"]) + F.PULL * (blend(r3) - lg(r2["fair"])), F.fair_min(lg(r3["s_med"]), lg(r3["q_med"]), 1.06))
checks.append(("a run with nothing new: another quarter of what is left", (near(lg(r3["fair"]), want), r3["fair"] != r2["fair"]), (True, True)))

# four offers alone: the same quarter
for i in range(40, 44):
    listing(db, i, 4000000, 130, f"w{i}", None, None)
SF.run(db, st, out, log=lambda m: None)
r4 = rows(out)["4000000"]
raw4, f3 = blend(r4), lg(r3["fair"])
want = max(f3 + F.PULL * (raw4 - f3), F.fair_min(lg(r4["s_med"]), lg(r4["q_med"]), 1.06))
checks.append(("offers alone move it as much", near(lg(r4["fair"]), want), True))

# both medians jump over the smoothed fair: the fair is the lower of the two, never under it
for i in range(50, 80):
    sale(db, i, 4000000, 300, seller=f"j{i}")
    listing(db, i, 4000000, 318, f"k{i}", None, None)
SF.run(db, st, out, log=lambda m: None)
r5 = rows(out)["4000000"]
lower = F.fair_min(lg(r5["s_med"]), lg(r5["q_med"]), 1.06)
f4 = lg(r4["fair"])
checks.append(("a jump in both medians: the smoothed fair would stay under the lower ...",
               f4 + F.PULL * (blend(r5) - f4) < lower, True))
checks.append(("...the fair is the lower of the two", near(lg(r5["fair"]), lower), True))

# an equipment copy: one new sale at a higher price
sale(db, 90, 1002000, 80_000, seller="y90", stats=STATS, serial=f"{90:016x}")
SF.run(db, st, out, log=lambda m: None)
eq2 = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]
p = EF.price(eq2, None, None, now_ms=eq2["s"][-1][3], min_n=1)
p0 = EF.price({k: v for k, v in eq2.items() if k not in ("bl", "bl0")}, None, None, now_ms=eq2["s"][-1][3], min_n=1)
want = max(lg(eq1["bl"]) + F.PULL * (lg(eq2["bl0"]) - lg(eq1["bl"])), lg(p0["fair_formula"]))
checks.append(("an equipment copy: one new sale moves its blend a quarter of the way", near(lg(eq2["bl"]), want), True))
for i in range(100, 112):
    sale(db, i, 1002000, 80_000, seller=f"y{i}", stats=STATS, serial=f"{i:016x}")
for i in range(100, 112):   # (the offers too: with the sales alone the fair is the lower of the two medians at once)
    listing(db, i, 1002000, 50_000, f"v{i}", STATS, f"{i + 100:016x}")
SF.run(db, st, out, log=lambda m: None)
eq2b = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]
for _ in range(40):
    SF.run(db, st, out, log=lambda m: None)
eq3 = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"]["1002000"][EF.copy_key(STATS)]
r6 = rows(out)["4000000"]
checks.append(("ten hours with nothing new: the copy's fair and the item's are at their blends", (abs(lg(eq3["bl"] / eq3["bl0"])) < F.SETTLED, abs(lg(r6["fair"]) - blend(r6)) < F.SETTLED + 1e-5,
               abs(lg(eq2b["bl"] / eq2b["bl0"])) > F.SETTLED), (True, True, True)))
g = json.loads(st.execute("SELECT g FROM grp WHERE key = '4000000'").fetchone()[0])
st.execute("UPDATE grp SET g = ? WHERE key = '4000000'", (json.dumps({**g, "sf": 7.7}),))
st.execute("DELETE FROM meta WHERE k = 'unstuck'")
SF.run(db, st, out, log=lambda m: None)
checks.append(("a fair left at 50M by the rule before: at its blend after the first run of this one", near(lg(rows(out)["4000000"]["fair"]), blend(r6)), True))
checks.append(("...the buyer's blend is the smoothed one", near(p["blend"], eq2["bl"]), True))
checks.append(("...its bid as before (on the lower)", (p["bid"], p["fair_formula"]), (p0["bid"], p0["fair_formula"])))

# the Variants tab's line from its first point on: at each 15 minutes a quarter of the way to the blend standing then (337)
T0 = 1_797_609_600_000
line = [[T0 - 60_000, 100.0], [T0 + 20 * 60_000, 200.0]]
got = variants.smoothed(line, T0 + 24 * 3_600_000)
up = [2 + lg(2) * (1 - 0.75 ** k) for k in range(4)]
checks.append(("the Variants line: a quarter of the way every 15 minutes, news or not, until it is at the blend",
               ([[t, round(v, 3)] for t, v in got[:4]], abs(lg(got[-1][1]) - lg(200)) < F.SETTLED, got[-1][0] < T0 + 8 * 3_600_000),
               ([[T0 + 15 * 60_000 * (k + bool(k)), round(10 ** up[k], 3)] for k in range(4)], True, True)))
# fair_formula.line up to a moment: the same way after its last point
ends = list(F.line([(T0, 2.0), (T0 + 10, 2.0), (T0 + 3_600_000, 3.0), (T0 + 3_600_001, 3.0), (T0 + 3_600_002, 3.0)], [], 1.06, until=T0 + 24 * 3_600_000))
checks.append(("a line drawn up to now: at its blend, not where its last sale left it", (abs(ends[-1][1] - 3.0) < F.SETTLED, ends[-1][0] < T0 + 12 * 3_600_000), (True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
