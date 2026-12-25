"""The bid lines' update works through only the lines something came in for or that can have moved, and every line comes out the same
(owner, 2026-12-25: "make sure the calculations are done exactly to the logic we want but optimized with least time and
computations needed"; OWNER_DECISIONS 333; level_store.advance, further; buy_level.due).

Forty hours of made-up offers, sales and scrolled copies (a serial seen again with other stats) of six copies of one sword, then 65
nearly quiet ones, an update every 15 minutes, a change of the buy rules on the way, on two stores side by side: one as it runs on the server, the other without its
asks table before every update, so that all of the item's lines are worked through for anything that came in, and at every look:
  - every line the same, point by point
  - far fewer worked through
  - an update by code without the asks table in between: nothing kept from before it is gone by
Ends with "FAILURES: n".

    python tests/test_lines_kept.py
"""
import os
import random
import sqlite3
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import level_store as L  # noqa: E402
import pricing  # noqa: E402

TMP, H, SWORD, rnd, checks = tempfile.mkdtemp(), 3_600_000, 1302010, random.Random(3), []
START = 1_798_300_000_000 // H * H
db = sqlite3.connect(os.path.join(TMP, "m.db"))
db.executescript("""
CREATE TABLE game_items (item_id INTEGER PRIMARY KEY, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, nx_period_days INTEGER, info TEXT, sub_category TEXT,
    untradeable INTEGER, one_of_a_kind INTEGER, max_stack TEXT, req_job INTEGER);
CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, machine TEXT, channel INTEGER, room INTEGER, seller TEXT, seller_id INTEGER, shop_id INTEGER);
CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, position INTEGER, item_id INTEGER, item_name TEXT, price INTEGER, bundle_size INTEGER,
    quantity INTEGER, listed_quantity INTEGER, sold INTEGER, serial TEXT, stats TEXT, expires_at TEXT);
CREATE TABLE sales (id INTEGER PRIMARY KEY, scan_id INTEGER, listing_id INTEGER, item_id INTEGER, item_name TEXT, unit_price REAL, bundle_size INTEGER,
    quantity INTEGER, seen_at TEXT);
CREATE INDEX a ON listings(item_name); CREATE INDEX b ON sales(item_name); CREATE INDEX c ON scans(seller_id, shop_id); CREATE INDEX d ON listings(scan_id);
INSERT INTO game_items (item_id, name, category, item_type, is_cash) VALUES (1302010, 'Sword', 'Equip', 'One-Handed Sword', 0);
""")
STATS = [f'{{"Weapon Attack": {{"value": {20 + i}}}, "Remaining Enhancements": {{"value": 7}}}}' for i in range(6)]
no, copies = 0, []   # copies: [serial, stats, price] of what is offered


def scan(t, copy, seller, sold):
    global no
    no += 1
    iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t / 1000))
    db.execute("INSERT INTO scans VALUES (?, ?, 'pc', 1, 1, ?, ?, ?)", (no, iso, f"s{seller}", seller, no))
    db.execute("INSERT INTO listings VALUES (?, ?, 0, ?, 'Sword', ?, 1, 1, NULL, ?, ?, ?, NULL)", (no, no, SWORD, copy[2], sold, copy[0], STATS[copy[1]]))
    if sold:
        db.execute("INSERT INTO sales VALUES (?, ?, ?, ?, 'Sword', ?, 1, 1, ?)", (no, no, no, SWORD, copy[2], iso))


def came(t0):
    """What the scrapers read in the quarter hour from t0: a new offer, one seen again, sold, or scrolled into another copy type."""
    for t in sorted(t0 + rnd.randrange(900) * 1000 for _ in range(rnd.choice((0, 0, 0, 1, 2)))):
        do = rnd.random()
        if do < 0.5 or not copies:
            c = [f"{rnd.randrange(16 ** 10):010x}", rnd.randrange(6), round(3_000_000 * rnd.choice((0.8, 0.95, 1, 1.05, 1.3)))]
            copies.append(c)
            scan(t, c, no + 1, 0)
        else:
            c = rnd.choice(copies)
            if do > 0.85:
                c[1] = rnd.randrange(6)
            scan(t, c, no + 1, int(do < 0.7))
            if do < 0.7:
                copies.remove(c)
    db.commit()


class Clock:
    now = START

    def __getattr__(self, k):
        return getattr(time, k)

    def time(self):
        return self.now / 1000


def update(name, s):
    """The lines worked through in an update of the store."""
    said = []
    L.update(db, s, None, None, {}, 0.0, said.append)
    return next(int(m.split(" of ")[0]) for m in said if "lines gone on with" in m)


L.time = Clock()
for i in range(12):
    scan(START - (30 - 2 * i) * H, [f"{i:010x}", i % 6, 3_000_000 + 10_000 * i], i + 1, 1)
db.commit()
S = {n: L.open_store(os.path.join(TMP, n + ".db")) for n in ("kept", "all")}
done, bad, cap = {"kept": 0, "all": 0}, [], pricing.KINDS["Equipment"]["cap"]
rules, at0 = L.rules_now, []
PAIR = [["f" * 10, 0, 2_450_000], ["e" * 10, 0, 2_500_000]]   # (two offers a little under the fair: together the credible low)
DEAR = [[f"d{i:09x}", 0, 3_300_000] for i in range(12)]        # (and enough dearer ones that the pair doesn't move the offers' median)
for q in range(1, 421):
    if q <= 160:
        came(L.time.now)
    elif q == 280:   # (after 30 quiet hours in which every offer grew too old)
        for i, c in enumerate(PAIR + DEAR):
            scan(L.time.now + i * 1000, c, 9000 + i, 0)
    elif q == 300:   # (one of them scrolled into another copy type: the other alone is no credible low; then quiet until it is a day old)
        scan(L.time.now, [PAIR[1][0], 5, PAIR[1][2]], 9100, 0)
    db.commit()
    L.time.now += 15 * 60_000
    if q == 80:
        pricing.KINDS["Equipment"]["cap"], L.rules_now = cap * 0.8, lambda: "other"
    if q == 120:   # (as code without the table leaves it: its lines gone on with, the table as it was)
        kept = S["kept"].execute("SELECT * FROM asks").fetchall()
        S["kept"].execute("DELETE FROM asks")
        update("kept", S["kept"])
        S["kept"].execute("DELETE FROM asks")
        S["kept"].executemany("INSERT INTO asks VALUES (?, ?, ?)", [(k, "", 9 * 10 ** 15) for k, *_ in kept])
        L.set_meta(S["kept"], "asks", 1)
        update("all", S["all"])
        came(L.time.now)
        L.time.now += 15 * 60_000
    S["all"].execute("DELETE FROM asks")
    for n, s in S.items():
        done[n] += update(n, s)
    keys = [k for k, in S["all"].execute("SELECT key FROM at ORDER BY key")]
    now = lambda s, k: (L.points(s, k) or [[None] * 6])[-1]   # noqa: E731
    if [now(S["kept"], k) for k in keys] != [now(S["all"], k) for k in keys]:
        bad.append(q)
    at0.append(now(S["all"], keys[0])[1])
lines = {n: {k: L.points(s, k) for k, in s.execute("SELECT key FROM at")} for n, s in S.items()}
checks.append(("every line the same after each of 420 updates", (bad, lines["kept"] == lines["all"], len(lines["all"])), ([], True, 6)))
checks.append(("... two offers under the fair lower a copy's bid, until one of them is another copy type", (at0[290] < at0[278], at0[302] > at0[290]), (True, True)))
checks.append(("... lines that moved: over a hundred points", sum(map(len, lines["all"].values())) > 100, True))
checks.append((f"... {done['kept']} worked through, not {done['all']}", done["kept"] < 0.5 * done["all"], True))
pricing.KINDS["Equipment"]["cap"], L.rules_now = cap, rules

wrong = 0
for name, got, want in checks:
    ok = got == want
    wrong += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", wrong)
sys.exit(bool(wrong))
