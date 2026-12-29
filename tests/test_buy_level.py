"""Our buy level, now and over the past (owner, 2026-12-15): the lines level_store makes from a database and goes on with
after each refresh, /api/buy-level and /api/buy-level/now (central_server), the Variants list's column. Each level is held
against the rules' own answers (pricing.bid, pricing.units, equip_feed.decide_key).
Offline: a temp server database. Prints each check and ends with "FAILURES: n"."""
import json
import math
import os
import sqlite3
import sys
import tempfile
import time
from conclude import conclude

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_buylevel_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import buy_level  # noqa: E402
import central_server as cs  # noqa: E402
import equip_feed  # noqa: E402
import fair_formula as F  # noqa: E402
import level_store  # noqa: E402
import low_offers  # noqa: E402
import pricing  # noqa: E402
import sales  # noqa: E402
import trade_items  # noqa: E402
import variants  # noqa: E402

checks = []
near = lambda a, b: a is not None and abs(a - b) <= 1 + 1e-3 * abs(b)   # noqa: E731
H, NOW = 3600_000, int(time.time() * 1000)
buy_level.SHARE_FROM = NOW - int(28.8 * H)   # (OWNER_DECISIONS 302's start, here between the copy's second and third
#                                              sales: 30, 29 and 28 hours ago)
open(cs.LOW_LINE_ON, "w").close()   # (the buy line's switch, as on the server)
db = cs.DB = cs.open_db()
sales.ensure_table(db)
cs.ensure_web_changes(db)
db.execute("CREATE TABLE game_items (item_id INTEGER PRIMARY KEY, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, nx_period_days INTEGER, info TEXT, sub_category TEXT, untradeable INTEGER, req_job INTEGER)")
SCROLL, SWORD, CHEAP = 2040800, 1302010, 2048005
assert not trade_items.not_traded(SCROLL) and not trade_items.not_traded(CHEAP) and SWORD not in equip_feed.excluded()
db.executemany("INSERT INTO game_items VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL)", [(SWORD, "Sword", "Equip", "One-Handed Sword", 0),
               (SCROLL, "Scroll for Gloves", "Use", "Scroll", 0), (CHEAP, "Cheap Scroll", "Use", "Scroll", 0)])
db.execute("UPDATE game_items SET req_job = 1 WHERE item_id = ?", (SWORD,))   # (warriors')
NAME = {SWORD: "Sword", SCROLL: "Scroll for Gloves", CHEAP: "Cheap Scroll"}
iso = lambda ms: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000))   # noqa: E731
at = lambda h: NOW - int(h * H)   # (hours ago)                                  # noqa: E731
A = '{"Type": "Sword", "STR": {"value": 1}, "Weapon Attack": {"value": 20}, "Remaining Enhancements": {"value": 7}}'
B = A.replace('"value": 20', '"value": 21')
CK = equip_feed.copy_key(A)
n = [0]


def scan(h, who, item, price, sold=0, stats=None, serial=None, shop=None):
    """One shop read h hours ago with one listing in it; sold: seen sold there."""
    n[0] += 1
    k = n[0]
    db.execute("INSERT INTO scans (id, scanned_at, channel, room, seller, seller_id, shop_id) VALUES (?, ?, 1, 1, ?, ?, ?)",
               (k, iso(at(h)), who, sum(map(ord, who)), shop or k))
    db.execute("INSERT INTO listings (id, scan_id, position, item_name, item_id, price, bundle_size, quantity, sold, stats, serial) VALUES (?, ?, 0, ?, ?, ?, 1, 1, ?, ?, ?)",
               (k, k, NAME[item], item, price, sold, stats, serial))
    if sold:
        db.execute("INSERT INTO sales (kind, quantity, unit_price, bundle_size, item_name, item_id, seen_at, scan_id, listing_id) VALUES ('sold', 1, ?, 1, ?, ?, ?, ?, ?)",
                   (price, NAME[item], item, iso(at(h)), k, k))


for i in range(6):
    scan(40 - i, f"s{i}", SCROLL, 1_000_000, 1)
    scan(40 - i, f"t{i}", CHEAP, 9_000, 1)
    scan(34 - i, f"q{i}", SCROLL, 1_100_000)                           # (offers enough that one more moves their median little)
scan(20, "Low", SCROLL, 900_000)                                       # the hour's lowest other offer: the buy line
scan(10, "Bargain", SCROLL, 300_000)                                   # one today's rules buy: no line under the rest
for i in range(3):
    scan(30 - i, f"e{i}", SWORD, 3_000_000, 1, A, f"00{i}")
scan(5, "Dear", SWORD, 1_000_000, 0, A, "0aa")
scan(4.5, "Dear", SWORD, 1_000_000, 0, B, "0aa")                       # the same copy, scrolled: another variant now
db.commit()
ro = lambda: sqlite3.connect(f"file:{cs.DB_PATH}?mode=ro", uri=True)   # noqa: E731


def level(pts, hours_ago):
    """The line's point in force that many hours ago."""
    return [p for p in pts if p[0] <= at(hours_ago)][-1]


class Clock:
    """level_store's time: hours ago."""
    def __init__(self):
        self.h = 0.0

    def __getattr__(self, k):
        return getattr(time, k)

    def time(self):
        return at(self.h) / 1000


def refreshed(s, hours_ago, rows=None, again=False):
    """One update of a store as after a refresh that many hours ago; returns its log."""
    level_store.time.h, log = hours_ago, []
    level_store.update(ro(), s, None, None, rows or {}, 0.0, log.append, again)
    return log


# ---------- the past, made once ----------
level_store.time, tops = Clock(), level_store.tops
S = level_store.open_store(os.path.join(TMP, "a.db"))
refreshed(S, 0)
h = level_store.points(S, str(SCROLL))
K = pricing.KINDS["Scroll"]
checks.append(("under the minimum number of sales: no level, and the reason", level(h, 36.5)[1:3], [0, "sales"]))
got = level(h, 20.2)
checks.append(("the level is pricing.bid on the fair and N of that moment",
               (got[2], near(got[1], pricing.bid("Scroll", 1_000_000, got[4], fair=1_000_000))), ("cap", True)))
checks.append(("... its chance N x fair / (N x fair + 250k), N falling by half a day", got[4] < 1 and got[4] > 0.85, True))
got = level(h, 19.5)
checks.append(("another seller's offer: the buy line under it for the hour", (got[2], got[1]) if got[2] == "line" else ("cap", got[1] <= 900_000),
               ("line", round(pricing.BUY_LINE * 900_000)) if pricing.BUY_LINE * 900_000 < level(h, 20.2)[1] else ("cap", True)))
checks.append(("... and gone after it", level(h, 18.5)[2], "cap"))
checks.append(("an offer today's rules buy is ours at once: no line under the rest", (level(h, 9.8)[2], level(h, 9.8)[1] > 500_000), ("cap", True)))
checks.append(("points in time order, from the first sale on", ([p[0] for p in h] == sorted(p[0] for p in h), 0 <= h[0][0] - at(40) <= buy_level.STEP), (True, True)))
# the same past with the two cheapest offers in a shop of ours: the same line (OWNER_DECISIONS 251: our offers as anyone's),
# but that we never buy from it: the one bargain stays another's here
twin = sqlite3.connect(os.path.join(TMP, "twin.db"))
db.backup(twin)
twin.execute("UPDATE scans SET seller = ? WHERE seller IN ('Low', 'Dear')", (trade_items.OUR_SELLERS[0],))
twin.commit()
S2 = level_store.open_store(os.path.join(TMP, "a2.db"))
level_store.time.h = 0
level_store.update(twin, S2, None, None, {}, 0.0, lambda m: None, False)
keys = [k for k, in S.execute("SELECT key FROM at ORDER BY key")]
checks.append(("an offer in our own store moves the line as another's does, every item and copy",
               [(k, level_store.points(S2, k) == level_store.points(S, k)) for k in keys], [(k, True) for k in keys]))
rule = buy_level.rule_of("Scroll")
checks.append(("the rule's numbers for the page's words", (rule["cap"], rule["min_profit"], rule["line"]), (K["cap"], K["min_profit"], pricing.BUY_LINE)))
checks.append(("too cheap to bring the minimum profit: no line, its sales counted", (level_store.points(S, str(CHEAP)),
               S.execute("SELECT n, top FROM few WHERE key = ?", (str(CHEAP),)).fetchone()), (None, (6, 9000.0))))
checks.append(("no such item", level_store.points(S, "999"), None))
key = f"{SWORD}|{CK}"
h = level_store.points(S, key)
got = level(h, 29.5)
checks.append(("a copy of 1 identical sale before the rule of 1/3 and 2/3 (buy_level.SHARE_FROM): no level, its fair drawn",
               (got[1:3], got[5]), ([0, "sales"], 3_000_000)))
got = level(h, 28.5)
checks.append(("... 2 from it: 3/4 of the bid (OWNER_DECISIONS 308; 2/3 by 302)", (got[2], near(got[1], pricing.bid("Equipment", got[3], got[4]) * 3 / 4)), ("cap 3/4", True)))
checks.append(("... then 3: the whole of it", (level(h, 27.5)[1] > 1_000_000, level(h, 27.5)[2]), (True, "cap")))
m, _ = level_store.pickle.loads(level_store.zlib.decompress(S.execute("SELECT state FROM lv WHERE key = ?", (key,)).fetchone()[0]))
checks.append(("a copy seen again with other stats is no offer of this variant any more", list(m.asks), []))

# ---------- ... and gone on with after each refresh ----------
WHOLE = {k: level_store.points(S, k) for (k,) in S.execute("SELECT key FROM at")}
checks.append(("a line for each thing that can be bought", sorted(WHOLE), sorted([str(SCROLL), key])))


def same(a, b, since):
    """The moments (each half hour from `since` hours ago) two lines differ at by more than 0.1%, or in why."""
    return [x for x in (since - i / 2 for i in range(int(since * 2) - 1)) if not near(level(a, x)[1], level(b, x)[1]) or level(a, x)[2] != level(b, x)[2]]


def as_of(hours_ago):
    """The database as it was then: the last ids known."""
    t = iso(at(hours_ago))
    level_store.tops = lambda d: tuple(d.execute(f"SELECT COALESCE(MAX(x.id), 0) FROM {x} x JOIN scans c ON c.id = x.scan_id WHERE c.scanned_at <= ?", (t,)).fetchone()[0]
                                       for x in ("listings", "sales"))


db.execute("UPDATE listings SET id = id")
order = [i for (i,) in db.execute("SELECT id FROM scans ORDER BY scanned_at, id")]   # (numbered as they came in, as on the server)
for tab, col in (("scans", "id"), ("listings", "id"), ("listings", "scan_id"), ("sales", "scan_id"), ("sales", "listing_id")):
    db.executemany(f"UPDATE {tab} SET {col} = ? WHERE {col} = ?", [(-n - 1, i) for n, i in enumerate(order)])
    db.execute(f"UPDATE {tab} SET {col} = -{col} WHERE {col} < 0")
order = [i for (i,) in db.execute("SELECT id FROM sales ORDER BY scan_id")]
db.executemany("UPDATE sales SET id = ? WHERE id = ?", [(-n - 1, i) for n, i in enumerate(order)])
db.execute("UPDATE sales SET id = -id")
db.commit()
T = level_store.open_store(os.path.join(TMP, "b.db"))
level_store.CHUNK = 7   # (whole chunks packed on the way, the newest read from the database)
for i in range(4 * 39):
    as_of(38.9 - i / 4)
    refreshed(T, 38.9 - i / 4)
checks.append(("gone on with every 15 minutes: the same lines as made whole", {k: same(v, level_store.points(T, k) or [[0, 0, "", 0, 0]], 24) for k, v in WHOLE.items()},
               {k: [] for k in WHOLE}))
checks.append(("... one made when its third sale came", T.execute("SELECT COUNT(*) FROM at WHERE key = ?", (key,)).fetchone()[0], 1))
checks.append(("... its chunks packed", T.execute("SELECT COUNT(DISTINCT upto) FROM li").fetchone()[0] > 1, True))
level_store.tops = tops
refreshed(T, 0.1)
got = refreshed(T, 0.05)[0]
checks.append(("nothing came in: no line worked on", got.split(" lines")[0], "0 of 2"))

# a new rule: from here on, on every line; the past as it was drawn
before = {k: level_store.points(T, k) for k in WHOLE}
cap, low = pricing.KINDS["Scroll"]["cap"], level_store.rules_now
pricing.KINDS["Scroll"]["cap"], level_store.rules_now = cap / 2, lambda: "new"
log = refreshed(T, 0)
after = level_store.points(T, str(SCROLL))
checks.append(("a new rule is in the line from the next refresh on", near(after[-1][1], before[str(SCROLL)][-1][1] / 2) and after[-1][0] >= at(0.05) - 1, True))
checks.append(("... the past as it was drawn", after[:len(before[str(SCROLL)])], before[str(SCROLL)]))
checks.append(("... every line looked at, and written down when", (log[0].split(" lines")[0], level_store.meta(T, "rules")[-1]), ("2 of 2", [at(0), "new"])))
refreshed(T, 0, again=True)
checks.append(("... the whole past by it only when told to", near(level(level_store.points(T, str(SCROLL)), 20.2)[1], level(WHOLE[str(SCROLL)], 20.2)[1] / 2), True))
pricing.KINDS["Scroll"]["cap"], level_store.rules_now = cap, low

# another shape of the kept state: worked out again, the points drawn so far staying
shape, level_store.STATE = level_store.STATE, "other"
scan(0.01, "late", SCROLL, 1_000_000, 1)
db.commit()
refreshed(S, 0)
got = level_store.points(S, str(SCROLL))
checks.append(("another shape of the state: the points drawn stay", got[:len(WHOLE[str(SCROLL)])], WHOLE[str(SCROLL)]))
level_store.STATE = shape
refreshed(S, 0)

# the sales numbered again (sales_fair.anchor): the lines go on from the same sale
db.execute("UPDATE sales SET id = id + 1000")
db.commit()
log = refreshed(S, 0)
checks.append(("the sales numbered again: gone on from the same one", (log[0].startswith("the sales were numbered again"), " 0 sales" in log[1],
               level_store.points(S, str(SCROLL)) == got), (True, True, True)))

# an NX item all of whose sales so far came under another id of its name
CAT, CAT2 = 1007430, 1007003
db.executemany("INSERT INTO game_items VALUES (?, 'Cat Hat', 'Equip', 'Hat', 1, NULL, NULL, NULL, NULL, NULL)", [(CAT,), (CAT2,)])
NAME.update({CAT: "Cat Hat", CAT2: "Cat Hat"})
for i in range(5):
    scan(0.02, f"c{i}", CAT2, 2_000_000, 1)
db.commit()
old, trade_items.buy_ids = trade_items.buy_ids, lambda d: {SCROLL, CHEAP, CAT, CAT2}
refreshed(S, 0, {CAT: {"item_id": CAT}})
got = [level_store.points(S, str(k)) for k in (CAT, CAT2)]
checks.append(("an NX item sold under another id of its name: the same line for both", (got[0] is not None, got[0] == got[1]), (True, True)))
trade_items.buy_ids = old
for x in ("sales", "listings", "scans"):
    db.execute(f"DELETE FROM {x} WHERE {'id' if x == 'scans' else 'scan_id'} > ?", (n[0] - 5,))
db.execute("DELETE FROM game_items WHERE item_id IN (?, ?)", (CAT, CAT2))
db.commit()

# sales that come in late (our ledgers', own_sales.py): each counts at its own time, not as the newest; and the lines they had
# bent before that (level_store.LATE): worked out again from then on, the points before it staying
LAST = n[0]
for i in range(3):
    scan(39.5 - i / 10, f"o{i}", SCROLL, 400_000, 1)
db.execute("UPDATE scans SET source = 'own' WHERE id > ?", (LAST,))
db.commit()
for x in ("late.db", "bent.db"):
    S.execute("VACUUM INTO ?", (os.path.join(TMP, x),))
U, G, V = (level_store.open_store(os.path.join(TMP, x)) for x in ("whole.db", "late.db", "bent.db"))
for x in (G, V):   # (kept as "other" by the check above: gone on with from here, not made whole)
    x.execute("UPDATE lv SET shape = ?", (level_store.STATE,))
drawn = level_store.points(S, str(SCROLL))
refreshed(U, -1)                                                         # (an hour on; made whole: every sale in time order)
refreshed(G, -1)
now_ = lambda s: level_store.points(s, str(SCROLL))[-1]   # noqa: E731
checks.append(("old sales that come in late count at their own time: the line as made whole", (near(now_(G)[1], now_(U)[1]), now_(U)[1] > 600_000), (True, True)))
right = buy_level.Group.sale


def last(self, t, price, seller, serial, slot=None):
    """Group.sale as it was: a late sale put last."""
    right(self, t, price, seller, serial, slot)
    self.s.append(self.s.pop(next(i for i, r in enumerate(self.s) if r[4] == t and r[2] == seller)))
    self._s = None


buy_level.Group.sale = last
refreshed(V, -1)
buy_level.Group.sale = right
checks.append(("... put last they bent it", now_(V)[1] < 400_000, True))
level_store.LATE = at(0)
V.execute("DELETE FROM meta WHERE k = 'late'")
log = refreshed(V, -1.1)
got = level_store.points(V, str(SCROLL))
checks.append(("... worked out again from then on, the points before it as drawn, once", (near(got[-1][1], now_(U)[1]), [p for p in got if p[0] < level_store.LATE],
               "1 lines of 1 items" in log[-1], level_store.meta(V, "late"), len(refreshed(V, -1.2))), (True, [p for p in drawn if p[0] < level_store.LATE], True, [], 1)))
for x in ("sales", "listings", "scans"):
    db.execute(f"DELETE FROM {x} WHERE {'id' if x == 'scans' else 'scan_id'} > ?", (LAST,))
db.commit()


# the owner's held items: their line the formula's, as any item's (owner, 2026-12-21; OWNER_DECISIONS 307); one drawn by the
# hold rule before (buy_level.held_level, why "held"): put right once by level_store.held
rules0, formula = level_store.rules_now, buy_level.item_level
W, Wp = (level_store.open_store(os.path.join(TMP, x)) for x in ("held.db", "held_plain.db"))
refreshed(W, 2)
trade_items.HOLD_IDS[SCROLL] = NAME[SCROLL]
buy_level.item_level = lambda row, low=None, at_ms=None: (buy_level.held_level(row["item_id"], pricing.row_blend(row))   # noqa: E731
                                                          if trade_items.held_key(row.get("item_id")) else formula(row, low, at_ms))
level_store.rules_now = lambda: "held then"
refreshed(W, 1)
bent = level_store.points(W, str(SCROLL))
buy_level.item_level, level_store.rules_now = formula, rules0
checks.append(("a held item's line as the hold rule drew it (the case to put right)", any(p[2] == "held" for p in bent), True))
first = next(p[0] for p in bent if p[2] == "held")
W.execute("DELETE FROM meta WHERE k = 'held'")
log = refreshed(W, 0.9)
got = level_store.points(W, str(SCROLL))
refreshed(Wp, 0.9)
checks.append(("... worked out again by the formula from its first held point on, the points before as drawn, once",
               ([p for p in got if p[2] == "held"], [p for p in got if p[0] < first] == [p for p in bent if p[0] < first],
                any("1 lines of 1 items" in x for x in log), level_store.meta(W, "held"), len(refreshed(W, 0.8)) < 3),
               ([], True, True, [], True)))
checks.append(("... from there on the same line as one the formula drew all along",
               (same(level_store.points(Wp, str(SCROLL)), got, (NOW - first) / H), level(got, 0.9)[1:3] == level(level_store.points(Wp, str(SCROLL)), 0.9)[1:3]),
               ([], True)))
trade_items.HOLD_IDS.pop(SCROLL)

# something we stop buying: no line from there on
old, trade_items.buy_ids = trade_items.buy_ids, lambda d: {CHEAP}
level_store.rules_now = lambda: "none of it"
refreshed(S, 0)
checks.append(("not bought any more: no line from here on", level_store.points(S, str(SCROLL))[-1][1:3], [0, "never"]))
trade_items.buy_ids, level_store.rules_now = old, low
for x in ("sales", "listings", "scans"):   # (takes nothing out: the late sale is LAST - 5)
    db.execute(f"DELETE FROM {x} WHERE {'id' if x == 'scans' else 'scan_id'} = ?", (n[0] - 5,))
db.commit()

# ---------- now: the server's own prices and the hour's offers ----------
scroll_row = {"item_id": SCROLL, "item": NAME[SCROLL], "group": "Scroll", "fair": 1_000_000, "blend": 1_000_000, "n_sales": 9, "chance": 0.9}
rows = {SCROLL: scroll_row, CHEAP: dict(scroll_row, item_id=CHEAP, fair=9_000, blend=9_000),
        2000001: dict(scroll_row, item_id=2000001, group="Use"), SWORD: {"item_id": SWORD, "group": "Equipment", "fair": 1}}
cs._feed_load = lambda: {"rows": rows}
G = {"s": [[3_000_000, f"e{i}", f"00{i}", at(28 + i)] for i in range(3)], "ns": 3.0, "nt": NOW, "a": []}
TABLE = {"meta": {"snapshot_ms": NOW}, "items": {str(SWORD): {CK: G}}}
cs._equip_table = lambda: TABLE
cs._buy_ids = lambda: {SCROLL, CHEAP}
v = cs.buy_level_now(SCROLL)
checks.append(("now: pricing's bid on the served row", (near(v["pay"], pricing.row_price(scroll_row, None, NOW)["bid"]), v["why"]), (True, "cap")))
checks.append(("... the dearest price pricing.units still takes", [pricing.units(scroll_row, 1, v["pay"] + x, None, NOW)[0] for x in (-2, 2)], [1, 0]))
cs.LOWS.add_scan(int(time.time() * 1000) - 60_000, 5, "Low", [{"item_id": SCROLL, "price": 700_000, "bundle_size": 1, "sold": 0, "stats": None, "expires_at": None}], ())
v = cs.buy_level_now(SCROLL)
checks.append(("... and the buy line on the hour's lowest other offer", (v["why"], round(v["pay"])), ("line", round(700_000 * pricing.BUY_LINE))))
v = cs.buy_level_now(SWORD, CK)
checks.append(("a copy now: equip_feed.decide_key takes a mesos less and refuses a mesos more",
               [bool(equip_feed.decide_key(TABLE, SWORD, CK, v["pay"] + d, None, None, time.time() * 1000)[0]) for d in (-5, 5)], [True, False]))
checks.append(("a copy nobody sold: too few sales", cs.buy_level_now(SWORD, equip_feed.copy_key(B))["why"], "sales"))
checks.append(("something we don't buy", cs.buy_level_now(2000001), buy_level.NEVER))
d = cs.buy_levels_now()["levels"]
checks.append(("the Fair tab's column: every item but equipment, as [pay, why, on, chance]",
               (sorted(d), d[str(CHEAP)][:2], len(d[str(SCROLL)])), (sorted(map(str, (SCROLL, CHEAP, 2000001))), [0, "profit"], 4)))

# ---------- the request: the line as it is saved, the live level beside it ----------
cs.LEAN_STATE = os.path.join(TMP, "no_state.db")
d = cs.buy_level_api({"key": [str(SCROLL)]})
checks.append(("/api/buy-level before any line is saved: now's alone, and why", (d["pts"], d["now"][1:3], d["note"]),
               ([], [round(700_000 * pricing.BUY_LINE), "line"], "its history isn't saved yet")))
level_store.time.h = 0
S2 = level_store.open_store(cs.LEVELS_DB)
refreshed(S2, 0)
made, cs.subprocess, level_store.update = (cs.subprocess, level_store.update), None, None   # (nothing is worked out when asked)
d = cs.buy_level_api({"key": [str(SCROLL)]})
checks.append(("/api/buy-level: the saved points and now's", (d["pts"] == level_store.points(S2, str(SCROLL)) and len(d["pts"]) > 2, d["now"][1:3], d["ck"], d["label"], d["note"]),
               (True, [round(700_000 * pricing.BUY_LINE), "line"], None, None, None)))
checks.append(("... &now=1: now's alone", (list(cs.buy_level_api({"key": [str(SCROLL)], "now": ["1"]})), cs.buy_level_api({"key": [key], "now": ["1"]})["now"][1] > 1_000_000), (["now"], True)))
cs.subprocess, level_store.update = made
d = cs.buy_level_api({"key": [key]})
checks.append(("... of a copy", (d["ck"], d["now"][1] > 1_000_000, len(d["pts"]) > 1), (CK, True, True)))
checks.append(("... no such item, no item id", (cs.buy_level_api({"key": ["999"]}), cs.buy_level_api({"key": ["x; ls"]}), cs.buy_level_api({})), (None, None, None)))
try:
    cs.buy_level_api({"key": [f"{SWORD}|--db"]})
    checks.append(("... a copy key that isn't one is refused", False, True))
except ValueError:
    checks.append(("... a copy key that isn't one is refused", True, True))

# ---------- the hold list's numbers (level_store.held_rule, OWNER_DECISIONS 354): into the server's file, before the lines ----------
_o = sqlite3.connect(":memory:")
_o.execute("CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, item_id INTEGER, created_at TEXT, done_at TEXT, status TEXT, result TEXT, price REAL, "
           "bundle_size INTEGER, low_key TEXT, purpose TEXT, lows TEXT)")
_o.executemany("INSERT INTO buy_orders (item_id, created_at, done_at, status, result, price, bundle_size, low_key, purpose) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)", [
    (SCROLL, iso(at(9)), iso(at(9)), "done", "bought 1 at 950000", 950_000, None, None),       # its points
    (SCROLL, iso(at(8)), iso(at(8)), "done", "bought 1 at 300000", 300_000, None, None),       # (under 0.80 x the fair: none)
    (SCROLL, iso(at(8)), iso(at(8)), "done", "sold out", 950_000, None, None),
    (SCROLL, iso(at(8)), iso(at(8)), "done", "bought 1 at 950000", 950_000, None, "npc"),
    (SCROLL, iso(at(1)), None, "open", None, 950_000, None, None),                             # (the server's to add: held_live)
    (SWORD, iso(at(9)), iso(at(9)), "done", "bought 1 at 2900000", 2_900_000, key, None),
    (SWORD, iso(at(9)), iso(at(9)), "done", "bought 1 at 2900000", 2_900_000, f"{SWORD}|another", None)])
ids_was, copies_was = dict(trade_items.HOLD_IDS), dict(trade_items.HOLD_COPIES)
trade_items.HOLD_IDS.clear(), trade_items.HOLD_COPIES.clear()
trade_items.HOLD_IDS[SCROLL], trade_items.HOLD_COPIES[SWORD] = "a scroll", {CK}
level_store.time.h, held_to = 0, os.path.join(TMP, "held_rule.json")
level_store.HELD_FROM, _reset = 0, level_store.HELD_FROM
level_store.update(ro(), S2, None, _o, {}, 0.0, lambda m: None, held_to=held_to)
got = json.load(open(held_to))
checks.append(("the held items' numbers after a refresh: each one's buys 3 points (not a miss, an open one, an NPC's, one under 0.80, another copy's), the copy's back by the offer after it (its N under 2)",
               ({k: v["points"] for k, v in got.items()}, got[str(SCROLL)]["at"], 800_000 < got[str(SCROLL)]["a2"] < 1_050_000), ({str(SCROLL): 3.0, key: 0.0}, at(0), True)))
checks.append(("... the orders on their way are asked for apart", [len(level_store.held_buys(_o, str(SCROLL), at(0) - 1, w)) for w in (False, True)], [0, 1]))
# (a refresh reads only what came in since the last one: in three steps, what was read each time, beside all of it at once)
_top, _rows, steps, asked = level_store.tops(ro()), level_store.past_rows, level_store.open_store(os.path.join(TMP, "steps.db")), []
level_store.past_rows = lambda *a: (asked.append(a[7]), _rows(*a))[1]
for part in (0.4, 0.8, 1):
    level_store.tops = lambda db, part=part: tuple(int(part * n) for n in _top)
    last = level_store.held_item(ro(), steps, set(), _o, str(SCROLL), level_store.tops(None))
level_store.tops, level_store.past_rows = tops, _rows
once = level_store.held_item(ro(), level_store.open_store(os.path.join(TMP, "once.db")), set(), _o, str(SCROLL), _top)
checks.append(("... only what came in since the last refresh is read, and the numbers are those of the whole past",
               (last == once == got[str(SCROLL)], asked), (True, [(0, 0), *[tuple(int(p * n) for n in _top) for p in (0.4, 0.8)]])))
# (the owner's reset: what was bought before it takes no points, the averages as they were; one bought after it does)
again = []
for level_store.HELD_FROM in (at(8.5), at(9.5)):
    again.append(level_store.held_item(ro(), steps, set(), _o, str(SCROLL), _top))
    again.append(level_store.held_item(ro(), level_store.open_store(os.path.join(TMP, f"reset{len(again)}.db")), set(), _o, str(SCROLL), _top))
level_store.HELD_FROM = 0
checks.append(("... after a reset: only what is bought after it takes points, on what was kept and on a new store alike",
               again, [dict(once, points=0.0)] * 2 + [once] * 2))
_past, level_store.past_rows = level_store.past_rows, None   # (an error: the last numbers stand)
said = []
level_store.held_rule(ro(), S2, set(), _o, held_to, said.append)
level_store.past_rows = _past
checks.append(("... one that can't be worked out keeps its last ones, and says so", (json.load(open(held_to)) == got, len([x for x in said if "not worked out" in x])), (True, 2)))
trade_items.HOLD_IDS.clear(), trade_items.HOLD_COPIES.clear()
trade_items.HOLD_IDS.update(ids_was), trade_items.HOLD_COPIES.update(copies_was)
level_store.HELD_FROM = _reset

# ---------- our own buys on the chart (owner, 2026-12-21): never a sale, drawn as one, "Our buy" on hover ----------
_ops_was = cs.OPS_DB_PATH
cs.OPS_DB_PATH = os.path.join(TMP, "no_ops.db")
checks.append(("our buys: none while the ops database can't be read (the line still comes)",
               (cs.our_buys(SCROLL), cs.buy_level_api({"key": [str(SCROLL)]})["ours"]), ([], [])))
cs.OPS_DB_PATH = os.path.join(TMP, "ops_ours.db")
_o = sqlite3.connect(cs.OPS_DB_PATH)
_o.execute("CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, item_id INTEGER, status TEXT, result TEXT, done_at TEXT, "
           "price REAL, low_key TEXT)")
_o.executemany("INSERT INTO buy_orders VALUES (?, ?, ?, ?, ?, ?, ?)", [
    (1, SCROLL, "done", "bought 2 at 500000", "2026-12-19T10:09:20Z", 500_000, None),
    (2, SCROLL, "done", "gone: someone else bought it", "2026-12-19T10:10:00Z", 480_000, None),
    (3, SCROLL, "claimed", None, None, 470_000, None),
    (4, SWORD, "done", "bought 1 at 2350999", "2026-12-21T03:49:14Z", 2_350_999, key),
    (5, SWORD, "done", "bought 1 at 3000000", "2026-12-20T03:49:14Z", 3_000_000, f"{SWORD}|other"),
    (6, SCROLL, "done", "bought 1 at 510000", "2026-12-18T10:09:20Z", 510_000, None)])
_o.commit()
_o.close()
import datetime as _dt  # noqa: E402
_t = lambda s: int(_dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)   # noqa: E731
checks.append(("our buys: each done 'bought N' of the item, oldest first, [t, price each, units, order]; nothing else",
               cs.our_buys(SCROLL), [[_t("2026-12-18T10:09:20Z"), 510_000, 1, 6], [_t("2026-12-19T10:09:20Z"), 500_000, 2, 1]]))
checks.append(("... a copy's (the Variants tab): only its own copy's buys; the item's (the Fair tab): every copy's",
               ([x[3] for x in cs.our_buys(SWORD, key)], [x[3] for x in cs.our_buys(SWORD)]), ([4], [5, 4])))
checks.append(("... in /api/buy-level: the Fair tab's item and the Variants tab's copy",
               ([x[3] for x in cs.buy_level_api({"key": [str(SCROLL)]})["ours"]], [x[3] for x in cs.buy_level_api({"key": [key]})["ours"]],
                [x[3] for x in cs.buy_level_api({"key": [str(SWORD)]})["ours"]]), ([6, 1], [4], [5, 4])))
cs.OPS_DB_PATH = _ops_was

# ---------- the Fair tab's lines drawn again (level_store.fairs; OWNER_DECISIONS 331, 337) ----------
_folder = os.path.join(TMP, "fair_web")
os.makedirs(os.path.join(_folder, "hist"))
open(os.path.join(_folder, "hist", f"{SCROLL}.jsonl"), "w").close()
FL, _was_time = level_store.open_store(os.path.join(TMP, "fl.db")), level_store.time
level_store.time = time


def _again():
    """One call's closing log line, in a list ([]: nothing left to draw)."""
    said = []
    level_store.fairs(ro(), FL, level_store.Items(ro(), None, {}), _folder, 0.0, said.append)
    return [m for m in said if "by the rule of now" in m]


_fr = lambda: level_store.unpack(FL.execute("SELECT pts FROM fr WHERE key = ?", (str(SCROLL),)).fetchone()[0])   # noqa: E731
got = [len(_again()), len(_again())]
_line, level_store.FAIR_LINES = _fr(), level_store.FAIR_LINES + 1
FL.execute("UPDATE fr SET pts = ?", (level_store.pack([[0, 1, 1, 1]]),))
got += [len(_again()), _fr()[:-1] == _line[:-1]]
_s, _q = level_store.history(ro(), FL, set(), SCROLL, None)
_p = level_store.past(ro(), FL, set(), SCROLL)
checks.append(("an item's whole past for research (/api/history): the same quotes and sales, each sale's units",
               ([tuple(r[:2]) for r in _p["quotes"]] == [tuple(r[:2]) for r in _q], sorted({tuple(r[:2]) for r in _p["sales"]}) == sorted({tuple(r[:2]) for r in _s}),
                min(r[2] for r in _p["sales"]) >= 1, _p["kind"], _p["copies"], level_store.past(ro(), FL, set(), 999)), (True, True, True, "scroll", [], None)))
_s2, _q2 = level_store.history(ro(), FL, set(), SWORD, CK)
_p, _all = level_store.past(ro(), FL, set(), SWORD, CK), level_store.past(ro(), FL, set(), SWORD)
checks.append(("... one copy of an equipment item, and every copy of it, each row's copy named",
               ([tuple(r[:2]) for r in _p["quotes"]] == [tuple(r[:2]) for r in _q2], len(_p["sales"]) == len(_s2) > 0, _p["copies"],
                CK in _all["copies"], sum(_all["copies"][r[-1]] == CK for r in _all["quotes"]) == len(_q2)), (True, True, [CK], True, True)))
_want = [f for _, f in F.line([(t, math.log10(p)) for t, p, *_ in _s], [(t, math.log10(p)) for t, p in _q], pricing.KINDS["Scroll"]["premium"], until=int(time.time() * 1000))]
checks.append(("an item's fair line: drawn once from its first sale to now, by the refresh's own steps; again only for another FAIR_LINES",
               (got, abs(_line[-1][1] / 10 ** _want[-1] - 1) < 2 * buy_level.NEAR, _line[0][1]), ([1, 0, 1, True], True, 1_000_000)))   # (a point where it moved NEAR)
level_store.FAIR_LINES, level_store.time = level_store.FAIR_LINES - 1, _was_time

# ---------- the Variants list ----------
lv = lambda iid, vk, p: buy_level.copy_level(p, low_offers.low_of(None), NOW)   # noqa: E731
row = variants.index(TABLE, {SWORD: "Sword"}, None, lv)[0]
checks.append(("the Variants list's We'd pay", (near(row["pay"], cs.buy_level_now(SWORD, CK)["pay"]), row["pay_why"]), (True, "cap")))

# ... the quotes each median read: the refresh's state's (its num table)
st = sqlite3.connect(cs.LEAN_STATE)
st.execute("CREATE TABLE num (key TEXT PRIMARY KEY, c INTEGER)")
st.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT)")
st.execute("INSERT INTO num VALUES (?, 3)", (key,))
st.commit()
Q = dict(G, q=3_100_000, nq=3.0, nqt=NOW)
got = [cs._quotes_kept()]
st.execute("UPDATE num SET c = 4")
st.commit()
got.append(cs._quotes_kept())
checks.append(("the quotes kept of a copy, and when it has another one", got, [{key: 3}, {key: 4}]))
cs._equip_table = lambda: {"meta": {"snapshot_ms": NOW}, "items": {str(SWORD): {CK: Q}}}
cs._EQUIP_TABLE["mtime"] = 1.0
d = json.loads(cs.gzip.decompress(cs.variants_list()))
checks.append(("the Variants list as it is sent", (d["generated_ms"], [dict(zip(d["cols"], r))["key"] for r in d["rows"]], cs.variants_list() is cs.variants_list()), (1000, [key], True)))
r = dict(zip(d["cols"], d["rows"][0]))
checks.append(("... its class and every sale's mesos (3 sold at 3m; the packed ones and the newest)", (r["cls"], r["m_all"], cs._lifetime()[key]), ("Warrior", 9_000_000, 9_000_000)))
# the level it needs (owner, 2026-12-21): game_items' req_level; a table without the column: none
db.execute("ALTER TABLE game_items ADD COLUMN req_level INTEGER")
db.execute("UPDATE game_items SET req_level = 35 WHERE item_id = ?", (SWORD,))
db.commit()
cs._ITEM_NAMES["names"], cs._EQUIP_TABLE["mtime"] = None, 2.0
d2 = json.loads(cs.gzip.decompress(cs.variants_list()))
checks.append(("... and the level it needs to be worn (game_items' req_level; none without the column)", (r["lvl"], dict(zip(d2["cols"], d2["rows"][0]))["lvl"]), (None, 35)))
cs._EQUIP_TABLE["mtime"] = 1.0

# ---------- a copy of 1 identical sale since the rule (OWNER_DECISIONS 302) ----------
C = A.replace('"value": 20', '"value": 22')
CK1, cs._equip_table = equip_feed.copy_key(C), lambda: TABLE
scan(20, "f0", SWORD, 2_000_000, 1, C, "0c1")
db.commit()
k1 = f"{SWORD}|{CK1}"
T = level_store.open_store(os.path.join(TMP, "thin.db"))
refreshed(T, 0)
h1 = level_store.points(T, k1)
got = level(h1, 19.5)
checks.append(("a copy of 1 identical sale: its line from the sale, 1/2 of the bid (OWNER_DECISIONS 308; 1/3 by 302), its fair",
               (got[2], near(got[1], pricing.bid("Equipment", got[3], got[4]) / 2), got[5]), ("cap 1/2", True, 2_000_000)))
for tb in ("lv", "at", "old"):   # (a store of before the rule: the copy counted in few, no line)
    T.execute(f"DELETE FROM {tb} WHERE key = ?", (k1,))
T.execute("INSERT INTO few VALUES (?, 1, 2000000.0)", (k1,))
T.execute("DELETE FROM meta WHERE k = 'thin'")
T.commit()
log = refreshed(T, 0)
checks.append(("... a store of before it: the line drawn once at the next update (level_store.thin), the same, few emptied",
               (level_store.points(T, k1) == h1, T.execute("SELECT 1 FROM few WHERE key = ?", (k1,)).fetchone(), level_store.meta(T, "thin"),
                any("1 or 2 identical sales: 1 lines of 1 items" in x for x in log)), (True, None, [], True)))
checks.append(("... the next update: nothing more to do", any("1 or 2 identical" in x for x in refreshed(T, 0)), False))
r = buy_level.rule_of("Equipment")
checks.append(("the rule's numbers for the page's words: a copy bought from 1 identical sale since SHARE_FROM",
               (r["sales"], r["least"], r["least_from"], buy_level.rule_of("Scroll")["least_from"]), (3, 1, buy_level.SHARE_FROM, None)))

conclude(checks)
