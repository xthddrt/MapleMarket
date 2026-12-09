"""The lowest other offers over time (low_history.py; owner, 2026-12-09: "for each point in time there are 3 more
additional metrics which is lowest ask right now, lowest ask in the last 30min and lowest ask in the last 60min. and we
can build off that"; later that day "lets remove the 10min, lets just keep 30min and 60min"): the server's 10-minute snapshots of low_offers.Store in their own SQLite file. A row only when a
key's numbers changed, a closing row when its offers leave, the snapshot times kept (a gap is the server down), a
restart that reads its last rows back, the keep times (items 30 days, equipment copies 7), and the numbers at a point in
time read back equal to what the store answered then.
Offline: a temp file, made-up offers. Prints each check and ends with "FAILURES: n"."""
import os
import sqlite3
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import low_history as LH  # noqa: E402
import low_offers  # noqa: E402

checks = []
TMP = tempfile.mkdtemp(prefix="mm_lowhist_")
P = os.path.join(TMP, "low_history.db")
NONE = (None, 0)
ITEM, COPY = "2070005", "1002000|[[], 7]"
T0 = 1_800_000_000


def count(path=P, table="low"):
    db = sqlite3.connect(path)
    try:
        return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        db.close()


checks.append(("no file yet: nothing to read, nothing known", (LH.read(P, ITEM), LH.ticks(P), LH.at(P, ITEM, T0)), ([], [], None)))
h = LH.open(P)
s1 = {ITEM: ((15_555_555.0, 2), (15_100_000.0, 3)), COPY: ((1_200_000.0, 1), (1_200_000.0, 1)), "9": (NONE, NONE)}
checks.append(("the first snapshot: a row for every key with an offer (a key without one in any window: none)",
               (LH.write(h, T0, s1), count()), (2, 2)))
checks.append(("the same numbers 10 minutes on: nothing written, the snapshot's time kept",
               (LH.write(h, T0 + 600.7, s1), count(), LH.ticks(P)), (0, 2, [(T0, 2, 2), (T0 + 600, 2, 0)])))
s3 = {ITEM: ((15_400_000.0, 3), (15_100_000.0, 4)), COPY: s1[COPY]}
checks.append(("one key's numbers changed: its row alone", (LH.write(h, T0 + 1200, s3), LH.read(P, COPY)),
               (1, [(T0, 1_200_000, 1, 1_200_000, 1)])))
s4 = {ITEM: s3[ITEM]}
checks.append(("a key's last offer left the 60 minutes: one closing row, no price and 0 offers",
               (LH.write(h, T0 + 1800, s4), LH.read(P, COPY)[-1]), (1, (T0 + 1800, None, 0, None, 0))))
checks.append(("and nothing more for it after that", LH.write(h, T0 + 2400, s4), 0))
checks.append(("a key reported with no offer in any window is closed the same way",
               (LH.write(h, T0 + 3000, {ITEM: (NONE, NONE)}), LH.read(P, ITEM)[-1][1:]), (1, (None, 0, None, 0))))
checks.append(("it comes back: a row again", (LH.write(h, T0 + 3600, s1), len(LH.read(P, ITEM)), len(LH.read(P, COPY))), (2, 4, 3)))
checks.append(("read: oldest first, from a time on; a key never seen: nothing",
               ([r[0] - T0 for r in LH.read(P, ITEM)], [r[0] - T0 for r in LH.read(P, ITEM, T0 + 1300)], LH.read(P, "nope")),
               ([0, 1200, 3000, 3600], [3000, 3600], [])))

# ---- the numbers at a point in time
checks.append(("at a time between two snapshots: the earlier snapshot's numbers",
               LH.at(P, ITEM, T0 + 900), (T0 + 600, 15_555_555, 2, 15_100_000, 3)))
checks.append(("at a snapshot's own second: that snapshot", LH.at(P, ITEM, T0 + 1200), (T0 + 1200, 15_400_000, 3, 15_100_000, 4)))
checks.append(("while it had no offer: no prices, 0 offers (known, not missing)", LH.at(P, COPY, T0 + 2500), (T0 + 2400,) + LH.GONE))
checks.append(("a key never seen, at a time with a snapshot: no offers", LH.at(P, "nope", T0 + 100), (T0,) + LH.GONE))
checks.append(("before the first snapshot, or over 20 minutes after the last one (the server down): not known",
               (LH.at(P, ITEM, T0 - 1), LH.at(P, ITEM, T0 + 3600 + 1200), LH.at(P, ITEM, T0 + 3600 + 1201)),
               (None, (T0 + 3600, 15_555_555, 2, 15_100_000, 3), None)))

# ---- a price each with a fraction (a stack sold whole), whole prices as whole numbers
LH.write(h, T0 + 4200, {**s1, "4000019": ((33.3333333, 2), (33.3333333, 2))})
checks.append(("a stack's price each keeps its fraction, a whole price is a whole number",
               (LH.read(P, "4000019")[-1][1], [type(x).__name__ for x in LH.read(P, ITEM)[-1][1:3]]), (33.3333, ["int", "int"])))

# ---- a restart: the last rows read back, only what changed written, what left closed; the gap shows in the ticks
h.close()
h = LH.open(P)
before = count()
s9 = {ITEM: s1[ITEM], "4000019": ((40.0, 1), (40.0, 1))}   # (the copy's offer left while the server was away)
checks.append(("after a restart: unchanged keys not written again, a changed one and a closing row for what left",
               (LH.write(h, T0 + 9000, s9), count() - before, LH.read(P, COPY)[-1], LH.read(P, "4000019")[-1][1:3]),
               (2, 2, (T0 + 9000, None, 0, None, 0), (40, 1))))
checks.append(("the time the server was away is a gap in the snapshot times: not known, never 'unchanged'",
               (LH.at(P, ITEM, T0 + 6000), [t - T0 for t, _, _ in LH.ticks(P, T0 + 4000)]), (None, [4200, 9000])))
checks.append(("a second write in the same second replaces the first, no error", (LH.write(h, T0 + 9000.9, {ITEM: s3[ITEM]}),
               len([r for r in LH.read(P, ITEM) if r[0] == T0 + 9000])), (2, 1)))

# ---- numbers standing unchanged: written again after a day, so the keep times never cut a live key's only row
h.close()
os.remove(P)
for ext in ("-wal", "-shm"):
    if os.path.exists(P + ext):
        os.remove(P + ext)
h = LH.open(P)
still = {ITEM: s1[ITEM], COPY: s1[COPY]}
wrote = [LH.write(h, T0 + i * 600, still) for i in range(0, 146)]   # (a day and 10 minutes of snapshots)
checks.append(("unchanged for a day: one row at first, nothing for a day, then each key once again",
               (wrote[0], sum(wrote[1:144]), wrote[144], wrote[145]), (2, 0, 2, 0)))
day = LH.DAY
for d in range(2, 41):   # (40 days, a snapshot a day is enough here: each rewrites both keys)
    LH.write(h, T0 + d * day, still)
now = T0 + 40 * day
checks.append(("the keep times: an item's rows 30 days, an equipment copy's 7, and both still have their current numbers",
               (min(r[0] for r in LH.read(P, ITEM)) >= now - 30 * day - day, min(r[0] for r in LH.read(P, COPY)) >= now - 7 * day - day,
                len(LH.read(P, ITEM)) in (30, 31), len(LH.read(P, COPY)) in (7, 8), LH.at(P, ITEM, now)[1], LH.at(P, COPY, now)[1]),
               (True, True, True, True, 15_555_555, 1_200_000)))
LH.write(h, now + 600, {ITEM: s1[ITEM]})          # (the copy's offers leave for good)
LH.write(h, now + 9 * day, {ITEM: s1[ITEM]})
checks.append(("a key whose rows are all past their keep time is dropped with them; the others keep their numbers",
               (LH.read(P, COPY), count(table="k"), LH.at(P, ITEM, now + 9 * day)[1]), ([], 1, 15_555_555)))
checks.append(("a new key after that gets its own number (never a live key's)",
               (LH.write(h, now + 9 * day + 600, {ITEM: s1[ITEM], "77": s1[COPY]}), LH.read(P, "77")[-1][1], LH.read(P, ITEM)[-1][1]),
               (1, 1_200_000, 15_555_555)))
checks.append(("the snapshot times are kept 30 days too", min(t for t, _, _ in LH.ticks(P)) >= now + 9 * day - 30 * day, True))

# ---- an error while writing leaves file and handle as they were
h.close()
h = LH.open(P)
rows_before, last_before, ids_before = count(), dict(h.last), dict(h.ids)
try:
    LH.write(h, now + 10 * day, {ITEM: s3[ITEM], "bad": (("x", 1), NONE)})   # (a snapshot that is not one)
    raised = False
except (ValueError, TypeError):
    raised = True
checks.append(("a snapshot that can't be written: an error, and nothing half-written; the next one writes as usual (the "
               "item's change and the closing row of the other key)",
               (raised, count() - rows_before, h.last == last_before, h.ids == ids_before, LH.write(h, now + 10 * day, {ITEM: s3[ITEM]})),
               (True, 0, True, True, 2)))
h.close()

# ---- the server's own store: its snapshot written, and the numbers read back are what it answered then
P2 = os.path.join(TMP, "from_store.db")
S, NOW = low_offers.Store(), 1_800_000_000_000
hat = {"Remaining Enhancements": {"value": 7}}
S.add_scan(NOW - 50 * 60_000, 1, "Old", [{"item_id": 2070005, "price": 15_100_000, "bundle_size": 1, "sold": 0}])
S.add_scan(NOW - 20 * 60_000, 2, "Rival", [{"item_id": 2070005, "price": 15_555_555, "bundle_size": 1, "sold": 0},
                                           {"item_id": 4000019, "price": 100, "bundle_size": 3, "sold": 0},
                                           {"item_id": 1002000, "price": 1_200_000, "bundle_size": 1, "sold": 0, "stats": hat}], equip={1002000})
S.add_scan(NOW - 5 * 60_000, 3, "Brahma", [{"item_id": 2070005, "price": 1, "bundle_size": 1, "sold": 0}])   # (ours: never an offer)
hat_key = low_offers.key_of(1002000, hat, True)
got = {}


def server_thread():   # (as central_server.lows_loop: opened and written in one thread, the time a float of seconds)
    hh = LH.open(P2)
    got["rows"] = LH.write(hh, NOW / 1000 + 0.25, S.snapshot(NOW))
    got["later"] = LH.write(hh, NOW / 1000 + 600.25, S.snapshot(NOW + 600_000))
    hh.close()


th = threading.Thread(target=server_thread)
th.start()
th.join()


def same(key, at_ms):
    a, l = LH.at(P2, key, at_ms / 1000 + 1), S.lows(key, at_ms)
    return a is not None and [[a[1], a[2]] if a[2] else None, [a[3], a[4]] if a[4] else None] == \
        [[round(x[0], 4), x[1]] if x else None for x in (l["30"], l["60"])]


checks.append(("written in the server's thread, read from another: the store's snapshot, a row per key",
               (got["rows"], sorted(k for k in (str(2070005), str(4000019), hat_key) if LH.read(P2, k))),
               (3, sorted([str(2070005), str(4000019), hat_key]))))
checks.append(("the numbers read back at that time are the store's own answer then (item, stack, equipment copy)",
               (same("2070005", NOW), same("4000019", NOW), same(hat_key, NOW)), (True, True, True)))
checks.append(("our own store's offer (1 meso) is in no number", LH.at(P2, "2070005", NOW / 1000 + 1)[1:], (15_555_555, 1, 15_100_000, 2)))
checks.append(("10 minutes on: the 50-minute-old offer has left the hour, the 20-minute-old ones (now 30 minutes old to the "
               "second) the 30 minutes, as the store itself answers then",
               (got["later"], LH.at(P2, "2070005", NOW / 1000 + 601)[1:], same("2070005", NOW + 600_000), same(hat_key, NOW + 600_000),
                same("4000019", NOW + 600_000)), (3, (None, 0, 15_555_555, 1), True, True, True)))

# ---- size: unchanged keys cost nothing
P3 = os.path.join(TMP, "size.db")
h = LH.open(P3)
big = {f"{1_000_000 + i}|[[['STR', {i % 9}]], 7]": ((500_000.0 + i, 1), (500_000.0 + i, 2)) for i in range(20_000)}
n1 = LH.write(h, T0, big)
n2 = LH.write(h, T0 + 600, big)
big2 = dict(big)
for i in range(0, 20_000, 100):
    big2[f"{1_000_000 + i}|[[['STR', {i % 9}]], 7]"] = ((499_000.0, 2), (499_000.0, 3))
n3 = LH.write(h, T0 + 1200, big2)
h.close()
h = LH.open(P3)   # (and the restart's read-back of 20,000 keys)
n4 = LH.write(h, T0 + 1800, big2)
h.close()
checks.append(("20,000 equipment keys: all once, then only the 200 that changed, and none again after a restart",
               (n1, n2, n3, n4, count(P3)), (20_000, 0, 200, 0, 20_200)))
P4 = os.path.join(TMP, "rows.db")
h = LH.open(P4)
for i in range(400):   # (100 keys whose numbers change at every snapshot: 40,000 rows)
    LH.write(h, T0 + i * 600, {f"{1_000_000 + j}|[[['STR', {j % 9}]], 7]": ((500_000.0 + i + j, 1), (480_000.0 + i, 2)) for j in range(100)})
h.close()
per_row = os.path.getsize(P4) / count(P4)
checks.append((f"a row costs under 28 bytes, the size estimate's figure with the 10-minute number in (here {per_row:.1f})",
               (count(P4), per_row < 28), (40_000, True)))
try:
    hh = LH.open(os.path.join(TMP, "three.db"))
    LH.write(hh, T0, {ITEM: (NONE, (1.0, 1), (1.0, 1))})
    three = "written"
except ValueError as e:
    three = str(e)
checks.append(("a snapshot of three windows (a server on other code than this file): refused whole, said why",
               (three, count(os.path.join(TMP, "three.db"))), ("a snapshot of 3 windows, not the 30 and 60 minutes", 0)))

fails = 0
for name, got_, want in checks:
    ok = got_ == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got_!r}, want {want!r}"))
print(f"FAILURES: {fails}")
