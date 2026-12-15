"""Our buy level (owner, 2026-12-15: "indicates our buy level ... given our live rules ... and see historically what it
would have been"): buy_level.history from a database, /api/buy-level and /api/buy-level/now (central_server), the
Variants list's column. Each level is held against the rules' own answers (pricing.bid, equip_feed.decide_key).
Offline: a temp server database. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sqlite3
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_buylevel_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import buy_level  # noqa: E402
import central_server as cs  # noqa: E402
import equip_feed  # noqa: E402
import low_offers  # noqa: E402
import pricing  # noqa: E402
import sales  # noqa: E402
import trade_items  # noqa: E402
import variants  # noqa: E402

checks = []
near = lambda a, b: a is not None and abs(a - b) <= 1 + 1e-3 * abs(b)   # noqa: E731
H, NOW = 3600_000, int(time.time() * 1000)
db = cs.DB = cs.open_db()
sales.ensure_table(db)
cs.ensure_web_changes(db)
db.execute("CREATE TABLE game_items (item_id INTEGER PRIMARY KEY, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, nx_period_days INTEGER, info TEXT, sub_category TEXT, untradeable INTEGER)")
SCROLL, SWORD, CHEAP = 2040800, 1302010, 2048005
assert not trade_items.not_traded(SCROLL) and not trade_items.not_traded(CHEAP) and SWORD not in equip_feed.excluded()
db.executemany("INSERT INTO game_items VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL)", [(SWORD, "Sword", "Equip", "One-Handed Sword", 0),
               (SCROLL, "Scroll for Gloves", "Use", "Scroll", 0), (CHEAP, "Cheap Scroll", "Use", "Scroll", 0)])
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


def level(h, hours_ago):
    """The history's point in force that many hours ago."""
    return [p for p in h["pts"] if p[0] <= at(hours_ago)][-1]


# ---------- the past ----------
h = buy_level.history(ro(), None, None, str(SCROLL), 2, NOW)
K = pricing.KINDS["Scroll"]
checks.append(("under the minimum number of sales: no level, and the reason", level(h, 36.5)[1:3], [0, "sales"]))
ns = sum(0.5 ** ((15 + i) / 24) for i in range(6))                     # (the six sales as of 20.1 hours ago)
got = level(h, 20.2)
checks.append(("the level is pricing.bid on the fair and N of that moment",
               (got[2], near(got[1], pricing.bid("Scroll", 1_000_000, got[4], fair=1_000_000))), ("cap", True)))
checks.append(("... its chance N x fair / (N x fair + 250k), N falling by half a day", got[4] < 1 and got[4] > 0.85, True))
got = level(h, 19.5)
checks.append(("another seller's offer: the buy line under it for the hour", (got[2], got[1]) if got[2] == "line" else ("cap", got[1] <= 900_000),
               ("line", round(pricing.BUY_LINE * 900_000)) if pricing.BUY_LINE * 900_000 < level(h, 20.2)[1] else ("cap", True)))
checks.append(("... and gone after it", level(h, 18.5)[2], "cap"))
checks.append(("an offer today's rules buy is ours at once: no line under the rest", (level(h, 9.8)[2], level(h, 9.8)[1] > 500_000), ("cap", True)))
checks.append(("points in time order, the last at the end", ([p[0] for p in h["pts"]] == sorted(p[0] for p in h["pts"]), h["pts"][-1][0]), (True, NOW)))
checks.append(("the rule's numbers for the page's words", (h["rule"]["cap"], h["rule"]["min_profit"], h["rule"]["line"]),
               (K["cap"], K["min_profit"], pricing.BUY_LINE)))
h = buy_level.history(ro(), None, None, str(CHEAP), 2, NOW)
checks.append(("too cheap to bring the minimum profit: never a buy, its offers unread", {(p[1], p[2]) for p in h["pts"]}, {(0, "profit")}))
checks.append(("no such item", buy_level.history(ro(), None, None, "999", 2, NOW), None))
key = f"{SWORD}|{CK}"
h = buy_level.history(ro(), None, None, key, 2, NOW)
checks.append(("a copy: none before three identical sales", level(h, 28.5)[1:3], [0, "sales"]))
checks.append(("... then a level", (level(h, 27.5)[1] > 1_000_000, level(h, 27.5)[2]), (True, "cap")))
ev = buy_level.load(ro(), None, SWORD, CK, NOW - 2 * 24 * H, NOW)
m = buy_level.Copy({"item_id": SWORD, "group": "Equipment", "fair_kind": "Equipment"}, CK)
buy_level.replay(m, ev, [at(0)])
checks.append(("a copy seen again with other stats is no offer of this variant any more", list(m.asks), []))

# ---------- now: the server's own prices and the hour's offers ----------
scroll_row = {"item_id": SCROLL, "item": NAME[SCROLL], "group": "Scroll", "fair": 1_000_000, "blend": 1_000_000, "n_sales": 9, "chance": 0.9}
rows = {SCROLL: scroll_row, CHEAP: dict(scroll_row, item_id=CHEAP, fair=9_000, blend=9_000),
        2000001: dict(scroll_row, item_id=2000001, group="Use"), SWORD: {"item_id": SWORD, "group": "Equipment", "fair": 1}}
cs._feed_load = lambda: {"rows": rows}
G = {"s": [[3_000_000, f"e{i}", f"00{i}", at(28 + i)] for i in range(3)], "ns": 3.0, "nt": NOW, "a": []}
cs._equip_table = lambda: {"meta": {"snapshot_ms": NOW}, "items": {str(SWORD): {CK: G}}}
cs._buy_ids = lambda: {SCROLL, CHEAP}
v = cs.buy_level_now(SCROLL)
checks.append(("now: pricing's bid on the served row", (near(v["pay"], pricing.row_price(scroll_row, None, NOW)["bid"]), v["why"]), (True, "cap")))
checks.append(("... the dearest price pricing.units still takes", [pricing.units(scroll_row, 1, v["pay"] + x, None, NOW)[0] for x in (-2, 2)], [1, 0]))
cs.LOWS.add_scan(int(time.time() * 1000) - 60_000, 5, "Low", [{"item_id": SCROLL, "price": 700_000, "bundle_size": 1, "sold": 0, "stats": None, "expires_at": None}], ())
v = cs.buy_level_now(SCROLL)
checks.append(("... and the buy line on the hour's lowest other offer", (v["why"], round(v["pay"])), ("line", round(700_000 * pricing.BUY_LINE))))
v = cs.buy_level_now(SWORD, CK)
t = {"items": {str(SWORD): {CK: G}}}
checks.append(("a copy now: equip_feed.decide_key takes a mesos less and refuses a mesos more",
               [bool(equip_feed.decide_key(t, SWORD, CK, v["pay"] + d, None, None, time.time() * 1000)[0]) for d in (-5, 5)], [True, False]))
checks.append(("a copy nobody sold: too few sales", cs.buy_level_now(SWORD, equip_feed.copy_key(B))["why"], "sales"))
checks.append(("something we don't buy", cs.buy_level_now(2000001), buy_level.NEVER))
d = cs.buy_levels_now()["levels"]
checks.append(("the Fair tab's column: every item but equipment, as [pay, why, on, chance]",
               (sorted(d), d[str(CHEAP)][:2], len(d[str(SCROLL)])), (sorted(map(str, (SCROLL, CHEAP, 2000001))), [0, "profit"], 4)))

# ---------- the request: the history from a process of its own, the live level beside it ----------
os.makedirs(os.path.dirname(cs._feed_path()), exist_ok=True)
with open(cs._feed_path(), "w", encoding="utf-8") as fh:
    json.dump({"meta": {}, "items": list(rows.values())}, fh)
cs.LEAN_STATE = os.path.join(TMP, "no_state.db")
d = cs.buy_level_api({"key": [str(SCROLL)], "days": ["2"]})
checks.append(("/api/buy-level: the history's points and now's", (len(d["pts"]) > 2, d["now"][1:3], d["ck"], d["label"]),
               (True, [round(700_000 * pricing.BUY_LINE), "line"], None, None)))
made, cs.subprocess = cs.subprocess, None                              # (kept: no second process for the same question)
checks.append(("... the history kept for the next one to ask", cs.buy_level_api({"key": [str(SCROLL)], "days": ["2"]})["pts"], d["pts"]))
cs.subprocess = made
d = cs.buy_level_api({"key": [key], "days": ["2"]})
checks.append(("... of a copy", (d["ck"], d["now"][1] > 1_000_000), (CK, True)))
checks.append(("... no such item, no item id", (cs.buy_level_api({"key": ["999"]}), cs.buy_level_api({"key": ["x; ls"]}), cs.buy_level_api({})), (None, None, None)))
try:
    cs.buy_level_api({"key": [f"{SWORD}|--db"]})
    checks.append(("... a copy key that isn't one is refused", False, True))
except ValueError:
    checks.append(("... a copy key that isn't one is refused", True, True))

# ---------- the Variants list ----------
lv = lambda iid, vk, p: buy_level.copy_level(p, low_offers.low_of(None), NOW)   # noqa: E731
got = variants.index({"meta": {"snapshot_ms": NOW}, "items": {str(SWORD): {CK: G}}}, {SWORD: "Sword"}, None, lv)
row = got[0] if isinstance(got, list) else got["rows"][0]
checks.append(("the Variants list's We'd pay", (near(row["pay"], cs.buy_level_now(SWORD, CK)["pay"]), row["pay_why"]), (True, "cap")))

bad = 0
for what, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(bool(bad))
