"""The refresh works out again only what something came in for, and the buyers' table is the same as with all of it worked out
again (owner, 2026-12-25: "make sure the calculations are done exactly to the logic we want but optimized with least time and
computations needed"; OWNER_DECISIONS 333; research/lean/sales_fair.py entries, write_equip, Quotes' num table).

Forty refreshes of made-up sales, offers and buy orders of eight copies of two caps and an ore, on two states side by side: one goes
on from what it kept, the other forgets it before every refresh:
  - the buyers' table, the Fair tab's table and every group are the same after each of them (to a millionth of a meso)
  - with every fair at its blend (OWNER_DECISIONS 336: until then a copy is worked out at each) a refresh with nothing new works out
    nothing; one with a sale of one copy, that copy
  - changed code (fair_formula, equip_feed, pricing, sales_fair) or a refresh by code without all this: all of them once
  - a copy whose newest sale is timed after the newest scan is worked out again until a scan is
Ends with "FAILURES: n".

    python tests/test_refresh_kept.py
"""
import json
import os
import random
import re
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "research", "lean"), os.path.join(ROOT, "tests")]
import contextlib  # noqa: E402
import io  # noqa: E402
with contextlib.redirect_stdout(io.StringIO()):   # (its made-up tables; its own checks are its own run's)
    import test_fair_smoothing as T  # noqa: E402
import equip_feed as EF  # noqa: E402
import never_sold  # noqa: E402
import sales_fair as SF  # noqa: E402

TMP, checks, rnd = tempfile.mkdtemp(), [], random.Random(5)
os.environ["MARKET_OPS_DB"] = os.path.join(TMP, "ops.db")
ops = sqlite3.connect(os.environ["MARKET_OPS_DB"], isolation_level=None)
ops.execute("CREATE TABLE buy_orders (item_id INTEGER, serial TEXT, price INTEGER, created_at TEXT)")
db = T.make_db(os.path.join(TMP, "k.db"))
db.execute("INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (1002001, 'Hat', 'Equip', 0, '1')")
STATS = [json.dumps({"STR": {"value": v}, "Remaining Enhancements": {"value": 5}}) for v in (1, 2, 3, 4)]
state = {n: SF.open_state(os.path.join(TMP, n)) for n in ("kept", "anew")}
no, waiting = 0, []
later = waiting.append   # (an order the server hears of after the refresh that read the offer)
ordered = lambda o: ops.execute("INSERT INTO buy_orders VALUES (?, ?, ?, ?)", o)   # noqa: E731


def came(i):
    """A few sales and offers at minute i, and now and then our order for one of the offers."""
    global no
    while waiting:
        ordered(waiting.pop())
    for _ in range(rnd.randint(0, 6)):
        no += 1
        item, stats, serial = rnd.choice((1002000, 1002001)), rnd.choice(STATS), f"{no:010x}{'0' * 6}"
        price = round(1_000_000 * rnd.choice((0.3, 0.9, 1, 1, 1.1, 1.2, 2.5)) * (1 + STATS.index(stats)))
        if rnd.random() < 0.4:
            T.sale(db, i, item, price, seller=f"s{no}", stats=stats, serial=serial)
        else:
            T.listing(db, i, item, price, rnd.choice(("a", "b", f"o{no}")), stats, serial)
            if rnd.random() < 0.3:
                (later if rnd.random() < 0.5 else ordered)((item, serial, price, f"2026-12-01T{i // 60:02d}:{i % 60:02d}:20"))
    if rnd.random() < 0.5:
        T.sale(db, i, 4000000, rnd.randint(90, 130), seller=f"x{no}")


def refresh(n):
    """(the buyers' table, the Fair tab's, the groups, how many copies were worked out) after a refresh of that state."""
    said, out = [], os.path.join(TMP, "out_" + n)
    SF.run(db, state[n], out, log=said.append)
    eq = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"]
    return (eq, T.rows(out), {k: json.loads(g) for k, g in state[n].execute("SELECT key, g FROM grp")},
            int(re.search(r"\(([\d,]+) worked out again", said[-1])[1].replace(",", "")))


def alike(a, b):
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(alike(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(map(alike, a, b))
    return abs(a - b) <= 2e-6 + 1e-12 * abs(a) if isinstance(a, float) and isinstance(b, (int, float)) else a == b


def settled():
    """The kept state's refreshes with nothing new until one works out nothing: that one's (None: not in ten hours)."""
    return next((x for x in (refresh("kept") for _ in range(40)) if not x[3]), None)


bad_eq, bad_fair, bad_grp, done = [], [], [], []
for r in range(40):
    came(r * 15 + rnd.randint(0, 14))
    state["anew"].execute("DELETE FROM meta WHERE k IN ('eq', 'num', 'own_order')")
    a, b = refresh("kept"), refresh("anew")
    bad_eq += [r] * (not alike(a[0], b[0]))
    bad_fair += [r] * (not alike(a[1], b[1]))
    bad_grp += [r] * (not alike(a[2], b[2]))
    done.append((a[3], b[3]))
n = sum(len(v) for v in a[0].values())
checks.append(("forty refreshes, going on from what was kept or from nothing: the same buyers' table", (bad_eq, n), ([], 8)))
checks.append(("... the same Fair tab and the same groups", (bad_fair, bad_grp), ([], [])))
checks.append(("... with less worked out", sum(x for x, _ in done) < sum(y for _, y in done), True))
checks.append(("... every copy's credible low and offers there", (any("cl" in g for v in a[0].values() for g in v.values()), any(g["a"] for v in a[0].values() for g in v.values())), (True, True)))
nums = lambda t: state["kept"].execute(f"SELECT key, q, n, nt, k FROM {t} ORDER BY key").fetchall()   # noqa: E731
got = state["kept"].execute("SELECT num.key, c, t0, pts FROM num JOIN quote USING (key)").fetchall()
checks.append(("the small table has the offers' numbers, how many there are and the oldest", (nums("num") == nums("quote"), [k for k, c, t0, p in got if (c, t0) != (len(json.loads(p)), json.loads(p)[0][0])]), (True, [])))
checks.append(("what a refresh drew nothing from is not worked out, once its fair is at its blend", settled() is not None, True))
T.sale(db, 601, 1002000, 1_050_000, seller="one", stats=STATS[0], serial="f" * 16)
one = refresh("kept")
checks.append(("one copy sold: that one", one[3], 1))
one = settled()
was, SF.rules_now = SF.rules_now, lambda: "other code"
again = refresh("kept")
checks.append(("changed code: every copy once, the same numbers; then none", (again[3], alike(again[0], one[0]), refresh("kept")[3]), (8, True, 0)))
SF.rules_now = was
refresh("kept")
# a refresh by the code before: the run number goes up, a group and its offers are other ones, nothing kept knows
key = f"1002000|{EF.copy_key(STATS[1])}"
st = state["kept"]
SF.set_meta(st, "run", SF.meta(st, "run") + 1)
st.execute("UPDATE quote SET q = 7.0 WHERE key = ?", (key,))
got = refresh("kept")
checks.append(("after a refresh by code without all this: every copy again, by the offers' numbers of then", (got[3], got[0]["1002000"][EF.copy_key(STATS[1])]["q"]), (8, 10_000_000)))
st.execute("DELETE FROM meta WHERE k = 'eq'")   # (the offers' numbers put wrong above: its fair settles on them)
settled()
# a sale timed after the newest scan (a PC's clock ahead)
T.sale(db, 640, 1002001, 2_000_000, seller="late", stats=STATS[1], serial="e" * 16)
db.execute("UPDATE scans SET scanned_at = '2026-12-01T10:05:00' WHERE id = (SELECT MAX(id) FROM scans)")
T.sale(db, 602, 4000000, 100, seller="xx")   # (the newest sale's time is what counts as now with the newest scan's)
got = [refresh("kept")[3], refresh("kept")[3]]
T.listing(db, 660, 4000000, 120, "later", None, None)
checks.append(("a copy sold after the newest scan's time: worked out until a scan is later", (got, settled() is not None), ([1, 1], True)))
# only offered, never sold: the pages' list reads the small table
T.listing(db, 661, 1002001, 5_000_000, "z", json.dumps({"STR": {"value": 9}, "Remaining Enhancements": {"value": 5}}), "d" * 16)
refresh("kept")
got = never_sold.read(st, lambda k: k.split("|", 1)[-1] in {EF.copy_key(s) for s in STATS} or "|" not in k)
checks.append(("never sold: in the pages' list with its one offer", [(k.split("|")[0], round(10 ** q), c) for k, q, _, _, c, _ in got], [("1002001", 5_000_000, 1)]))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(bool(bad))
