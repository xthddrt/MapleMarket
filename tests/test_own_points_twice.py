"""Our own stores' sales and offers count twice in the sales and quote medians, their N's and the smoothing (owner,
2026-12-24: "have our offer and sales points be worth 2x the weight. so functionally make them 2x the quantity";
OWNER_DECISIONS 318). Two markets: in one some shops are ours, in the other a stranger's whose every sale and offer is there
twice; the refresh, the buyers' price, the buy line and the Variants chart end at the same numbers, but the count of sales.
A state and a saved line from before the switch take what they kept twice too; before fair_formula.OUR_FROM_MS nothing is
other than it was. Made-up shops in a temp folder; ends with "FAILURES: n".

    python tests/test_own_points_twice.py
"""
import json
import math
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "lean"))
sys.path.insert(0, ROOT)
import buy_level as B  # noqa: E402
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402
import level_store as LS  # noqa: E402
import never_sold  # noqa: E402
import sales_fair as SF  # noqa: E402
import trade_items  # noqa: E402
import variants  # noqa: E402

TMP, OURS, checks = tempfile.mkdtemp(), "Brahma", []
assert OURS in trade_items.OUR_SELLERS
MIN, T0 = 60_000, 1_796_083_200_000   # (2026-12-01 00:00 UTC, the made-up shops' minute 0)
FIRST, LATE = 0, 10 ** 15             # OUR_FROM_MS: the rule from the first shop on; not yet
STATS = json.dumps({"STR": {"value": 3}, "Remaining Enhancements": {"value": 5}})
CK = EF.copy_key(STATS)
ORE, CAP, NEVER = 4000000, 1002000, 4000001
near = lambda a, b: a is None and b is None or a is not None and b is not None and abs(a - b) <= 1e-6 * max(1, abs(b))   # noqa: E731


def make_db(name):
    db = sqlite3.connect(os.path.join(TMP, name + ".db"), isolation_level=None)
    db.executescript("""
    CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, is_cash INTEGER, max_stack TEXT, nx_period_days INTEGER,
        untradeable INTEGER, one_of_a_kind INTEGER, info TEXT);
    INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (4000000, 'Ore', 'Etc', 0, '100'),
        (4000001, 'Shell', 'Etc', 0, '100'), (1002000, 'Cap', 'Equip', 0, '1');
    CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, machine TEXT, channel INTEGER, room INTEGER, seller TEXT,
        seller_id INTEGER, shop_id INTEGER, session_id INTEGER, source TEXT);
    CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, position INTEGER, item_id INTEGER, price INTEGER,
        quantity INTEGER, listed_quantity INTEGER, sold INTEGER, serial TEXT, stats TEXT, expires_at TEXT, bundle_size INTEGER);
    CREATE TABLE sales (id INTEGER PRIMARY KEY, scan_id INTEGER, listing_id INTEGER, item_id INTEGER, unit_price REAL,
        bundle_size INTEGER, quantity INTEGER, quantity_assumed INTEGER, seen_at TEXT, sold_after TEXT, kind TEXT,
        channel INTEGER, room INTEGER);""")
    return db


def shop(db, i, item, price, seller, sold, serial):
    t = f"2026-12-01T{i // 60:02d}:{i % 60:02d}:00Z"
    sid = db.execute("INSERT INTO scans (scanned_at, machine, channel, room, seller) VALUES (?, 'pc', 1, 2, ?)", (t, seller)).lastrowid
    stats = STATS if item == CAP else None
    lid = db.execute("INSERT INTO listings (scan_id, position, item_id, price, quantity, listed_quantity, sold, serial, stats) "
                     "VALUES (?, 0, ?, ?, ?, 1, ?, ?, ?)", (sid, item, price, 0 if sold else 1, sold, serial if stats else None, stats)).lastrowid
    if sold:
        db.execute("INSERT INTO sales (scan_id, listing_id, item_id, unit_price, bundle_size, quantity, seen_at, kind, channel, room) "
                   "VALUES (?, ?, ?, ?, 1, 1, ?, 'sold_on_first_sight', 1, 2)", (sid, lid, item, price, t))


# (minute, price, whether the shop is ours, sold): two items' sales and offers, and one only ever offered
DAY = [(0, 100, 0, 1), (5, 140, 0, 0), (8, 90, 1, 1), (9, 95, 1, 0), (20, 120, 0, 1), (22, 118, 1, 0), (30, 160, 0, 0), (31, 105, 1, 0),
       (40, 80, 1, 1), (41, 98, 1, 0), (50, 130, 0, 0), (55, 110, 0, 1)]
MORE = [(120, 85, 1, 0), (121, 150, 0, 0), (130, 75, 1, 1), (135, 82, 1, 0)]


def market(db, day, twice, n=[0]):
    """The day's shops; twice: ours are a stranger's, everything in them there twice."""
    for i, price, own, sold in day:
        for item, times in ((ORE, 1), (CAP, 10_000), (NEVER, 1)):
            if item == NEVER and sold:
                continue
            for _ in range(2 if own and twice else 1):
                n[0] += 1
                shop(db, i, item, price * times, ("zed" if twice else OURS) if own else f"s{i}", sold, f"{n[0]:010x}000000")


def refreshed(name, days, twice, from_ms):
    """A refresh after each of the days, the rule from from_ms[i] on: its numbers."""
    db, st, out = make_db(name), SF.open_state(os.path.join(TMP, "st_" + name)), os.path.join(TMP, "out_" + name)
    for day, F.OUR_FROM_MS in zip(days, from_ms):
        market(db, day, twice)
        SF.run(db, st, out, log=lambda m: None)
    items = {r["key"]: r for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}
    e = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"][str(CAP)][CK]
    return db, st, items, e


NUM = ("s_med", "s_n", "q_med", "q_n", "s_w", "chance_n")
fair_numbers = lambda items: {k: {x: r[x] for x in NUM} for k, r in items.items()}   # noqa: E731
quote = lambda st, k: st.execute("SELECT q, n, nt FROM quote WHERE key = ?", (k,)).fetchone()   # noqa: E731

# ---------- the refresh ----------
_, st_a, a, ea = refreshed("ours", [DAY, MORE], False, [FIRST, FIRST])
_, st_b, b, eb = refreshed("twice", [DAY, MORE], True, [FIRST, FIRST])
checks.append(("the refresh: medians, N's, weight and chance of an item and an equipment item as if ours were there twice",
               fair_numbers(a), fair_numbers(b)))
checks.append(("... and the fair, smoothed", [near(a[k]["fair"], b[k]["fair"]) for k in b], [True] * len(b)))
checks.append(("... but the sales are counted as they are", (a[str(ORE)]["sales"], b[str(ORE)]["sales"]), (6, 9)))
checks.append(("... an item only ever offered: its quote median and N too", all(near(x, y) for x, y in zip(quote(st_a, str(NEVER)), quote(st_b, str(NEVER)))), True))
_, _, p, _ = refreshed("before", [DAY, MORE], False, [LATE, LATE])
checks.append(("before the switch: other numbers (ours once)", p[str(ORE)]["s_n"] < a[str(ORE)]["s_n"] - 1 and p[str(ORE)]["q_n"] < a[str(ORE)]["q_n"] - 1, True))
# a state from before the switch, its points without whose they are (as the live one's): the first run after it takes them twice
db, st = make_db("old"), SF.open_state(os.path.join(TMP, "st_old"))
out, F.OUR_FROM_MS = os.path.join(TMP, "out_old"), LATE
market(db, DAY, False)
SF.run(db, st, out, log=lambda m: None)
st.executemany("UPDATE quote SET pts = ? WHERE key = ?", [(json.dumps([x[:3] for x in json.loads(p)]), k) for k, p in st.execute("SELECT key, pts FROM quote").fetchall()])
was = {r["key"]: r["fair"] for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}
F.OUR_FROM_MS, said, SF.OWN_QUOTES_MS = FIRST, [], T0
SF.run(db, st, out, log=said.append)
now = {r["key"]: r for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}
checks.append(("the switch says what it did", sum("count twice from here on" in m for m in said), 1))
_, st_c, c, ec = refreshed("once_b", [DAY], True, [FIRST])
checks.append(("a state from before: the same numbers as if ours had been there twice from the start", fair_numbers(now), fair_numbers(c)))
checks.append(("... and its fair moves at that run, with no new shop read", now[str(ORE)]["fair"] < was[str(ORE)] - 1, True))
market(db, MORE, False)
SF.run(db, st, out, log=said.append)
now = {r["key"]: r for r in json.load(open(os.path.join(out, "fair_web", "items.json")))["items"]}
checks.append(("... the next run goes on with them, the switch done once", (fair_numbers(now), sum("count twice from here on" in m for m in said)), (fair_numbers(b), 1)))
checks.append(("... an item only ever offered too", all(near(x, y) for x, y in zip(quote(st, str(NEVER)), quote(st_b, str(NEVER)))), True))

# ---------- the buyers' price of a copy ----------
F.OUR_FROM_MS = FIRST
at = ea["s"][-1][3]
pa, pb = EF.price(ea, "x", None, now_ms=at), EF.price(eb, "x", None, now_ms=at)
KEYS = ("fair_formula", "blend", "s_med", "s_n", "q_med", "q_n", "s_w", "s_half", "chance", "value")
checks.append(("equip_feed.price: every number as if ours were there twice", {k: near(pa[k], pb[k]) for k in KEYS}, {k: True for k in KEYS}))
checks.append(("... the identical sales the buy rule counts stay the real ones", (pa["n"], pb["n"]), (6, 9)))
F.OUR_FROM_MS = LATE
g = {"s": [[100, OURS, "a", T0], [200, "s", "b", T0 + 1], [90, OURS, "c", T0 + 2]], "a": [], "w": []}
h = {**g, "s": [[p, s.replace(OURS, "zed"), c, t] for p, s, c, t in g["s"]]}
checks.append(("... before the switch ours is as anyone's", EF.price(g, None, None, now_ms=T0 + 3) == EF.price(h, None, None, now_ms=T0 + 3), True))


# ---------- the buy line's replay ----------
def grown(day, twice, from_ms, flags=True):
    F.OUR_FROM_MS, g = from_ms, B.Group()
    for j, (i, price, own, sold) in enumerate(day):
        for _ in range(2 if own and twice else 1):
            t, who = T0 + i * MIN, ("zed" if twice else OURS) if own else "s"
            g.at(t)
            g.sale(t, float(price), who, None) if sold else g.quote(t, j, math.log10(price), int(flags and own and not twice))
    return g


numbers = lambda g: [round(x, 9) for x in (g.S(), g.Q(), g.ns, g.nq)]   # noqa: E731
x, y = grown(DAY + MORE, False, FIRST), grown(DAY + MORE, True, FIRST)
checks.append(("the buy line's medians and N's as if ours were there twice", numbers(x), numbers(y)))
old = grown(DAY, False, LATE, flags=False)   # (a line saved before: its quotes don't say whose they are)
old.mark({j for j, d in enumerate(DAY) if d[2] and not d[3]})
F.OUR_FROM_MS = T0 + 60 * MIN
checks.append(("a line saved before the switch: as it was until then", (old.at(T0 + 59 * MIN), numbers(old)), (False, numbers(grown(DAY, False, LATE)))))
F.OUR_FROM_MS = T0 + 60 * MIN
checks.append(("... from it on ours twice, the kept ones too", (old.at(T0 + 60 * MIN), numbers(old), old.at(T0 + 61 * MIN)), (True, numbers(grown(DAY, True, FIRST)), False)))
x, y = grown([d for d in DAY if d[0] != 9], False, FIRST), grown(DAY, False, FIRST)
y.drop(3)
checks.append(("... an offer of ours dropped takes both out", numbers(y), numbers(x)))
packed = [(ORE, {"sc": [[1, T0, 7, OURS, 1], [2, T0 + MIN, 8, "s", 1]], "st": [], "r": [[11, 0, 100, 1, 0, None, None], [12, 1, 110, 1, 0, None, None]]})]
ev, _ = LS.offers_of(packed, ORE, None, set())
checks.append(("the saved offers say which are ours", [e[7] for e in ev if e[2] == "quote"], [1, 0]))
F.OUR_FROM_MS = FIRST
m = B.Item({"item_id": ORE, "group": "Etc", "fair_kind": "Etc"})
B.replay(m, sorted(ev, key=lambda e: (e[0], e[1])), T0 + 2 * MIN)
checks.append(("... and the replay counts them so", round(m.g.nq, 2), 3.0))


# ---------- the Variants chart ----------
def line(day, twice, from_ms):
    F.OUR_FROM_MS = from_ms
    rows = [(T0 + i * MIN, price * 10_000, ("zed" if twice else OURS) if own else "s", str(i), own) for i, price, own, sold in day for _ in range(2 if own and twice else 1)
            if sold == 1], [(T0 + i * MIN, price * 10_000, int(own and not twice)) for i, price, own, sold in day for _ in range(2 if own and twice else 1) if not sold]
    return dict(variants.fair_line([r[:4] for r in rows[0]], rows[1])[0]), dict(variants.offers_line([(t, math.log10(p), o) for t, p, o in rows[1]], 1.09))


full = DAY + MORE
got, want, plain = line(full, False, FIRST), line(full, True, FIRST), line(full, False, LATE)
checks.append(("the chart's fair after each sale and offer as if ours were there twice, sold or only offered",
               [all(near(g[t], w[t]) for t in w) and g.keys() == w.keys() for g, w in zip(got, want)], [True, True]))
mid = line(full, False, T0 + 60 * MIN)
checks.append(("... the line before the switch as it was drawn, after it by the new rule",
               [(all(g[t] == p[t] for t in g if t < T0 + 60 * MIN), all(near(g[t], w[t]) for t in g if t >= T0 + 60 * MIN)) for g, p, w in zip(mid, plain, want)],
               [(True, True)] * 2))
F.OUR_FROM_MS = T0 + 60 * MIN
checks.append(("the smoothing's news: a stranger's one, ours two after the switch and what is left of it once more at it",
               variants.news([(T0, False), (T0 + 60 * MIN - F.HALF_MS, True), (T0 + 61 * MIN, True)]),
               [(T0, 1), (T0 + 60 * MIN - F.HALF_MS, 1), (T0 + 61 * MIN, 2), (T0 + 60 * MIN, 0.5)]))
st_a.row_factory = None
pts = json.loads(st_a.execute("SELECT pts FROM quote WHERE key = ?", (str(NEVER),)).fetchone()[0])
F.OUR_FROM_MS = FIRST
checks.append(("an item only ever offered: its line ends at the refresh's own numbers", (sum(len(x) > 3 for x in pts), near(
    math.log10(never_sold._line(st_a, str(NEVER), "Etc")[-1][1]), F.fair(None, 0.0, quote(st_a, str(NEVER))[0], 1.0, SF.P.KINDS["Etc"]["premium"]))), (6, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
