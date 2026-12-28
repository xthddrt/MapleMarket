"""The Buyers tab's accounts, sections and holdings (owner, 2026-12-02: "yes show on buyers tab if a shop is on sell only
mode", "at very top should be buy orders, then markets edge, markets miss reason, markets biggest trades missed, holdings
and realized profits. and all of these should be togglable ... by default toggled off except for buy orders and
holdings", "for holdings, i want another column not just oldest held but also a metric of listed hours"):
store_policy.save_open_rows logging each opening, buyer_report.listed_spans from the logs, buyers.holdings' listed hours,
buyers.view's status for an account in shop sell only mode; buyers.py's and buyer_report.py's own selfchecks, an
order judged into the view, and buyer.miss_shot. Temp folders, no game, no server.

    python tests/test_buyers_tab.py      ends with FAILURES: n
"""
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buyer_report  # noqa: E402
import buyers  # noqa: E402
import store_policy  # noqa: E402

checks = []
T0 = 1_796_000_000.0   # (an hour's start, unix s)
H = 3600
loc = lambda t: datetime.fromtimestamp(t).isoformat(timespec="seconds")   # (the runner's local times, no zone)

# store_policy: each opening a line in STORE_LISTED (its rows' ids, names, prices, units), the open rows as before
tmp = tempfile.mkdtemp()
store_policy.OPEN_ROWS = os.path.join(tmp, "store_open_rows.json")
store_policy.STORE_LISTED = os.path.join(tmp, "store_listed.jsonl")
store_policy.save_open_rows([{"item_id": 7, "item_name": "Scroll A", "price": 100, "quantity": 2, "sold": False}], T0)
store_policy.save_open_rows([{"item_name": "Scroll B", "price": 50, "quantity": 1, "sold": False, "bundle_size": 1}], T0 + H)
lines = [json.loads(x) for x in open(store_policy.STORE_LISTED)]
checks.append(("save_open_rows: a line an opening, the open rows the latest",
               (len(lines), lines[0], lines[1]["rows"][0], json.load(open(store_policy.OPEN_ROWS))["opened_at"]),
               (2, {"opened_at": T0, "rows": [{"item_id": 7, "item_name": "Scroll A", "price": 100, "quantity": 2,
                                               "sold": False}]},
                {"item_id": None, "item_name": "Scroll B", "price": 50, "quantity": 1, "sold": False}, T0 + H)))
store_policy.STORE_LISTED = os.path.join(tmp, "nowhere", "x.jsonl")
try:
    store_policy.save_open_rows([], T0)
    checks.append(("...a log it can't write: the opening goes on", True, True))
except OSError as e:
    checks.append(("...a log it can't write: the opening goes on", repr(e), True))

# each copy's serial (owner, 2026-12-09, the Blue Sauna Robe: the Buyers tab took a sale for the wrong copy): the game
# server's list of our store kept beside the rows when it holds the same listings; a sale's slot gives its copy's serial
store_policy.STORE_LISTED = os.path.join(tmp, "store_listed2.jsonl")
robes = [{"item_id": 1050010, "item_name": "Blue Sauna Robe", "price": 115999, "quantity": 1, "sold": False},
         {"item_id": 2040001, "item_name": "Scroll", "price": 20000, "quantity": 3, "sold": False},
         {"item_id": 1050010, "item_name": "Blue Sauna Robe", "price": 115999, "quantity": 1, "sold": False}]
slots = [(1050010, 115999, "f1afe0dde7dddd1d"), (2040001, 20000, None), (1050010, 115999, "33b5e17a1eae4721")]
store_policy.save_open_rows(robes, T0, slots=slots)
line = [json.loads(x) for x in open(store_policy.STORE_LISTED)][-1]
checks.append(("save_open_rows: the server's slots kept (the open rows and the listed line)",
               (json.load(open(store_policy.OPEN_ROWS))["slots"], line["slots"]), ([list(x) for x in slots],) * 2))
checks.append(("...a sale's slot: its copy's serial; another item there or past the end: none",
               [store_policy.slot_serial(2, 1050010), store_policy.slot_serial(0, 1050010), store_policy.slot_serial(1, 1050010),
                store_policy.slot_serial(5, 1050010), store_policy.slot_serial(None, 1050010)],
               ["33b5e17a1eae4721", "f1afe0dde7dddd1d", None, None, None]))
store_policy.save_open_rows(robes, T0, slots=slots[:2])
checks.append(("...a server list of other listings (another shop's): no slots kept",
               "slots" in json.load(open(store_policy.OPEN_ROWS)), False))
import packet_shop  # noqa: E402
store_policy.save_open_rows(robes, T0)
_feed, _ss = packet_shop.FEED, packet_shop.store_slots
packet_shop.FEED, packet_shop.store_slots = object(), lambda since: slots
try:
    why = store_policy.fill_slots()
finally:
    packet_shop.FEED, packet_shop.store_slots = _feed, _ss
checks.append(("fill_slots: an opening without them gets them later", (why, json.load(open(store_policy.OPEN_ROWS)).get("slots")),
               ("kept", [list(x) for x in slots])))
checks.append(("...packets off: said", store_policy.fill_slots() if False else (store_policy.save_open_rows(robes, T0),
               store_policy.fill_slots())[1], "packets off"))
store_policy.save_open_rows(robes, T0, slots=slots)
store_policy.STORE_SALES = os.path.join(tmp, "store_sales.jsonl")
store_policy.BUYER_PROFILES = os.path.join(tmp, "buyer_profiles.jsonl")
_ps = (packet_shop.store_sold, packet_shop.item_name)
packet_shop.store_sold = lambda: (int(T0 * 1e9), [{"buyer": "Darah", "slot": 2, "item_id": 1050010, "units": 1, "paid": 115999,
                                                   "fee": 3479}])
packet_shop.item_name = lambda i: "Blue Sauna Robe"
_prof = store_policy.profile
store_policy.profile = lambda r: {}
try:
    added = store_policy.record_packet_sales(log=lambda *_: None)
finally:
    packet_shop.store_sold, packet_shop.item_name = _ps
    store_policy.profile = _prof
checks.append(("record_packet_sales: the sale in slot 2 is the copy there", [r.get("serial") for r in added], ["33b5e17a1eae4721"]))
sales_path = os.path.join(tmp, "r8", "logs")
os.makedirs(sales_path)
json.dump({f"{loc(T0)}|0|1050010": "80918e25ca58f20b"}, open(os.path.join(sales_path, "store_sale_serials.json"), "w"))
checks.append(("buyer_report.with_serials: the backfill's serial for a sale without one, its own kept, row left out",
               buyer_report.with_serials([{"at": loc(T0), "row": 0, "item_id": 1050010, "serial": None},
                                          {"at": loc(T0), "row": 1, "item_id": 1050010, "serial": "aaaa"}],
                                         os.path.join(tmp, "r8")),
               [{"at": loc(T0), "item_id": 1050010, "serial": "80918e25ca58f20b"},
                {"at": loc(T0), "item_id": 1050010, "serial": "aaaa"}]))

# buyer_report.listed_spans: opening 1 (A x2, B x1) closed at +2 h, A sold out at +1 h; opening 2 at +3 h (B, C) ended by
# the logout at +4 h; opening 3 at +5 h (C) open now (+6 h), the same one in store_open_rows.json
root = tempfile.mkdtemp()
os.makedirs(os.path.join(root, "logs"))
w = lambda name, recs: open(os.path.join(root, "logs", name), "w").write("".join(json.dumps(r) + "\n" for r in recs))
w("store_listed.jsonl", [
    {"opened_at": T0, "rows": [{"item_id": 7, "item_name": "Scroll A", "price": 100, "quantity": 2, "sold": False},
                               {"item_id": None, "item_name": "Scroll B", "price": 50, "quantity": 1, "sold": False},
                               {"item_id": 9, "item_name": "Sold Row", "price": 5, "quantity": 0, "sold": True}]},
    {"opened_at": T0 + 3 * H, "rows": [{"item_id": 8, "item_name": "Scroll B", "price": 50, "quantity": 1},
                                       {"item_id": 11, "item_name": "Scroll C", "price": 9, "quantity": 3}]},
    {"opened_at": T0 + 5 * H, "rows": [{"item_id": 11, "item_name": "Scroll C", "price": 9, "quantity": 3}]}])
w("store_open_rows.json", [{"opened_at": T0 + 5 * H + 0.4, "rows": [{"item_id": 11, "item_name": "Scroll C", "price": 9,
                                                                    "quantity": 3}]}])
w("store_closed.jsonl", [{"closed_at": loc(T0 + 2 * H), "opened_at": loc(T0)}])
w("store_sales.jsonl", [{"at": loc(T0 + 0.5 * H), "item_id": 7, "name": "Scroll A", "units": 1},
                        {"at": loc(T0 + H), "item_id": 7, "name": "Scroll A", "units": 1},
                        {"at": loc(T0 + 5.5 * H), "item_id": 11, "name": "Scroll C", "units": 1}])
json.dump({"k": {"spans": [[T0 - H, T0 + 4 * H], [T0 + 4.5 * H, None]], "in": True}},
          open(os.path.join(root, "logs", "online.json"), "w"))
spans, first = buyer_report.listed_spans(root, since=T0 - 10 * H, now=T0 + 6 * H)
by = lambda x: (x[2], x[1])
rel = sorted(([s[0], s[1], (s[2] - T0) / H, (s[3] - T0) / H] for s in spans), key=by)
checks.append(("listed_spans: sold out at its last sale, closed, the next opening, the logout, now; a sold row never",
               (rel, first), (sorted([[7, "Scroll A", 0.0, 1.0], [None, "Scroll B", 0.0, 2.0], [8, "Scroll B", 3.0, 4.0],
                                      [11, "Scroll C", 3.0, 4.0], [11, "Scroll C", 5.0, 6.0]], key=by), T0)))
spans2, _ = buyer_report.listed_spans(root, since=T0 + 3.5 * H, now=T0 + 6 * H)
checks.append(("...only since `since`, cut there",
               sorted([(s[2] - T0) / H, (s[3] - T0) / H] for s in spans2), [[3.5, 4.0], [3.5, 4.0], [5.0, 6.0]]))
empty = tempfile.mkdtemp()
checks.append(("...nothing logged: no spans, no start", buyer_report.listed_spans(empty), ([], None)))

# buyers.holdings: Scroll C held since +2.5 h (bought), listed 1 h + 1 h since; Scroll B held from before the log
now = T0 + 6 * H
iso = buyers.iso
inv = {"taken_at": iso(T0 - 2 * H), "items": json.dumps([{"item_id": 8, "name": "Scroll B", "units": 1}])}
rep = {"buys": [{"at": iso(T0 + 2.5 * H), "item_id": 11, "name": "Scroll C", "units": 3, "price_each": 5, "fair": 9}],
       "sales": [], "listed": spans, "listed_since": first}
h = buyers.holdings(inv, rep, lambda i: 10, now)
got = {r["name"]: (r["held_h"], r["listed_h"], r["listed_partial"]) for r in h["items"]}
checks.append(("holdings: listed hours since its oldest unit bought; held from before the log: from the log's start",
               (got, h["listed_since"]), ({"Scroll C": (3.5, 2.0, False), "Scroll B": (None, 3.0, True)}, iso(T0))))
h0 = buyers.holdings(inv, dict(rep, listed=[], listed_since=None), lambda i: 10, now)
checks.append(("...a report without the log (an older buyer_report): no listed hours",
               [(r["listed_h"], r["listed_partial"]) for r in h0["items"]], [(None, False), (None, False)]))

# the hold list's (owner, 2026-12-17): a row of their own (the Work Gloves copy its PC marked, the ring by its id, bought
# since), at the PC's fair or the item's, out of the holdings' worth; storage counts them by short name
_inv = {"taken_at": iso(T0 - 2 * H), "items": json.dumps([
    {"item_id": 8, "name": "Scroll B", "units": 1},
    {"where": "storage", "item_id": 1082000, "name": "Work Gloves", "units": 1, "held": True, "fair": 5000},
    {"where": "equip", "item_id": 1082000, "name": "Work Gloves", "units": 1}])}
_rep = {"buys": [{"at": iso(T0 + H), "item_id": 1112223, "name": "Ink Ring", "units": 1, "price_each": 50, "fair": 60}],
        "sales": []}
_h = buyers.holdings(_inv, _rep, lambda i: 10, now)
checks.append(("holdings: held rows apart, at their PC's fair or the item's, the ring's paid from its buy; the holdings' "
               "worth without them",
               (sorted((r["name"], bool(r.get("held")), r["units"], r["worth"], r["paid"], r.get("short"))
                       for r in _h["items"]), _h["worth"], _h["held_worth"]),
               ([("Ink Ring", True, 1, 10, 50, "IN"), ("Scroll B", False, 1, 10, None, None),
                 ("Work Gloves", False, 1, 10, None, None), ("Work Gloves", True, 1, 5000, None, "WG")], 20, 5010)))
# the held copy's paid (owner, 2026-12-18: "on buyers tab, can you add the purchased price for the work gloves. I'm not sure
# why that isn't there"): its buy told from the item's other copies by its order's copy key (mark_held_buys), its row's
# paid from it; the other copy's row keeps its own buy, and no sale is ever matched to the held one
import sqlite3
import trade_items
_held_key = "1082000|" + next(iter(trade_items.HOLD_COPIES[1082000]))
_odb = sqlite3.connect(":memory:")
_odb.execute("CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, item_id INTEGER, low_key TEXT)")
_odb.executemany("INSERT INTO buy_orders VALUES (?, ?, ?)", [(6270, 1082000, _held_key), (6124, 1082000, "1082000|other"),
                                                              (6125, 1082000, None)])
_reps = {"Brahma": ("m", "x", {"buys": [
    {"at": iso(T0 - 5 * H), "item_id": 1082000, "name": "Work Gloves", "units": 1, "price_each": 1399, "fair": 9, "order_id": 6124},
    {"at": iso(T0 - 4 * H), "item_id": 1082000, "name": "Work Gloves", "units": 1, "price_each": 2000, "fair": 9, "order_id": 6125},
    {"at": iso(T0 - 3 * H), "item_id": 1082000, "name": "Work Gloves", "units": 1, "price_each": 41999999, "fair": 9,
     "order_id": 6270}],
    "sales": [{"at": iso(T0 - 2.5 * H), "item_id": 1082000, "name": "Work Gloves", "units": 1, "paid": 900000, "net": 873000}]})}
buyers.mark_held_buys(_odb, _reps)
_b = _reps["Brahma"][2]["buys"]
checks.append(("mark_held_buys: only the buy whose order's copy key is the held copy", [bool(x.get("held")) for x in _b],
               [False, False, True]))
_inv2 = {"taken_at": iso(T0 - 6 * H), "items": json.dumps([])}
_h2 = buyers.holdings(dict(_inv2, items=json.dumps([
    {"where": "storage", "item_id": 1082000, "name": "Work Gloves", "units": 1, "held": True, "fair": 44925599},
    {"where": "equip", "item_id": 1082000, "name": "Work Gloves", "units": 1}]), taken_at=iso(T0 - 2 * H)),
    _reps["Brahma"][2], lambda i: 10, now)
checks.append(("holdings: the held copy's paid is its own buy's (41,999,999); the other copy's its own (2,000, the newest "
               "unsold: the 1,399 one sold)",
               sorted((bool(r.get("held")), r["paid"]) for r in _h2["items"]), [(False, 2000), (True, 41999999)]))
# a held copy bought since the stock record (owner, 2026-12-21: "why is fair for work gloves 22mil": Illusionists' second
# copy, bought at 08:13 after its 02:36 record, was valued at the plain Work Gloves' 43,339, the row at their average): at
# the fair its PC sent for the held copy; none sent: its order's copy now, else its buy's fair; never the plain item's
_wg = {"where": "storage", "item_id": 1082000, "name": "Work Gloves", "units": 1, "held": True, "fair": 44443820}
_wgb = lambda h, oid, fair: {"at": iso(T0 - h * H), "item_id": 1082000, "name": "Work Gloves", "units": 1,   # noqa: E731
                             "price_each": 40999999, "fair": fair, "order_id": oid, "held": True}
_wgrep = {"buys": [_wgb(100, 1, 44000000), _wgb(1, 2, 44388000)], "sales": []}
_eqg = lambda i: "equipment"   # noqa: E731
_wrow = lambda h: next((r["units"], r["fair"], r["worth"]) for r in h["items"] if r.get("held"))   # noqa: E731
checks.append(("holdings: a held copy bought since the record at the held copy's fair, never the plain item's (43,339)", [
    _wrow(buyers.holdings({"taken_at": iso(T0 - 2 * H), "items": json.dumps([_wg])}, _wgrep, lambda i: 43339, now, _eqg)),
    _wrow(buyers.holdings({"taken_at": iso(T0 - 2 * H), "items": json.dumps([dict(_wg, fair=None)])}, _wgrep,
                          lambda i: 43339, now, _eqg, copy_fair=lambda o: {2: 45000000}.get(o))),
    _wrow(buyers.holdings({"taken_at": iso(T0 - 2 * H), "items": json.dumps([])}, _wgrep, lambda i: 43339, now, _eqg))],
    [(2, 44443820, 88887640), (2, 44500000, 89000000), (1, 44388000, 44388000)]))
_f, _ = buyers.lots_of([x for x in _b if not buyers.copy_held(x)], _reps["Brahma"][2]["sales"])
checks.append(("flips: the other copy's sale never matched to the held buy", [x["paid"] for x in _f], [1399.0]))
_db = sqlite3.connect(":memory:")
_db.execute("CREATE TABLE storage_state (account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, slots INTEGER, src TEXT, "
            "items TEXT NOT NULL)")
_db.execute("INSERT INTO storage_state VALUES ('a', 'm', 'x', 50, 'packets', ?)", (json.dumps([
    {"tab": "equip", "item_id": 1082000, "units": 1, "held": True}, {"tab": "equip", "item_id": 1082000, "units": 1},
    {"tab": "equip", "item_id": 1112223, "units": 1}, {"tab": "use", "item_id": 2040801, "units": 3}]),))
_st = buyers.storage_of(_db, "a")
checks.append(("storage_of: the hold list's by short name (a copy as its PC marked it, the ring by its id), every one shown",
               (_st["held"], _st["held_units"]), ({"WG": 1, "IN": 1, "CS": 0, "GFA": 3}, {1082000: 1, 1112223: 1, 2040801: 3})))
# ... and the summary's Held count: wherever they are, the Deco tab's too, which no storage takes (owner, 2026-12-17: "so it
# still shows how many we have"): 4 rings in the bag and none stored (Brahma that morning); a copy stored since the last
# stock record by what storage said; the stored ones never counted twice; no record or no storage yet: what's known
_bag = {"items": [{"item_id": 1112223, "held": True, "units": 4}, {"item_id": 1082000, "units": 3}]}
_no = {"WG": 0, "IN": 0, "CS": 0, "GFA": 0, "Others": 0}
checks.append(("held_counts: the bag's and the stored, each once", [
    buyers.held_counts(_bag, {"held": dict(_no)}), buyers.held_counts(_bag, {"held": dict(_no, WG=1)}),
    buyers.held_counts(_h, {"held": dict(_no, WG=1)}), buyers.held_counts(None, {"held": dict(_no, WG=1)}),
    buyers.held_counts(None, None)],
    [dict(_no, IN=4), dict(_no, IN=4, WG=1), dict(_no, WG=1, IN=1), dict(_no, WG=1), _no]))

# Paid each and Listed, each unit's own (owner, 2026-12-09: "listing time and price paid should reflect the number of units
# and per unit what it was", "listing time shouldn't just be total listing time for all of those while you have one"):
# X: one bought at -1 h for 100, in the store from the opening at 0 to +2 h; a second bought at +1 h for 300 while the
# store stood open, so in the store only from the next opening, +3 h to +4 h (both listed, 2 units). Y: 3 bought at -1 h,
# 1 of them listed at the first opening, none at the second.
X, Y = 21, 22
repu = {"buys": [{"at": iso(T0 - H), "item_id": X, "name": "X", "units": 1, "price_each": 100, "fair": 500},
                 {"at": iso(T0 + H), "item_id": X, "name": "X", "units": 1, "price_each": 300, "fair": 500},
                 {"at": iso(T0 - H), "item_id": Y, "name": "Y", "units": 3, "price_each": 10, "fair": 50}],
        "sales": [], "listed_since": T0,
        "listed": [[X, "X", T0, T0 + 2 * H], [Y, "Y", T0, T0 + 2 * H], [X, "X", T0 + 3 * H, T0 + 4 * H]],
        "listed_units": [1, 1, 2]}
invu = {"taken_at": iso(T0 - 2 * H), "items": "[]"}
hu = {r["name"]: r for r in buyers.holdings(invu, repu, lambda i: 500, T0 + 6 * H)["items"]}
checks.append(("holdings: a row's Paid each and Listed the average over its units, each unit's own; one bought while the "
               "store stood open counts from the next opening; the breakdown by buy",
               (hu["X"]["units"], hu["X"]["paid"], hu["X"]["listed_h"], hu["X"]["listed_partial"], hu["X"]["lots"]),
               (2, 200, 2.0, True, [[1, 100.0, iso(T0 - H), 3.0], [1, 300.0, iso(T0 + H), 1.0]])))   # (partial: one held from before the first opening logged)
checks.append(("...more units held than the store had up: only those listed count (the oldest), the rest 0 h",
               (hu["Y"]["units"], hu["Y"]["paid"], hu["Y"]["listed_h"], hu["Y"]["lots"]),
               (3, 10.0, 0.7, [[1, 10.0, iso(T0 - H), 2.0], [2, 10.0, iso(T0 - H), 0.0]])))
hold_y = buyers.holdings(invu, {k: v for k, v in repu.items() if k != "listed_units"}, lambda i: 500, T0 + 6 * H)
checks.append(("...a report without the units (a buyer_report before them): every unit held then counts as listed",
               [(r["listed_h"], r["lots"]) for r in hold_y["items"] if r["name"] == "Y"],
               [(2.0, [[3, 10.0, iso(T0 - H), 2.0]])]))
fl, held = buyers.lots_of(repu["buys"], [{"at": iso(T0 + 3.5 * H), "item_id": X, "name": "X", "units": 1, "net": 400},
                                         {"at": iso(T0 + 3.75 * H), "item_id": X, "name": "X", "units": 1, "net": 400}],
                          (), buyers.opens_of(repu))
checks.append(("flips: each unit sold with its own hours in the store (the second not the first one's opening)",
               [(f["paid"], f["listed_s"] / H, f["held_h"]) for f in fl], [(100.0, 2.5, 4.5), (300.0, 0.75, 2.8)]))
# a sale's timed cuts (owner, 2026-12-15: "in realized sales tab ... add a column for cut number and cut % for all the
# sales", "like it would be 35% (5)"): its row in the newest set-up before it that listed it at the price it sold for
cr = os.path.join(tmp, "cuts")
os.makedirs(os.path.join(cr, "logs"))
lr = lambda price, cuts, serial=None, iid=X: {"item_id": iid, "price": price, "at_fair": 1000, "cuts": cuts, "serial": serial}   # noqa: E731
with open(os.path.join(cr, "logs", "list_rule.jsonl"), "w") as fh:
    for at, rows in ((T0 - 2 * H, [{"item_id": X, "price": 950, "at_fair": 1000}]),   # (a set-up from before the cuts)
                     (T0, [lr(1000, 0, "aaaaaaaaaa01"), lr(950, 1, "bbbbbbbbbb01")]),
                     (T0 + H, [lr(850, 3, "aaaaaaaaaa01"), lr(850, 2, "bbbbbbbbbb01"), lr(20, 5, iid=Y)]),
                     (T0 + 3 * H, [lr(650, 5, "aaaaaaaaaa01")])):
        fh.write(json.dumps({"at": at, "rows": rows}) + "\n")
cs = lambda t, paid, serial=None, iid=X, units=1: {"at": loc(t), "item_id": iid, "units": units, "paid": paid,   # noqa: E731
                                                    "net": paid, "serial": serial}
got = buyer_report.with_cuts([cs(T0 - H, 950), cs(T0 + 1, 1000), cs(T0 + 2 * H, 850, "bbbbbbbbbbff"), cs(T0 + 2 * H, 850, "aaaaaaaaaa01"),
                              cs(T0 + 2 * H, 60, iid=Y, units=3), cs(T0 + 4 * H, 650), cs(T0 + 4 * H, 700), cs(T0 + 40 * H, 650)], cr)
checks.append(("buyer_report.with_cuts: the price before the cuts, no cuts; at the full price 0; each copy its own; a stack by its price each; "
               "the newest set-up; a price no set-up had, or a set-up over a day old: none",
               [(g.get("cuts"), g.get("full")) for g in got],
               [(None, 1000), (0, 1000), (2, 1000), (3, 1000), (5, 1000), (5, 1000), (None, None), (None, None)]))
with open(os.path.join(cr, "logs", "store_listed.jsonl"), "w") as fh:
    fh.write("".join(json.dumps({"opened_at": t, "rows": []}) + "\n" for t in (T0 + 100, T0 + H + 1800, T0 + 3 * H + 100)))
with open(os.path.join(cr, "logs", "list_rule.jsonl"), "a") as fh:
    fh.write(json.dumps({"at": T0 + H + 1, "rows": [dict(lr(840, 4, "cccccccccc01"), kind="equip", listed_h=7.0),
                                                   dict(lr(30, 1, iid=Y), kind="scroll", listed_h=7.0)]}) + "\n")
own = buyer_report.with_cuts([cs(T0 + 2 * H, 840, "cccccccccc01"), cs(T0 + 2 * H, 30, iid=Y)], cr)
gone = [{"at": iso(T0 - 9 * H), "item_id": X, "units": 1, "price_each": 5, "serial": "dddddddddd01"},
        {"at": iso(T0 - 8 * H), "item_id": X, "units": 1, "price_each": 5, "serial": "cccccccccc01"}]
of = buyers.lots_of(gone, [dict(own[0], at=iso(T0 + 2 * H))], (), {X: [(T0, T0 + 2 * H, 1)]})[0]
checks.append(("...an equipment copy's own hours (7 at the set-up, half an hour since it opened), not a stack's; its flip has them "
               "though an older copy, gone without a sale, stands in the count by units",
               ([o.get("listed_h") for o in own], [f["listed_s"] / H for f in of]), ([7.5, None], [7.5])))
checks.append(("...no set-up log: the sales as they were", buyer_report.with_cuts([cs(T0, 5)], os.path.join(cr, "none")), [cs(T0, 5)]))
cf, _ = buyers.lots_of([{"at": iso(T0 - H), "item_id": X, "units": 3, "price_each": 100}],
                       [dict(cs(T0 + H, 650), at=iso(T0 + H), cuts=5, full=1000), dict(cs(T0 + 2 * H, 1000), at=iso(T0 + 2 * H), cuts=0, full=1000),
                        dict(cs(T0 + 3 * H, 650), at=iso(T0 + 3 * H))])
checks.append(("flips: the cuts and the percent under the full price, 35% (5); none cut: 0; a report without them: none",
               [(f["cuts"], f["cut_pct"]) for f in cf], [(5, 35.0), (0, 0.0), (None, None)]))
checks.append(("...the lots without openings as before (fifo): the same flips, no listed seconds",
               ([sorted(f) == sorted(set(g) - {"listed_s"}) for f, g in zip(buyers.fifo(repu["buys"], [
                   {"at": iso(T0 + 3.5 * H), "item_id": X, "name": "X", "units": 2, "net": 800}])[0], fl)],
                buyers.fifo(repu["buys"], [])[1][Y]), ([True, True], [[T0 - H, 3, 10.0, 50]])))
spu, _ = buyer_report.listed_spans(root, since=T0 - 10 * H, now=T0 + 6 * H, units=True)
checks.append(("listed_spans, units asked for: each span with its units in the store as it opened",
               sorted([s[0], s[1], (s[2] - T0) / H, s[4]] for s in spu if s[1] in ("Scroll A", "Scroll C")),
               [[7, "Scroll A", 0.0, 2], [11, "Scroll C", 3.0, 3], [11, "Scroll C", 5.0, 3]]))

# holdings' Fair for equipment: each copy at the buy rule's fair for its stats (owner, 2026-12-02: Serpent's Tongue shown at
# 125,229, the item's fair over every stat version, though that copy, WATK 71 and 7 slots, was valued 482,744)
kinds = {1432006: "equipment", 2040001: "stat scroll", 1302000: "equipment"}.get
inv2 = {"taken_at": iso(T0), "items": json.dumps([{"item_id": 1432006, "name": "Serpent's Tongue", "units": 1, "where": "equip"},
                                                  {"item_id": 2040001, "name": "Scroll", "units": 2, "where": "use"},
                                                  {"item_id": 1302000, "name": "Sword", "units": 2, "where": "equip"}])}
rep2 = {"buys": [{"at": iso(T0 - H), "item_id": 1432006, "name": "Serpent's Tongue", "units": 1, "price_each": 150000,
                  "fair": 482743.98},
                 {"at": iso(T0 - H), "item_id": 2040001, "name": "Scroll", "units": 2, "price_each": 10, "fair": 99},
                 {"at": iso(T0 - 3 * H), "item_id": 1302000, "name": "Sword", "units": 1, "price_each": 5, "fair": 900},
                 {"at": iso(T0 - 2 * H), "item_id": 1302000, "name": "Sword", "units": 1, "price_each": 5, "fair": 300},
                 {"at": iso(T0 + H), "item_id": 1302000, "name": "Sword", "units": 1, "price_each": 5, "fair": 700}],
        "sales": [{"at": iso(T0 + 2 * H), "item_id": 1302000, "name": "Sword", "units": 1, "net": 800}]}
fairs = {1432006: 125229, 2040001: 50, 1302000: 100}.get
h2 = {r["name"]: (r["units"], round(r["fair"]), r["worth"], r["fair_of"])
      for r in buyers.holdings(inv2, rep2, fairs, T0 + 3 * H, kinds)["items"]}
checks.append(("holdings, equipment: each copy at its own fair from its buy (the oldest sold first); not equipment: the "
               "item's fair",
               h2, {"Serpent's Tongue": (1, 482744, 482744, "copy"), "Scroll": (2, 50, 100, "item"),
                    "Sword": (2, 500, 1000, "copy")}))
inv3 = {"taken_at": iso(T0), "items": json.dumps([{"item_id": 1302000, "name": "Sword", "units": 2, "where": "equip"}])}
rep3 = {"buys": [{"at": iso(T0 - H), "item_id": 1302000, "name": "Sword", "units": 1, "price_each": 5, "fair": 700}],
        "sales": []}
r3 = buyers.holdings(inv3, rep3, fairs, T0 + H, kinds)["items"][0]
checks.append(("...a unit without a buy record: at the item's fair beside the copy's",
               (r3["units"], r3["worth"], r3["fair"], r3["fair_of"]), (2, 800, 400.0, "copies and item")))
# a row for each different copy (owner, 2026-12-24: "we have two black napolean cap but in stock it groups them together even
# though I think they are a separate variant"), and what was got at 5M or more under Held, Others whatever it's worth now
_BN = 1102008
_k = lambda luk, left: f'{_BN}|[[["ACC", 4], ["LUK", {luk}], ["WDEF", 22]], {left}]'   # noqa: E731
_ord = {1: (_k(4, 5), 2_501_471), 2: (_k(14, 0), None), 3: (_k(4, 5), 5_100_000), 4: (_k(4, 5), 2_400_000)}
_bnb = lambda oid, h, paid, fair: {"at": iso(T0 - h * H), "item_id": _BN, "name": "Black Napoleon", "units": 1, "price_each": paid,   # noqa: E731
                                  "fair": fair, "order_id": oid, "serial": f"{oid}" * 12}
_bni = lambda n: {"taken_at": iso(T0), "items": json.dumps([dict({"item_id": _BN, "name": "Black Napoleon", "units": 1, "where": "storage",   # noqa: E731
                                                                       "serial": f"{k + 1}" * 12}) for k in range(n)])}
_bnr = {"buys": [_bnb(1, 40, 50_000, 2_499_605), _bnb(2, 3, 299_999, 13_656_566)], "sales": []}
_now5 = {1: 1_440_098, 2: 4_000_000, 3: 1_440_098, 4: 1_440_098}.get
def _bn(inv, rep, **kw):  # noqa: E302
    h = buyers.holdings(inv, rep, lambda i: 300_000, T0 + H, lambda i: "equipment", copy_fair=_now5, order_of=_ord.get, **kw)
    return h, [(r.get("variant"), r.get("left"), r["units"], r["fair"], r["paid"], bool(r.get("others")), bool(r.get("held"))) for r in h["items"]]
_b1, _b1r = _bn(_bni(2), _bnr)
checks.append(("holdings: two different copies of one cap, a row each with its stats; the one got at 13.7M under Others though 4M now",
               (_b1r, _b1["worth"], _b1["held_worth"], buyers.held_counts(_b1, None)["Others"]),
               ([("LUK 14, WDEF 22, ACC 4", 0, 1, 4_000_000, 299_999, True, True), ("LUK 4, WDEF 22, ACC 4", 5, 1, 1_440_098, 50_000, False, False)],
                1_440_098, 4_000_000, 1)))
_oks = lambda *rows: [r[5:] for r in _bn(_bni(2), dict(_bnr, sell_ok=list(rows)))[1]]   # noqa: E731
checks.append(("... with the owner's OK in the account's report: in Stock again; an OK on another copy or on the bare item doesn't",
               [_oks([_BN, "2" * 10, T0]), _oks([_BN, "1" * 10, T0]), _oks([_BN, None, T0])], [[(False, False)] * 2] + [[(True, True), (False, False)]] * 2))
_CS, _S = 1702326, __import__("trade_items").SELL_OK_FROM
_csh = lambda ok: buyers.holdings({"taken_at": iso(_S), "items": "[]"}, {"sales": [], "sell_ok": ok, "buys": [   # noqa: E731
    {"at": iso(_S + 60), "item_id": _CS, "name": "Cat Soul", "units": 1, "price_each": 888_888, "fair": 5_454_545}]}, lambda i: 5e6,
    _S + H, lambda i: "NX", order_of=_ord.get)["items"][0].get("others")
checks.append(("... an NX item: under Others, in Stock with an OK given after its buy, not by one from before it",
               [_csh([]), _csh([[_CS, None, _S + 90]]), _csh([[_CS, None, _S + 30]])], [True, None, True]))
_b3 = _bn(_bni(4), {"buys": _bnr["buys"] + [_bnb(3, 2, 10, 4_900_000), _bnb(4, 1, 30, 2_000_000)], "sales": []})[1]
checks.append(("... two of the same copy: one row; the third, the page's fair 5.1M at its buy, apart under Others",
               [(r[0][:6], r[2], r[4], r[5]) for r in _b3], [("LUK 14", 1, 299_999, True), ("LUK 4,", 2, 25_015, False), ("LUK 4,", 1, 10, True)]))
for _ser, _want in (({_BN: {"2" * 10}}, [("LUK 14", 1, "storage"), ("LUK 4,", 0, "equip")]), ({}, [("LUK 14", 0, "equip"), ("LUK 4,", 1, "storage")])):
    _b4 = _bn(_bni(2), _bnr)[0]["items"]
    buyers.place(_b4, {"units": {_BN: 1}, "held_units": {}, "serials": _ser}, lambda i: "equipment")
    checks.append((f"place: one of the two stored, {'by its serial' if _ser else 'no serials sent: the one held longest'}; the other in its tab",
                   [(r["variant"][:6], r["stored"], r["where"]) for r in _b4], _want))
r4 = buyers.holdings(inv3, {"buys": [dict(rep3["buys"][0], fair=None)], "sales": []}, fairs, T0 + H, kinds)["items"][0]
checks.append(("...a buy without its fair: the item's fair, as before", (r4["fair"], r4["worth"], r4["fair_of"]),
               (100, 200, "item")))

# buyers.view: the dot and status of an account taking orders, one in shop sell only mode, one not taking orders, one down
db = sqlite3.connect(os.path.join(tempfile.mkdtemp(), "ops.db"))
db.executescript("""
    CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, machine TEXT, seen_at TEXT, channel INTEGER,
        room INTEGER, seller TEXT, title TEXT, slot INTEGER, item_id INTEGER, item_name TEXT, price INTEGER,
        bundle_size INTEGER, units INTEGER, buy_limit REAL, fair REAL, expected_profit REAL, status TEXT, claimed_by TEXT,
        claimed_at TEXT, result TEXT, done_at TEXT, serial TEXT, lows TEXT);
    CREATE TABLE traders (account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, mesos INTEGER, available INTEGER,
        in_game INTEGER, slots INTEGER, store_open INTEGER, held INTEGER, note TEXT);
    CREATE TABLE inventory (id INTEGER PRIMARY KEY, machine TEXT, taken_at TEXT, reason TEXT, mesos INTEGER, items TEXT,
        received_at TEXT);
""")
db.executescript(buyers.SCHEMA)
fresh = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"
db.execute(f"INSERT INTO traders VALUES ('Brahma', 'pc1', {fresh}, 5, 1, 1, 18, 1, 0, NULL)")
db.execute(f"INSERT INTO traders VALUES ('Counterfeits', 'pc2', {fresh}, 5, 0, 1, 12, 1, 0, "
           "'shop sell only mode until 2026-12-02 11:46')")
db.execute(f"INSERT INTO traders VALUES ('Third', 'pc3', {fresh}, 5, 0, 0, 18, 0, 0, NULL)")
db.execute("INSERT INTO traders VALUES ('Gone', 'pc4', strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 hours'), 5, 0, 1, 18, 1, "
           "0, 'shop sell only mode')")
db.commit()
v = buyers.view(db, 12, lambda i: None, lambda i: None)
got = {a["account"]: (a["live"], a["up"], a["sell_only"], a["status"]) for a in v["accounts"]}
checks.append(("view: takes orders: live; shop sell only: up, not live, its note in the status; not available: says so; "
               "down: down", got,
               {"Brahma": (True, True, False, "in its store"),
                "Counterfeits": (False, True, True, "in its store · shop sell only mode until 2026-12-02 11:46: no buy orders"),
                "Third": (False, True, False, "logged out · not taking buy orders"),
                "Gone": (False, False, False, "down")}))

# the report as the server keeps it: the listed spans with it, so the tab's holdings have them (they were dropped at first:
# buyers.report kept only since/online/active/buys/sales, and the column stayed "—")
db.execute("INSERT INTO inventory (machine, taken_at, reason, items) VALUES ('pc1', ?, 'store opening', ?)",
           (iso(T0 - 2 * H), json.dumps([{"item_id": 8, "name": "Scroll B", "units": 1}])))
db.commit()
buyers.report(db, {"machine": "pc1", "account": "Brahma", "verdicts": [], "online": [], "active": [], "buys": [],
                   "sales": [], "listed": [[8, "Scroll B", T0, T0 + 2 * H]], "listed_since": T0, "listed_units": [1]})
kept = json.loads(db.execute("SELECT body FROM buyer_reports WHERE account = 'Brahma'").fetchone()[0])
hb = next(a for a in buyers.view(db, 12, lambda i: 10, lambda i: None, now=T0 + 6 * H)["accounts"]
          if a["account"] == "Brahma")["holdings"]
checks.append(("report kept with its listed spans; the view's holdings use them",
               (kept.get("listed"), kept.get("listed_since"), hb["listed_since"], [(r["name"], r["listed_h"]) for r in hb["items"]],
                kept.get("listed_units")),
               ([[8, "Scroll B", T0, T0 + 2 * H]], T0, iso(T0), [("Scroll B", 2.0)], [1])))

# the trades table's "missed altogether" (owner, 2026-12-05): every market sale in the window with no buy order of ours,
# newest first; one an order went for (missed or bought) is that order's row, not this list's
edge = sqlite3.connect(":memory:")
edge.executescript(buyers.EDGE_SCHEMA)
nowt = time.time()
for n, (seller, iid, ago_h) in enumerate([("Ordered", 7, 1), ("Nobody", 8, 2), ("Nobody", 9, 0.5), ("Old", 10, 30)]):
    sold = iso(nowt - ago_h * H)
    edge.execute("INSERT INTO offers VALUES (?, ?, ?, 'etc', ?, 100, 1, 1000, 1, 2, ?, ?, ?, 1, NULL, NULL)",
                 (buyers.offer_key(seller, iid, 100 / 1, None), iid, f"Item {iid}", seller, sold, sold, sold))   # (each as edge_update: price / bundle)
db.execute("INSERT INTO buy_orders (created_at, seller, item_id, item_name, price, bundle_size, units, status, result) "
           "VALUES (?, 'ordered', 7, 'Item 7', 100, 1, 1, 'done', 'gone')", (iso(nowt - 1.2 * H),))
seen = iso(nowt - 3 * H)   # (a listing never seen sold: still one the buy rule would take; owner, 2026-12-05)
edge.execute("INSERT INTO offers VALUES (?, 11, 'Item 11', 'etc', 'Up', 100, 4, 1000, 1, 2, ?, ?, NULL, NULL, NULL, NULL)",
             (buyers.offer_key("Up", 11, 100 / 1, None), seen, seen))
un = buyers.edge_view(edge, db, 24, lambda i: "etc", now=nowt)["unordered"]
checks.append(("edge: every listing the buy rule would take first seen in the window with no order of ours, sold or not, "
               "newest first, at its whole listing", [(r["item_id"], r["units"]) for r in un], [(9, 1), (8, 1), (11, 4)]))

# the scrapers' "no order" offers, sent with the orders (owner, 2026-12-09: "when we scan a shop it should immediately tell
# us a buy order or no-order and have them share a path"): kept at once, first reason kept, sold once read sold
import trade_items  # noqa: E402
old = sqlite3.connect(":memory:")   # (an edge.db made before 2026-12-09: no why column, added on the first no-order)
old.execute("CREATE TABLE offers (key TEXT PRIMARY KEY, item_id INTEGER, name TEXT, kind TEXT, seller TEXT, each REAL, "
            "units INTEGER, fair REAL, channel INTEGER, room INTEGER, first_seen TEXT, last_seen TEXT, sold_at TEXT, "
            "sold_units INTEGER)")
t1, t2 = iso(nowt - 0.5 * H), iso(nowt - 0.2 * H)
no = lambda seen, sold, why, **k: dict({"seen_at": seen, "channel": 3, "room": 4, "seller": "Skip", "item_id": 12, "item_name": "Item 12",
                                         "price": 300, "bundle_size": 3, "units": 3, "fair": 200, "serial": None,
                                         "no_order": why, "sold": sold}, **k)
buyers.no_orders(old, [no(t1, False, "stock limit reached (5 of 5 held)"), no(t2, True, "sold before we read it"),
                       no(t2, True, "sold before we read it", seller="Gone", item_id=13, item_name="Item 13"),
                       no(t2, True, "x", item_id=sorted(trade_items.NOT_TRADED)[0] if trade_items.NOT_TRADED else -1),
                       no(None, True, "x", item_id=14), no(t2, True, "x", item_id=15, price="bad")], lambda i: "etc")
un = {r["item_id"]: r for r in buyers.edge_view(old, db, 24, lambda i: "etc", now=nowt)["unordered"]}
checks.append(("no orders: kept as they come (each = price / bundle), a later sending of the same offer keeps its first "
               "time and reason and marks it sold; not-traded, timeless and bad-price ones left out",
               {i: (r["each"], r["first_seen"], r["sold_at"], r["why"]) for i, r in un.items() if i not in (9, 8, 11)},
               {12: (100.0, t1, t2, "stock limit reached (5 of 5 held)"), 13: (100.0, t2, t2, "sold before we read it")}))

# the low line's numbers at a no-order's first sighting (central_server._judge_no_order), kept and shown: the page leaves
# one the line refuses out of the market edge (owner, 2026-12-09: "anything that is considered market edge should be
# things we would trade"); an edge.db made before gets the column
L1 = {"30": [120.0, 3], "60": [110.0, 5], "each": 100.0, "over": False, "on": True}
L2 = dict(L1, each=110.0, over=True)
buyers.no_orders(old, [no(t2, True, "sold before we read it", item_id=16, lows=L1),
                       no(t2, True, "sold before we read it", item_id=16, lows=L2),
                       no(t2, True, "sold before we read it", item_id=17, seller="Over", price=330, lows=L2)], lambda i: "etc")
un = {r["item_id"]: r for r in buyers.edge_view(old, db, 24, lambda i: "etc", now=nowt)["unordered"]}
checks.append(("no orders: the low line's numbers at the first sending kept and shown; none before them; one sold before "
               "we read it that the line refuses not shown (no real offer: owner, 2026-12-21)",
               ({i: un[i]["lows"] for i in (12, 16)}, 17 in un), ({12: None, 16: L1}, False)))

# items the buyer never buys (owner, 2026-12-09, AP Reset Scroll: "why are we even buy triggering it"): an NX item
# untradable after a trade by the server's labels or by the scraper's reason, left out as they come and when shown
nb = sqlite3.connect(":memory:")
buyers.no_orders(nb, [no(t2, True, "sold before we read it", item_id=20),
                      no(t2, False, "an NX item untradable after a transaction (its tooltip): never bought", item_id=21),
                      no(t2, False, "an NX item whose tooltip couldn't be read (untradable after a transaction or not): not bought",
                         item_id=22), no(t2, False, "stock limit reached (5 of 5 held)", item_id=23)],
                 lambda i: "NX", untradable={20})
nb.execute("INSERT INTO offers (key, item_id, name, kind, seller, each, units, fair, channel, room, first_seen, last_seen) "
           "VALUES ('k24', 24, 'Item 24', 'NX', 'Skip', 100, 1, 200, 3, 4, ?, ?)", (t2, t2))   # (kept before the label)
checks.append(("no orders: an NX item untradable after a trade (the server's label, the scraper's reason) never shown; "
               "one whose tooltip couldn't be read yet and other reasons shown",
               sorted(r["item_id"] for r in buyers.edge_view(nb, db, 24, lambda i: "NX", now=nowt, untradable={20, 24})["unordered"]),
               [22, 23]))

# a Trades row's seconds since its room was visited before (owner, 2026-12-09: "how long ago the room was last scraped";
# "lets just have that value for all buy orders and no trades"): the end of the room's visit before, any PC's, from the
# crawls (room visits), not the shop reads (a visit opens only shops it hasn't read: most open none)
cs = sqlite3.connect(":memory:")
cs.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, channel INTEGER, room INTEGER)")
cs.executemany("INSERT INTO crawls (started_at, finished_at, channel, room) VALUES (?, ?, ?, ?)",
               [("2026-12-09T14:59:00-06:00", "2026-12-09T14:59:20-06:00", 7, 1),   # (an older visit)
                ("2026-12-09T21:07:40Z", "2026-12-09T21:07:48Z", 7, 1),   # (the visit before: opened no shop)
                ("2026-12-09T21:09:55Z", "2026-12-09T21:10:30Z", 7, 1),   # (its own visit: ends after its read)
                ("2026-12-09T21:09:30Z", "2026-12-09T21:09:59Z", 7, 2),   # (another room)
                ("2026-12-09T21:11:00Z", None, 7, 1),   # (after it)
                ("2026-12-09T21:05:00Z", None, 8, 8)])   # (a visit with no end: its start)
lr = [{"key": "a", "first_seen": "2026-12-09T21:10:00Z", "channel": 7, "room": 1},
      {"key": "b", "first_seen": "2026-12-09T21:10:00Z", "channel": 7, "room": 3}, {"key": "c", "first_seen": "2026-12-09T21:10:00Z"},
      {"key": "d", "first_seen": "2026-12-09T15:10:00-06:00", "channel": 8, "room": 8}]
cache = {}
buyers.room_last_read(cs, lr, cache)
checks.append(("no orders: Last read = from the read back to the end of the room's visit before (not its own); none in "
               "6 h None; no room left out; a visit with no end by its start; cached",
               ([r.get("last_read_s", "-") for r in lr], dict(cache)), ([132, None, "-", 300], {"a": 132, "b": None, "d": 300})))
od = [{"id": 5, "seen_at": "2026-12-09T15:09:59-06:00", "created_at": "2026-12-09T21:10:01Z", "channel": 7, "room": 1},
      {"id": 6, "seen_at": None, "created_at": "2026-12-09T21:10:01Z", "channel": 7, "room": 1}]
buyers.room_last_read(cs, od, cache, ident=lambda r: ("order", r["id"]), at=("seen_at", "created_at"))
checks.append(("buy orders too: by when the scraper saw the shop (else when the order was made); cached by order",
               ([r["last_read_s"] for r in od], cache.get(("order", 5))), ([131, 133], 131)))

# a 1 h window (owner, 2026-12-04: "add a 1h window for the buyers tab"): the view answers for it
v1 = buyers.view(db, 1, lambda i: None, lambda i: None)
checks.append(("a 1 h window: the view answers for it", (isinstance(v1.get("orders"), list), len(v1["orders"]) <= len(v["orders"])),
               (True, True)))

# lots_of by the copy's serial (owner, 2026-12-09, Counterfeits' Blue Sauna Robe: paid 560,000, "sold" at 112,999): a
# 12-01 copy gone with no sale logged pushed every later sale one copy back; a sale with its copy's serial is that copy's
R, day = 1050010, 86400
robe = lambda at, each, ser: {"at": iso(at), "item_id": R, "name": "Blue Sauna Robe", "units": 1, "price_each": each,
                              "fair": None, "serial": ser}
rbuys = [robe(T0, 24999, "cae4e17a1eae4721"), robe(T0 + 4 * day, 488888, "42c8d506426da013"),
         robe(T0 + 5 * day, 400000, "b14b44a71674da00"), robe(T0 + 7 * day, 560000, "94f8925f33f9c512"),
         robe(T0 + 8 * day, 9000, "80918e25ca58f20b"), robe(T0 + 8 * day + H, 18000, "f1afe0dde7dddd1d")]
rsale = lambda at, net, ser: {"at": iso(at), "item_id": R, "name": "Blue Sauna Robe", "units": 1, "paid": net, "net": net,
                              "serial": ser}
rsales = [rsale(T0 + 4 * day + 600, 1125200, "42c8d506426da013"), rsale(T0 + 5 * day + 600, 939930, "b14b44a71674da00"),
          rsale(T0 + 7 * day + 600, 1328900, "94f8925f33f9c512"), rsale(T0 + 8 * day + 2 * H, 109610, "80918e25ca58f20b")]
fl, held = buyers.lots_of(rbuys, rsales)
checks.append(("the robes: each sale its own copy's (the 560k sold at 1,369,999, the 112,999 sale the 9,000 copy's)",
               [(f["paid"], f["profit"]) for f in fl], [(488888, 636312), (400000, 539930), (560000, 768900), (9000, 100610)]))
checks.append(("...the copy gone without a sale and the one not sold held", [x[2] for x in held[R]], [24999, 18000]))
fl, held = buyers.lots_of(rbuys, [dict(x, serial=None) for x in rsales])
checks.append(("...without serials: the oldest unit as before (the 112,999 sale on the 560k copy)",
               [f["paid"] for f in fl], [24999, 488888, 400000, 560000]))
fl, _ = buyers.lots_of(rbuys, [dict(rsales[0], serial=None)] + rsales[1:])
checks.append(("...a sale without one takes the oldest unit no serial sale takes", [f["paid"] for f in fl],
               [24999, 400000, 560000, 9000]))
fl, _ = buyers.lots_of(rbuys, [dict(rsales[3], serial="000000" + "80918e25ca")])
checks.append(("...a serial read in its old form ('000000' and its first 10) is the same copy", [f["paid"] for f in fl], [9000]))
fl, _ = buyers.lots_of(rbuys[4:], [rsales[3]], opens={R: [(T0 + 8 * day + 1.5 * H, T0 + 8 * day + 3 * H, 1)]})
checks.append(("...the store's time follows the copy that sold (the opening's one unit put on the oldest held)",
               [(f["paid"], f["listed_s"]) for f in fl], [(9000, 1800.0)]))

# buyers.py's and buyer_report.py's own checks (flips matched to the oldest unit bought, holdings, the result-text
# verdicts; input seconds joined into stretches, no-trip verdicts)
for name, fn in (("buyers.selfcheck", buyers.selfcheck), ("buyer_report.selfcheck", buyer_report.selfcheck)):
    try:
        fn()
        checks.append((name, True, True))
    except AssertionError as e:
        checks.append((name, repr(e), True))

# an order judged by a buyer's report: out of its todo, into the view with its verdict, account and loss
jd = sqlite3.connect(os.path.join(tempfile.mkdtemp(), "ops.db"))
jd.executescript("""
    CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, machine TEXT, seen_at TEXT, channel INTEGER,
        room INTEGER, seller TEXT, title TEXT, slot INTEGER, item_id INTEGER, item_name TEXT, price INTEGER,
        bundle_size INTEGER, units INTEGER, buy_limit REAL, fair REAL, expected_profit REAL, status TEXT, claimed_by TEXT,
        claimed_at TEXT, result TEXT, done_at TEXT, serial TEXT, lows TEXT);
    CREATE TABLE traders (account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, mesos INTEGER, available INTEGER,
        in_game INTEGER, slots INTEGER, store_open INTEGER, held INTEGER, note TEXT);
    CREATE TABLE inventory (id INTEGER PRIMARY KEY, machine TEXT, taken_at TEXT, reason TEXT, mesos INTEGER, items TEXT,
        received_at TEXT);
""")
jd.executescript(buyers.SCHEMA)
jd.execute("INSERT INTO traders VALUES ('Brahma', 'pc1', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 5000, 1, 1, 18, 1, 0, NULL)")
jd.execute("INSERT INTO buy_orders (id, created_at, seen_at, channel, room, seller, item_id, item_name, price, bundle_size, "
           "units, fair, expected_profit, status, claimed_by, claimed_at, result, done_at) VALUES (1, strftime('%Y-%m-%dT%H:"
           "%M:%SZ', 'now', '-1 hours'), NULL, 3, 4, 'S', 7, 'Scroll', 100, 1, 1, 500, 380, 'done', 'pc1', NULL, "
           "'not bought: sold before the click', strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 hours'))")
checks.append(("todo: the order without a verdict", [o["id"] for o in buyers.todo(jd, "pc1", 24)["orders"]], [1]))
buyers.report(jd, {"machine": "pc1", "account": "Brahma", "verdicts": [
    {"id": 1, "verdict": "sold_inside", "detail": "sold 2.0 s after we came in", "others": ["x"], "sold_after_s": 2.0}],
    "online": [[0, 4e9]], "active": [], "buys": [], "sales": []})
checks.append(("todo: judged, so left out", buyers.todo(jd, "pc1", 24)["orders"], []))
vj = buyers.view(jd, 12, lambda i: None, lambda i: "stat scroll")
checks.append(("view: the verdict, the account and the loss by reason",
               (vj["orders"][0]["verdict"], vj["orders"][0]["account"], vj["missed"], vj["accounts"][0]["online_h"],
                vj["accounts"][0]["status"]),
               ("sold_inside", "Brahma", {"sold_inside": [1, 380]}, 12.0, "in its store")))
# a race (owner, 2026-12-11: "buyers tab should just show the total time from first account that went for order to when
# first account see it or buy it"): the racer judges its own try too; the row's times are the first account's in the shop
# from the first claim, its verdict and account the claimer's
jd.execute("ALTER TABLE buy_orders ADD COLUMN raced_by TEXT")
jd.execute("INSERT INTO traders VALUES ('Illusionists', 'pc2', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 5000, 1, 1, 18, 0, 0, "
           "NULL)")
jd.execute("INSERT INTO buy_orders (id, created_at, channel, room, seller, item_id, item_name, price, bundle_size, units, "
           "status, claimed_by, claimed_at, result, done_at, raced_by) VALUES (2, '2026-12-11T13:48:19Z', 13, 13, 'C', 7, "
           "'Scroll', 149999, 1, 1, 'done', 'pc1', '2026-12-11T13:48:19Z', 'not bought: sold before the click', "
           "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), '[\"pc2\"]')")
jd.execute("UPDATE buy_orders SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-30 minutes'), claimed_at = "
           "strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-30 minutes') WHERE id = 2")
t0 = jd.execute("SELECT claimed_at FROM buy_orders WHERE id = 2").fetchone()[0]
at = lambda s: datetime.fromtimestamp(buyers.utc(t0) + s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")  # noqa: E731
checks.append(("todo: the race's claimer and its racer each get it", (
    [o["id"] for o in buyers.todo(jd, "pc1", 24)["orders"]], [o["id"] for o in buyers.todo(jd, "pc2", 24)["orders"]]),
    ([2], [2])))
buyers.report(jd, {"machine": "pc1", "account": "Brahma", "verdicts": [
    {"id": 2, "verdict": "sold_before", "detail": "in the shop: CreedBratton", "entered_at": at(17.2)}],
    "online": [], "active": [], "buys": [], "sales": []})
r = buyers.report(jd, {"machine": "pc2", "account": "Illusionists", "verdicts": [
    {"id": 2, "verdict": "sold_inside", "detail": "x", "entered_at": at(9.1)}], "online": [], "active": [], "buys": [],
    "sales": []})
o2 = next(o for o in buyers.view(jd, 12, lambda i: None, lambda i: "stat scroll")["orders"] if o["id"] == 2)
checks.append(("a race: the first in the shop (Illusionists, 9.1 s after the first claim) on the claimer's row",
               (r, o2["to_shop_s"], o2["first_in"], o2["account"], o2["verdict"], buyers.todo(jd, "pc2", 24)["orders"]),
               ({"verdicts": 1}, 9.1, "Illusionists", "Brahma", "sold_before", [])))

# an order the buyer turned down before any trip, judged "no_packets" by a PC on older code (order 5103, 2026-12-14: "not an
# item we buy"): not tried, never a missed buy (buyers.TURNED_DOWN)
jd.execute("INSERT INTO buy_orders (id, created_at, channel, room, seller, item_id, item_name, price, bundle_size, units, "
           "expected_profit, status, claimed_by, claimed_at, result, done_at) VALUES (3, strftime('%Y-%m-%dT%H:%M:%SZ', "
           "'now', '-20 minutes'), 12, 3, 'DeepAug', 1442013, 'Ascetic Path', 66666, 1, 1, 137033, 'done', 'pc1', "
           "strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-20 minutes'), 'not an item we buy (trade_items.buy_ids; the sending PC "
           "hasn''t pulled the list?)', strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-20 minutes'))")
buyers.report(jd, {"machine": "pc1", "account": "Brahma", "verdicts": [{"id": 3, "verdict": "no_packets"}], "online": [],
                   "active": [], "buys": [], "sales": []})
v3 = buyers.view(jd, 12, lambda i: None, lambda i: "equipment")
checks.append(("a turned-down order judged no_packets: shown not tried, not counted missed",
               (next(o for o in v3["orders"] if o["id"] == 3)["verdict"], "no_packets" in v3["missed"]),
               ("not_tried", False)))

# a missed order's screenshots (buyer.miss_shot; owner, 2026-12-02: "when we are getting new error or missing trades we are
# taking screenshot for investigation"): the opening frame and the screen now, once an order, as failure shots
import numpy as np  # noqa: E402
import buyer  # noqa: E402
import shop_reader as sr  # noqa: E402
shots = tempfile.mkdtemp()
grab, cpath = sr.grab, sr.capture_path
sr.grab = lambda hwnd: np.zeros((4, 4, 3), np.uint8)
sr.capture_path = lambda kind, what=None, **k: os.path.join(shots, f"{kind}_{what}.png")
try:
    buyer.miss_shot(1, 801, "not bought: sold before the click", (np.ones((4, 4, 3), np.uint8),))
    buyer.miss_shot(1, 801, "again")
    for _ in range(50):
        if len(os.listdir(shots)) >= 2:
            break
        time.sleep(0.05)
    time.sleep(0.2)
    checks.append(("miss_shot: the opening frame and the screen now, once an order, named for the order",
                   sorted(os.listdir(shots)), ["failed_order801_1_not bought: sold before the click.png",
                                               "failed_order801_2_not bought: sold before the click.png"]))
    # a shop not there: the room ringed where the order's sign point puts the shop (owner, 2026-12-16)
    sr.grab = lambda hwnd: np.full((768, 1366, 3), 90, np.uint8)
    buyer.miss_shot(1, 802, "not seen", spot=(400, 300))
    buyer.miss_shot(1, 803, "not seen", spot=(None, None))   # (an order without its point: the room as it is)
    ringed, plain = (os.path.join(shots, f"failed_order{i}_1_not seen.png") for i in (802, 803))
    for _ in range(100):
        if os.path.exists(plain) and buyer._SAVE_Q.empty():
            break
        time.sleep(0.05)
    time.sleep(0.2)
    f, (cx, cy, r) = buyer.cv2.imread(ringed), (400 + buyer.SHOP_RING[0], 300 + buyer.SHOP_RING[1], buyer.SHOP_RING[2])
    checks.append(("miss_shot with the shop's point: a red ring round it, the shop's place itself left clear; none without one",
                   ([f[y, x].tolist() for x, y in ((cx + r, cy), (cx - r, cy), (cx, cy + r))], f[cy, cx].tolist(),
                    bool((buyer.cv2.imread(plain) == 90).all())), ([[0, 0, 255]] * 3, [90, 90, 90], True)))
finally:
    sr.grab, sr.capture_path = grab, cpath

# ... and on the tab whoever of the buyers took them (order 8065, 2026-12-27: claimed by Brahma, logged out in the middle of
# the trip; the room's picture was Counterfeits', and the tab said there was none)
import central_server  # noqa: E402
was = central_server.PC_SHOTS
central_server.PC_SHOTS = tempfile.mkdtemp()
try:
    for m, n in (("linux-home-2-D", "190004_order8065_1_not_seen.jpg"), ("linux-home-2-H", "185959_order8065_1_x.jpg"),
                 ("linux-home-2-H", "185959_order80651_1_x.jpg"), ("old-buyer", "120000_order7_1_x.jpg")):
        os.makedirs(os.path.join(central_server.PC_SHOTS, m), exist_ok=True)
        open(os.path.join(central_server.PC_SHOTS, m, n), "wb").close()
    checks.append(("order_shots: every buyer's pictures of the order, the first taken first, no other order's; a PC no longer a "
                   "buyer by the claim; none: an empty list",
                   ([(s["account"], s["name"][:6]) for s in central_server.order_shots(8065, "linux-home-2-H")],
                    [(s["machine"], s["account"]) for s in central_server.order_shots(7, "old-buyer")],
                    central_server.order_shots(9, None)),
                   ([("Brahma", "185959"), ("Counterfeits", "190004")], [("old-buyer", None)], [])))
finally:
    central_server.PC_SHOTS = was

# the Trades rows the buy rule as it stands wouldn't take (owner, 2026-12-14: "Yes, filter them"): rule_skips by its
# kind's minimum profit a unit, and an equipment copy by its identical sales on the buyers' table; view and edge_view leave
# them out, a bought order stays
import pricing  # noqa: E402
sk = lambda c=None, t=None, **k: buyers.rule_skips(dict({"kind": "equipment", "item_id": 1302000, "fair": 200_000,  # noqa: E731
                                                          "each": 50_000, "serial": None, "seller": "S"}, **k), c, t)
cc = sqlite3.connect(":memory:")
cc.execute("CREATE TABLE listings (id INTEGER PRIMARY KEY, serial TEXT, stats TEXT, upgrades INTEGER, item_id INTEGER DEFAULT 1302000)")
cc.execute("INSERT INTO listings (serial, stats) VALUES ('abc', ?)",
           (json.dumps({"Weapon Def.": {"value": 47}, "Remaining Enhancements": {"value": 7}}),))
gk = json.dumps([[["WDEF", 47]], 7])
tab = lambda n: {"items": {"1302000": {gk: {"s": [[100_000, f"o{i}", f"s{i}"] for i in range(n)], "a": []}}}}  # noqa: E731
checks.append(("rule_skips: equipment at 80k+ a copy kept, under it skipped; NX at its 10k, a scroll at 20k; a copy with "
               "no identical sale by others skipped (BUY_MIN 1 since OWNER_DECISIONS 302: 1 and 2 kept), enough or stats unknown kept",
               (sk(), sk(fair=100_000), sk(kind="NX", fair=30_000, each=15_000),
                sk(kind="stat scroll", fair=30_000, each=15_000), sk(cc, tab(0), serial="abc"), sk(cc, tab(1), serial="abc"),
                sk(cc, tab(2), serial="abc"), sk(cc, tab(3), serial="abc"), sk(cc, tab(2), serial="zzz")),
               (False, pricing.KINDS["Equipment"]["min_profit"] > 47_000, False, True, True, False, False, False, False)))
checks.append(("... a star or bullet set (the tab's \"stars\") at equipment's 80k a set; any other kind at 20k",
               (sk(kind="stars", item_id=2330000, fair=100_000), sk(kind="stars", item_id=2070005, fair=200_000),
                sk(kind="etc", item_id=4000000, fair=100_000), sk(kind=None, item_id=4000000, fair=60_000)),
               (True, False, False, True)))
fk = sqlite3.connect(":memory:")
fk.executescript(db.execute("SELECT group_concat(sql, ';') FROM sqlite_master WHERE type = 'table' AND name IN "
                            "('buy_orders', 'traders', 'inventory')").fetchone()[0])
fk.executescript(buyers.SCHEMA)
for oid, price, result in ((1, 50_000, "not bought: sold before the click"), (2, 150_000, "not bought: sold before the click"),
                           (3, 150_000, "bought 1 at 150000")):
    fk.execute("INSERT INTO buy_orders (id, created_at, seller, item_id, item_name, price, bundle_size, units, fair, status, "
               "result) VALUES (?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 hours'), 'S', 1302000, 'Sword', ?, 1, 1, "
               "200000, 'done', ?)", (oid, price, result))
fe = sqlite3.connect(":memory:")
fe.executescript(buyers.EDGE_SCHEMA)
for seller, each in (("A", 50_000), ("B", 150_000)):
    fe.execute("INSERT INTO offers (key, item_id, name, kind, seller, each, units, fair, first_seen, last_seen) VALUES "
               "(?, 1302000, 'Sword', 'equipment', ?, ?, 1, 200000, ?, ?)",
               (buyers.offer_key(seller, 1302000, each, None), seller, each, iso(nowt - H), iso(nowt - H)))
rs = lambda r: buyers.rule_skips(r)  # noqa: E731
checks.append(("view and edge_view with skips: the not-bought order and the no-order under the minimum left out, the "
               "bought one kept; without skips all shown",
               ([o["id"] for o in buyers.view(fk, 12, lambda i: None, lambda i: "equipment", skips=rs)["orders"]],
                [r["seller"] for r in buyers.edge_view(fe, fk, 24, lambda i: "equipment", now=nowt, skips=rs)["unordered"]],
                len(buyers.view(fk, 12, lambda i: None, lambda i: "equipment")["orders"])),
               ([3, 1], ["A"], 3)))
# (one our rules refused when it came up stays: the tab's Refused table; owner, 2026-12-16: "so it has all the refused orders there")
fk.execute("UPDATE buy_orders SET result = 'skipped: not a buy at our list price: a unit brings 44,030' WHERE id = 2")
fe.execute("UPDATE offers SET lows = ? WHERE seller = 'B'", (json.dumps({"cut": True, "over": False, "on": True}),))
got_o = buyers.view(fk, 12, lambda i: None, lambda i: "equipment", skips=rs)
got_e = buyers.edge_view(fe, fk, 24, lambda i: "equipment", now=nowt, skips=rs)["unordered"]
checks.append(("... but one the server refused at the time stays on the tab, order and no-order alike, and is no missed buy",
               ([(o["id"], o["verdict"]) for o in got_o["orders"]], "refused" in got_o["missed"],
                sorted(r["seller"] for r in got_e)),
               ([(3, "bought"), (2, "refused"), (1, "sold_before")], False, ["A", "B"])))
fe.execute("UPDATE offers SET lows = ? WHERE seller = 'B'", (json.dumps({"cut": False, "over": True, "on": False}),))
checks.append(("... over the low line while it was off: not refused, left out as before",
               [r["seller"] for r in buyers.edge_view(fe, fk, 24, lambda i: "equipment", now=nowt, skips=rs)["unordered"]], ["A"]))

# a trade's chart: an equipment buy's own copy, by its order's low key, also when its serial's stats aren't in the listings
# (owner, 2026-12-19: "make sure the graph showing on buyer tab is always the right one for that exact buy"; order 6437)
co = sqlite3.connect(":memory:")
co.execute("CREATE TABLE buy_orders (id INTEGER, item_id INTEGER, item_name TEXT, serial TEXT, seller TEXT, low_key TEXT, "
           "created_at TEXT DEFAULT '2026-12-18T00:00:00Z')")
cc = sqlite3.connect(":memory:")
cc.execute("CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, item_id INTEGER, serial TEXT, stats TEXT, upgrades INTEGER)")
cc.execute("CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT)")
LK = '1002146|[[["INT", 5], ["MDEF", 22], ["WDEF", 19]], 7]'
co.executemany("INSERT INTO buy_orders (id, item_id, item_name, serial, seller, low_key) VALUES (?, ?, ?, ?, ?, ?)", [(6437, 1002146, "Brown Guiltian", "ce0d", "P", LK),
                                                                   (6438, 1002146, "Brown Guiltian", "ce0e", "P", None)])
c1, c2 = (buyers.chart(co, cc, {}, o, lambda i: True) for o in (6437, 6438))
checks.append(("chart: the order's own copy (its low key), no \"weren't read\"; no key and no stats: the item's chart",
               [c1["chart"], "copy" in c1, c1["note"], c2["chart"], c2["copy"]],
               [["variants", LK], False, None, ["fair", "1002146"], None]))

# ... and a row about the past shows the copy as it was then, plot and stats line alike, whatever a later owner has made of
# it under the same serial (owner, 2026-12-23: "I want this to extend to all items"; Black Napoleon 04eb925f36: sold at
# 07:57:31 as LUK 3 with 5 slots left, put up by its buyer at 08:16:23 as LUK 13 with none left). Here bought back after
cc.execute("CREATE TABLE game_items (item_id INTEGER, upgrade_slots INTEGER, "
           + ", ".join(f"{c} INTEGER" for c in sorted({c for _, _, c in buyers.COPY_STATS})) + ")")
cc.execute("INSERT INTO game_items (item_id, upgrade_slots, luk) VALUES (1102008, 5, 3)")
SER, NAP = "04eb925f36f9c512", lambda luk, left: f'1102008|[[["LUK", {luk}]], {left}]'  # noqa: E731
for sid, at_, luk, left, up in ((1, "2026-12-23T05:28:23.498000+00:00", 3, 5, 0), (2, "2026-12-23T07:57:31Z", 3, 5, 0),
                                (3, "2026-12-23T02:16:23-06:00", 13, 0, 5)):
    cc.execute("INSERT INTO scans VALUES (?, ?)", (sid, at_))
    cc.execute("INSERT INTO listings (scan_id, item_id, serial, stats, upgrades) VALUES (?, 1102008, ?, ?, ?)",
               (sid, SER, json.dumps({"LUK": {"value": luk}, "Remaining Enhancements": {"value": left}}), up))
co.executemany("INSERT INTO buy_orders VALUES (?, 1102008, 'Black Napoleon', ?, 'P', ?, ?)",
               [(1, SER, NAP(3, 5), "2026-12-23T05:28:23Z"), (2, SER, None, "2026-12-23T05:28:23Z"),
                (3, SER, NAP(13, 0), "2026-12-23T08:16:23Z"), (4, SER, None, "2026-12-23T08:16:23Z")])
seen = lambda c: (c["chart"][1], c["copy"] and (c["copy"]["stats"][0][1], c["copy"]["left"], c["copy"]["upgrades"]))  # noqa: E731
eqc = lambda order=None, **k: seen(buyers.chart(co, cc, {}, order, lambda i: True, **k))  # noqa: E731
plain, scrolled = (NAP(3, 5), (3, 5, 0)), (NAP(13, 0), (13, 0, 5))
sold_ = lambda at=None: eqc(item=1102008, serial=SER[:10], at=at)  # noqa: E731
checks.append(("chart: the copy as it was at the row's time, plot and stats the same copy's: sold plain (its buyer scrolled it "
               "since), sold again scrolled; no time (an older page): the newest of both",
               (sold_("2026-12-23T07:57:31Z"), sold_("2026-12-23T09:00:00Z"), sold_()), (plain, scrolled, scrolled)))
checks.append(("... an order's by its own time, with and without its low key (its time in whole seconds, the read's not)",
               [eqc(o) for o in (1, 2, 3, 4)], [plain, plain, scrolled, scrolled]))
oe = sqlite3.connect(":memory:")
oe.executescript(buyers.EDGE_SCHEMA)
for who, at_ in (("P", "2026-12-23T05:28:23Z"), ("D", "2026-12-23T08:16:23Z"), ("E", "2026-12-23T05:00:00Z")):
    oe.execute("INSERT INTO offers (key, item_id, name, seller, first_seen) VALUES (?, 1102008, 'Black Napoleon', ?, ?)",
               (buyers.offer_key(who, 1102008, 1.0, SER), who, at_))
checks.append(("... a no-order listing's by when it was first seen; not read by then: the item's chart, no stats",
               [eqc(edge=oe, offer=buyers.offer_key(w, 1102008, 1.0, SER)) for w in "PDE"], [plain, scrolled, ("1102008", None)]))
co.execute("DELETE FROM buy_orders WHERE item_id = 1102008")
checks.append(("... a sold copy with no order on record: its last read by the sale", sold_("2026-12-23T07:57:31Z"), plain))
many = {"items": {"1102008": {NAP(3, 5).split("|", 1)[1]: {"s": [[350_000, f"o{i}", f"s{i}"] for i in range(5)], "a": []}}}}
left_out = [sk(cc, many, item_id=1102008, fair=350_000, each=100_000, serial=SER, **t)
            for t in ({"created_at": "2026-12-23T05:28:23Z"}, {"at": "2026-12-23T05:28:23Z"}, {"at": "2026-12-23T08:16:23Z"})]
checks.append(("rule_skips: a missed plain copy stays on Trades after its buyer scrolled it (judged as it was, not on the "
               "scrolled one's no sales)", left_out, [False, False, True]))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
