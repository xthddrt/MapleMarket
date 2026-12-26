"""storage.py and storage_policy.py offline (owner, 2026-12-10: "i put items into the storage and took it out ... so in
the future you can do this"; the rules for when): the cells, the boxes' words, the owner's own trip on :8 (2026-12-09
20:31-20:32) replayed, the Storage Keeper's recorded messages (tests/fixtures/storage_20261209.json: Counterfeits' trips,
client-server's recording) parsed and followed, the rules, and the server's side (buyers.post_storage, the holdings'
storage). No game. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sqlite3
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import storage  # noqa: E402

checks = []
storage.LEDGER = os.path.join(tempfile.mkdtemp(prefix="mm_storage_"), "storage.json")
storage.STEPS_LOG = storage.LEDGER + "l"

# cells: the owner's clicks (display coordinates, the game window's client area at (4, 30))
win = lambda x, y: (x - 4, y - 30)   # noqa: E731
near = lambda a, b: abs(a[0] - b[0]) <= 14 and abs(a[1] - b[1]) <= 14   # noqa: E731  (inside the 32 px cell)
checks.append(("the inventory's first cell: the owner's 22 double-clicks", near(storage.cell(storage.HELD_CELL0, 0),
                                                                                 win(714, 379)), True))
checks.append(("stored cells 15, 17, 12, 8: the owner's take-out clicks",
               [near(storage.cell(storage.STORED_CELL0, i), win(*xy)) for i, xy in
                ((15, (510, 478)), (17, (575, 471)), (12, (565, 445)), (8, (614, 412)))], [True] * 4))
checks.append(("past the 30 cells in view: none", (storage.cell(storage.STORED_CELL0, 30), storage.cell(storage.HELD_CELL0, -1)),
               (None, None)))
checks.append(("a tab's items drawn in slot order, no gaps", storage.held_index({1: 0, 5: 0, 9: 0, 29: 0}, 9), 2))

# the boxes, as OCR read them on the owner's screenshots
checks.append(("box words", [storage.box_kind(t) for t in (
    "How many will you store? OK CANCEL",
    "It costs 100 mesos to store the item(s). Are you sure you want to store the items(s)? OK CANCEL",
    "Are you sure you want to recover the item(s) from storage? OK CANCEL",
    "Equip Use Set-up")], ["count", "fee", "recover", None]))
checks.append(("the take-out box as the OCR misreads it (12-10: 4 take-outs missed): still the take-out box",
               [storage.box_kind(t) for t in ("Are you sure you vant to resover the item(s) from storage? OK CANCEL",
                                             "Are you sure you vant to reaover the item(s) from storage? OK CANCEL",
                                             "Are you sure you vant to rRcover the item(s) from storage? OK CANCEL",
                                             "Are you sure you vant to rxxxver the item(s) from stor age? OK CANCEL")],
               ["recover", "recover", "recover", "recover"]))
checks.append(("the take-out count box with its first word dropped (Brahma 2026-12-11 22:23-23:27, 0 taken out): still the "
               "count box; the fee and take-out boxes aren't",
               [storage.box_kind(t) for t in ("many do you want to take out? 寸 OK CANCEL", "How many do you want to take out? OK CANCEL",
                                             "many will you store? OK CANCEL",
                                             "Are you sure you want to recover the item(s) from storage? OK CANCEL",
                                             "It costs 100 mesos to store the item(s). Are you sure you want to store the items(s)? OK CANCEL")],
               ["count", "count", "count", "recover", "fee"]))
checks.append(("tooltip names: OCR's slips allowed, another scroll not",
               (storage.same_name("Earring LUK Scroll: Greater", "Earring LUK Scroll: Greater"),
                storage.same_name("Earring LUK Scroll:Greater", "Earring LUK Scroll: Greater"),
                storage.same_name("Earring INT Scroll: Greater", "Earring LUK Scroll: Lesser")), (True, True, False)))
checks.append(("units held of an item in a tab (stacks summed)",
               storage.held_units({"use": {1: [2040804, 2], 7: [2040804, 3], 9: [2040805, 1]}}, "use", 2040804), 5))

# the owner's trip replayed: 22 stored in slot order (the first cell each time), then 5 taken by cell
deposits = ["Hat Accuracy Scroll: Lesser", "Cape INT Scroll: Lesser", "Earring STR Scroll: Intermediate",
            "Earring DEX Scroll: Lesser", "One-Handed Axe Attack Scroll: Intermediate", "Shoes Speed Scroll: Chaos",
            "Bottomwear DEF Scroll: Intermediate", "Overall Armor DEF Scroll: Intermediate",
            "Wand Magic Attack Scroll: Greater", "Overall Armor STR Scroll: Lesser",
            "One-Handed Sword Attack Scroll: Chaos", "Wand Magic Attack Scroll: Lesser",
            "Two-handed Sword Attack Scroll: Greater", "Pet Equip Speed Scroll: Greater", "Shield DEF Scroll: Lesser",
            "Earring LUK Scroll: Greater", "Shield Accuracy Scroll: Intermediate", "Earring STR Scroll: Lesser",
            "Earring INT Scroll: Greater", "Cape Magic Def. Scroll: Intermediate", "Gloves Attack Scroll: Lesser",
            "Pet Equip Jump Scroll: Intermediate"]
items = [{"item_id": 1000 + k, "name": n, "units": 1, "tab": "use"} for k, n in enumerate(deposits)]
took = []
for c in (15, 17, 12, 12, 8):
    took.append(items.pop(c)["name"])
checks.append(("the cells the owner took out are the items the game server gave back", took,
               ["Earring LUK Scroll: Greater", "Earring INT Scroll: Greater", "Two-handed Sword Attack Scroll: Greater",
                "Pet Equip Speed Scroll: Greater", "Wand Magic Attack Scroll: Greater"]))
storage._save({"items": [dict(it, at="2026-12-09T20:31:53") for it in items]})   # (the first ledger's form)
d = storage.contents()
checks.append(("a ledger of the first form read as tabs, in order", (d["from"], len(d["tabs"]["use"]),
               d["tabs"]["use"][13]["item_id"], storage.used(d)), ("steps", 17, 1000 + 17, 17)))

# his "All" list: Equip's first, then Use's, Set-up's, Etc's (21:03, 21:06); scrolled a row a notch, 6 rows in view
tabs = {"equip": [1] * 8, "use": [2] * 17, "etc": [4] * 6}
checks.append(("All-list places: equip 0, use's first after the 8 equips, etc's last at 30",
               (storage.all_index(tabs, "equip", 0), storage.all_index(tabs, "use", 0), storage.all_index(tabs, "etc", 5)),
               (0, 8, 30)))
checks.append(("the scroll that shows a row: none for rows 0-5, row 6 one notch, back up for row 0",
               (storage.scroll_for(5, 0), storage.scroll_for(6, 0), storage.scroll_for(7, 1), storage.scroll_for(0, 2)),
               (0, 1, 2, 0)))
checks.append(("the refusal box", storage.box_kind("You cannot store this item. OK"), "refused"))

# the game server's messages (S storage 0x568, C storage_request 0xf7), as recorded
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402
F = {k: bytes.fromhex(v) for k, v in json.load(open(os.path.join(ROOT, "tests", "fixtures", "storage_20261209.json"))).items()
     if k != "_"}
SET = packet_numbers.for_build(0x6B18B39C)
checks.append(("the 2026-12-09 numbers: S storage 0x568, C storage_request 0xf7",
               (SET["server"]["storage"], SET["client"]["storage_request"]), (0x568, 0xF7)))
m = ps.parse_storage(F["open_empty"])
checks.append(("his window opening, storage empty: Scrooge 800009, 50 slots", (m["mode"], m["npc"], m["slots"],
               sum(len(v) for v in m["tabs"].values())), ("open", 800009, 50, 0)))
m = ps.parse_storage(F["open_31"])
checks.append(("... with 31 stored: equip 8 (their records), use 17, etc 6, in the window's order",
               ({t: len(v) for t, v in m["tabs"].items() if v}, m["tabs"]["equip"][0]["item_id"],
                m["tabs"]["use"][0]["item_id"], m["tabs"]["use"][0]["qty"], m["tabs"]["etc"][0]["item_id"],
                m["tabs"]["etc"][0]["qty"]),
               ({"equip": 8, "use": 17, "etc": 6}, 1092002, 2040000, 2, 4020008, 9)))
got = [(k, ps.parse_storage(F[k])["mode"], {t: len(v) for t, v in ps.parse_storage(F[k])["tabs"].items()})
       for k in ("put_use", "put_equip", "put_etc", "take_use", "take_equip", "take_etc")]
checks.append(("each answer: its tab's new list only", got,
               [("put_use", "put", {"use": 1}), ("put_equip", "put", {"equip": 1}), ("put_etc", "put", {"etc": 1}),
                ("take_use", "take", {"use": 21}), ("take_equip", "take", {"equip": 0}), ("take_etc", "take", {"etc": 0})]))
checks.append(("ours to him: put slot 1 (2040000 x2), take use 12 x2, put equip slot 9, close",
               [ps.parse_storage_request(F[k]) for k in ("request_put", "request_take", "request_put_equip", "request_close")],
               [{"mode": "put", "slot": 1, "item_id": 2040000, "units": 2},
                {"mode": "take", "tab": "use", "index": 12, "units": 2},
                {"mode": "put", "slot": 9, "item_id": 1092002, "units": 1}, {"mode": "close"}]))
try:
    ps.parse_storage(F["open_31"][:-3])
    cut = None
except ps.Unknown:
    cut = "Unknown"
checks.append(("a list cut short: Unknown (never a wrong list)", cut, "Unknown"))

# the feed follows them: the opening's lists, then an answer replaces its tab's
feed = ps.Feed(tempfile.mkdtemp(prefix="mm_feed_"))
t0 = 1796871600 * 10**9   # (2026-12-09 21:00 CST: the 12-09 numbers)
line = lambda t, d, b: {"kind": "message", "direction": d, "conn": 1, "time_ns": t,   # noqa: E731
                        "opcode": f"0x{int.from_bytes(b[:2], 'little'):x}", "body_hex": b.hex()}
feed._take(line(t0, "server_to_client", F["open_17"]))
feed._take(line(t0 + 1, "server_to_client", F["put_etc"]))
feed._take(dict(line(t0 + 2, "client_to_server", F["request_close"]), opcode="0xf7"))
checks.append(("the feed: 17 use from the opening, the etc tab from the answer, our close",
               ({t: len(v) for t, v in feed.storage["tabs"].items() if v}, feed.storage["slots"],
                [m["mode"] for _, m in feed.storage_msgs], [r["mode"] for _, r in feed.storage_requests]),
               ({"use": 17, "etc": 1}, 50, ["open", "put"], ["close"])))
storage._SESSION["feed"] = feed
d = storage.contents()
checks.append(("what's stored from the game's word, into the ledger", (d["from"], storage.used(d), d["slots"],
               storage.stored()[-1]["item_id"], storage._ledger()["from"]), ("packets", 18, 50, 4130003, "packets")))
checks.append(("a stock record's storage rows", storage.record_items()[0],
               {"where": "storage", "tab": "use", "name": storage._name(2040000), "item_id": 2040000, "units": 2}))
storage._SESSION["feed"] = None

# the rules (storage_policy)
import storage_policy as sp  # noqa: E402
fairs = {i: 1000 * i for i in range(1, 100)}
fair = lambda i, rec=None: fairs.get(i)   # noqa: E731
inv = lambda n, tab="use", base=1: {tab: {k + 1: [base + k, 1] for k in range(n)}}   # noqa: E731
ids = lambda steps: [x[2] for x in steps]   # noqa: E731
checks.append(("Use 28 (26 or more): 13 stored, the cheapest first, down to 15 (the dearest are listed: OWNER_DECISIONS 326)",
               ids(sp.to_store(inv(28), fair)), list(range(1, 14))))
checks.append(("Use 26: 11 stored; Use 21 (under 10 free): 6; Use 20: nothing (owner, 2026-12-10: Counterfeits at Use 30)",
               (len(sp.to_store(inv(26), fair)), len(sp.to_store(inv(21), fair)), sp.to_store(inv(20), fair)), (11, 6, [])))
checks.append(("being stored down already: on to 15 though no longer over", len(sp.to_store(inv(25), fair, started={"use"})),
               10))
checks.append(("an item the game won't store skipped; a fair not known last",
               (28 in ids(sp.to_store(inv(28), fair, skip={28})), ids(sp.to_store(inv(28), fair, skip={28}))[0],
                500 in ids(sp.to_store({"use": {1: [500, 1], **{k: [k, 1] for k in range(2, 28)}}}, fair)),
                ids(sp.to_take(inv(10), {"use": [{"item_id": 500}, {"item_id": 7}]}, fair))),
               (False, 1, False, [7, 500])))
checks.append(("storage nearly full: only the cheapest that fit", ids(sp.to_store(inv(28), fair, free=3)), [1, 2, 3]))
# (owner, 2026-12-09 22:00: "storage first then store second. as long as you have enough items for store after storage")
checks.append(("a seller about to list keeps 18 in the four tabs: Use 28 alone stores 10, not 13 (the cheapest)",
               ids(sp.to_store(inv(28), fair, keep=18)), list(range(1, 11))))
two = {**inv(28), **inv(5, "equip", 60)}
checks.append(("... with 5 equipment held too: the full 13 (33 - 13 = 20 left)", len(sp.to_store(two, fair, keep=18)), 13))
# the store's first pick is equipment and stars (owner, 2026-12-09 22:20: "all the equipments (all 18 if you can) pull
# from storage to get to 18 if you need"; 2026-12-24: "we should list most expensive first rather than cheapest")
eq = lambda n, base=1: {"equip": {k + 1: [1000000 + base + k, 1] for k in range(n)}}   # noqa: E731
gfair = lambda i, rec=None: 1000 * (i % 1000) + (100_000 if i // 1_000_000 == 1 else 0)   # noqa: E731  (equipment: all
#  priced, so all listable)
checks.append(("a seller about to list, Equip 28: the 10 cheapest stored, the 18 dearest kept for its store",
               ids(sp.to_store(eq(28), gfair, keep=18, keep_gear=18)), [1000000 + k for k in range(1, 11)]))
checks.append(("... the buyer (not listing), Equip 28: down to 15 as before", len(sp.to_store(eq(28), gfair)), 13))
stars = {"use": {k + 1: [2070900 + k, 1000] for k in range(4)}}   # (900k each: the dearest of the tab)
both = {**eq(16), "use": {**stars["use"], **{k + 10: [2040000 + k, 1] for k in range(24)}}}
checks.append(("... Use 28 with 4 star sets (900k), 24 scrolls, 16 pieces of equipment: 13 scrolls stored, no star set "
               "(the scrolls first since 23:30)",
               sum(1 for x in sp.to_store(both, gfair, keep=18, keep_gear=18) if sp.is_gear(x[2])), 0))
stg = {"equip": [{"item_id": 1000000 + k} for k in (50, 20, 90, 30)], "use": [{"item_id": 2070005}, {"item_id": 2040007}]}
# (owner, 2026-12-09 23:30: "just store the scrolls before stars"; Brahma had stored its Steely and Wooden Top sets first)
mixed = {"use": {**{k + 1: [2070900 + k, 1000] for k in range(7)}, **{k + 20: [2040000 + k, 1] for k in range(23)}}}
checks.append(("Use 30: 7 star sets at 900k+, 23 scrolls at 0-22k: the 15 cheapest scrolls stored, no star set",
               (ids(sp.to_store(mixed, gfair)), any(sp.is_gear(x) for x in ids(sp.to_store(mixed, gfair)))),
               ([2040000 + k for k in range(15)], False)))
few = {"use": {**{k + 1: [2070900 + k, 1000] for k in range(20)}, **{k + 30: [2040000 + k, 1] for k in range(8)}}}
checks.append(("... 20 star sets and 8 scrolls (28): the 8 scrolls, then the 5 cheapest star sets",
               ids(sp.to_store(few, gfair)), [2040000 + k for k in range(8)] + [2070900 + k for k in range(5)]))
checks.append(("... storage nearly full (3 free): the 3 cheapest scrolls, not the stars",
               ids(sp.to_store(mixed, gfair, free=3)), [2040000, 2040001, 2040002]))
# reorganized at storage (owner, 2026-12-09 23:31: "you don't just put in but you reorganize to get to the 15 slots ... in
# brahma situation he should withdrawl steelies and stars and put in expensive scrolls as a priority")
import copy as _copy  # noqa: E402
import storage as _stg  # noqa: E402
_held = {"use": {**{k + 1: [2040010 + k, 1] for k in range(15)}}}                       # 15 scrolls, 10k-24k
_kept = {"use": [{"item_id": 2070900 + k, "units": 1000} for k in range(7)]            # 7 star sets, 900k+
         + [{"item_id": 2040001 + k, "units": 1} for k in range(8)]}                   # 8 scrolls, 1k-8k
checks.append(("Brahma's storage: 7 star sets and 8 cheap scrolls stored, 15 dearer scrolls held: the stars misplaced",
               sp.misplaced(_held, _kept), ["use"]))
checks.append(("... swaps: the cheapest held scroll in for the dearest star set, ... a swap a star set, the cheap scrolls stay stored",
               [(x[2], x[5]) for x in sp.to_swap(_held, _kept, gfair)][:2] + [len(sp.to_swap(_held, _kept, gfair))],
               [(2040010, 2070906), (2040011, 2070905), 7]))
checks.append(("... only scrolls stored, held ones cheaper: nothing misplaced, no trip of its own",
               sp.misplaced({"use": {1: [2040001, 1]}}, {"use": [{"item_id": 2040020, "units": 1}]}), []))
_saved_stg = {k: getattr(_stg, k) for k in ("_inventory", "contents", "put_slot", "take_at", "open_window", "close_window",
                                            "report", "refused")}
_saved_fair, _saved_retry = sp.fair_of, sp._RETRY_AT[0]
_inv, _sto = _copy.deepcopy(_held), _copy.deepcopy(_kept)


def _put(hwnd, tab, pos, log=print):
    v = _inv[tab].pop(pos)
    _sto.setdefault(tab, []).append({"item_id": v[0], "units": v[1]})
    return v[1]


def _take(hwnd, tab, i, log=print):
    it = _sto[tab].pop(i)
    _inv[tab][max(_inv[tab], default=0) + 1] = [it["item_id"], it["units"]]
    return it["units"]


_stg._inventory, _stg.contents = lambda: _copy.deepcopy(_inv), lambda: {"slots": 50, "tabs": _copy.deepcopy(_sto), "from": "packets"}
_stg.put_slot, _stg.take_at, _stg.refused = _put, _take, lambda: set()
_stg.open_window = _stg.close_window = lambda *a, **k: None
_reports = []
_stg.report = lambda *a, **k: _reports.append(1)
sp.fair_of, sp._RETRY_AT[0] = (lambda feed=None: gfair), 0.0
_logs = []
_got = sp.tick(None, _logs.append)
_first_reports = len(_reports)   # (this runner's first tick: one report before the trip's own)
_stg.refused = lambda: set(range(10 ** 7))   # (nothing more to do: a second tick reports nothing)
sp.tick(None, _logs.append)
checks.append(("the first tick reports what's stored once (the hold list's marked), trip or not; a later one doesn't",
               (_first_reports, len(_reports)), (2, 2)))
_stg.refused = lambda: set()
for k, v in _saved_stg.items():
    setattr(_stg, k, v)
sp.fair_of, sp._RETRY_AT[0] = _saved_fair, _saved_retry
checks.append(("a trip of its own: 7 swapped; storage the 15 cheapest scrolls, the star sets and the dearest scrolls held",
               (_got, sorted(it["item_id"] for it in _sto["use"]), sorted(v[0] for v in _inv["use"].values())),
               (("swap", 7), list(range(2040001, 2040009)) + list(range(2040010, 2040017)),
                list(range(2040017, 2040025)) + [2070900 + k for k in range(7)])))
checks.append(("15 pieces held, 4 stored and a star set: the 3 dearest of them out (to 18), nothing else (33 held)",
               [(x[0], x[2], x[5]) for x in sp.to_take({**eq(15), "use": {k: [2041000 + k, 1] for k in range(18)}}, stg, gfair)],
               [("equip", 1000090, "gear"), ("equip", 1000050, "gear"), ("equip", 1000030, "gear")]))
checks.append(("18 pieces held: no equipment out", sp.to_take({**eq(18), **inv(5)}, stg, gfair), []))
checks.append(("the Equip tab's copies by their record too", sp.to_store({"equip": {k: [1000000 + k, 1, {"x": k}] for k in range(1, 28)}},
               lambda i, rec=None: rec and rec["x"])[0][2], 1000001))
st = {"use": [{"item_id": i, "units": 1} for i in (40, 12, 30, 11, 50, 13, 20, 14, 15, 16, 17)],
      "etc": [{"item_id": 60, "units": 3}]}
checks.append(("17 held, things stored: the dearest one out, to 18 (owner, 2026-12-10; was each tab back to 25)",
               ids(sp.to_take(inv(17, base=100), st, fair)), [60]))
checks.append(("18 held: nothing taken out (enough to list)", sp.to_take(inv(18, base=100), st, fair), []))
checks.append(("20 held, taking out already: nothing more (18 is enough)", sp.to_take(inv(20, base=100), st, fair, started=True), []))
# every stored stack of a stackable we hold comes out first, so the store lists all of it (owner, 2026-12-10: "when an
# account decides to list an item, it makes sure it gets all stacks of that item from the storage so it doesn't just half
# list"); with 18 or more held, nothing else
checks.append(("18 held (1 of them item 12, 1 of item 60), 12 and 60 stored too: both stacks out, nothing else",
               [(x[0], x[2], x[3], x[5]) for x in sp.to_take({"use": {k + 1: [100 + k, 1] for k in range(17)} | {18: [12, 1]},
                                                             "etc": {1: [60, 2]}}, st, fair)],
               [("use", 12, 1, "rest"), ("etc", 60, 3, "rest")]))
checks.append(("... 17 held, item 12 among them: its stored stack, then the dearest other one to 18",
               ids(sp.to_take({"use": {k + 1: [100 + k, 1] for k in range(16)} | {17: [12, 1]}}, st, fair)), [12, 60]))
checks.append(("... equipment and star sets aren't stacks: an identical copy stored isn't taken for that",
               sp.to_take({**eq(18), "use": {1: [2070005, 500]}}, stg, gfair), []))
# (owner, 2026-12-10: "if all equipments is sold out then you take out scrolls until you have enough or even a full
# scrolls 18. then etc then nx")
_mix = {"use": [{"item_id": 2430045, "units": 1}] + [{"item_id": 2040300 + k, "units": 1} for k in range(6)],   # NX, 6 scrolls
        "etc": [{"item_id": 4000000 + k, "units": 5} for k in range(10)]}                                     # 10 Etc
gfree = lambda i, rec=None: 1000 * (i % 100)   # noqa: E731  (the NX coupon the cheapest of all: the order still holds)
import nx_trade  # noqa: E402
import store  # noqa: E402
nx_trade.SHARE = False   # (never the server's labels here)
checks.append(("nothing held, no equipment stored: the NX coupon (before them since 2026-12-26, OWNER_DECISIONS 338), then the 6 "
               "scrolls, then 10 Etc: 17 out",
               [sp.take_kind(x[2]) for x in sp.to_take({}, _mix, gfree)], ["NX"] + ["use"] * 6 + ["other"] * 10))
checks.append(("... 5 held: the coupon, the 6 scrolls, then the 6 dearest Etc (to 18)",
               [x[2] for x in sp.to_take(inv(5, "etc"), _mix, gfree)],
               [2430045] + [2040300 + k for k in range(5, -1, -1)] + [4000000 + k for k in range(9, 3, -1)]))
checks.append(("... 30 scrolls stored, nothing held: 18 scrolls, the dearest, no Etc",
               [sp.take_kind(x[2]) for x in sp.to_take({}, {"use": [{"item_id": 2040300 + k, "units": 1} for k in range(30)],
                                                            "etc": _mix["etc"]}, gfree)], ["use"] * 18))

# (owner, 2026-12-11: "for all trader accounts the priority is equipments tab, use tab, then etc tab, then NX for sales
# ... if theres any items in the higher priority tab you should list them first. so brahma i see is listing etc items
# while it can list scrolls": Brahma held 8 equipment, 7 scrolls and 4 Etc items, 42 Use stacks stored, and took none)
_brahma = {**eq(8), "use": {k + 1: [2040500 + k, 1] for k in range(7)}, "etc": {k + 1: [4000100 + k, 3] for k in range(4)}}
_bst = {"use": [{"item_id": 2040600 + k, "units": 1} for k in range(42)] + [{"item_id": 2100010, "units": 2}],
        "etc": [{"item_id": 4000200 + k, "units": 1} for k in range(5)]}
checks.append(("Brahma: 8 equipment, 7 Use, 4 Etc held, 42 Use stacks stored: 3 Use out (to 18 without the Etc), "
               "the 10k Black Sack first, then the dearest",
               [x[2] for x in sp.to_take(_brahma, _bst, gfair)], [2100010, 2040641, 2040640]))
checks.append(("... a Use item that isn't a scroll (a Black Sack) is Use too: ahead of every Etc item stored",
               sp.take_kind(2100010), "use"))
checks.append(("... 18 equipment held: nothing else out", sp.to_take({**eq(18), **{t: v for t, v in _brahma.items() if t != "equip"}},
                                                                  _bst, gfair), []))
checks.append(("... no equipment, 15 Etc held, 20 Use stored: 18 Use out (the Etc wait)",
               [sp.take_kind(x[2]) for x in sp.to_take(inv(15, "etc", 4000300), {"use": _bst["use"][:20]}, gfair)], ["use"] * 18))
checks.append(("... 16 Use held, 10 Etc held: 2 more Use out, no Etc", [sp.take_kind(x[2]) for x in sp.to_take(
               {"use": {k + 1: [2040700 + k, 1] for k in range(16)}, **inv(10, "etc", 4000300)}, _bst, gfair)], ["use"] * 2))

# (owner, 2026-12-26: "equipments and stars first, then it's nx, then it's use and etc"; "Storage can only hold equip etc and use.
# Not nx. So you need to not withdrawal use or etc item if your not going to list them"; OWNER_DECISIONS 338): the NX in the bag
# take a slot an item after the equipment, so only what fills the rest comes out of storage
_nxb = lambda n, base=1702500: {"deco": {k + 1: [base + k, 1] for k in range(n)}}   # noqa: E731  (n NX pieces in the bag)
_gst = {"equip": [{"item_id": 1000050 + k, "units": 1} for k in range(20)]}            # 20 pieces stored
_out = lambda held, kept, **k: [sp.take_kind(x[2]) for x in sp.to_take(held, kept, gfair, **k)]   # noqa: E731
checks.append(("10 pieces and 8 NX held, 43 Use and 5 Etc stored: nothing out; 5 NX: 3 Use; 0 NX: 8 Use",
               (_out({**eq(10), **_nxb(8)}, _bst), _out({**eq(10), **_nxb(5)}, _bst), _out(eq(10), _bst)),
               ([], ["use"] * 3, ["use"] * 8)))
checks.append(("... the equipment still first: 4 pieces and 25 NX held, 20 pieces stored: 14 pieces out, no Use",
               _out({**eq(4), **_nxb(25)}, {**_gst, **_bst}), ["gear"] * 14))
checks.append(("... no equipment, 30 NX held: no Use or Etc out", _out(_nxb(30), _bst), []))
checks.append(("... 6 copies of one NX piece take one slot; one more in our standing store is the same slot, two others two more",
               (len(_out({"deco": {k: [1702500, 1] for k in range(6)}, **eq(10)}, _bst)),
                len(_out({"deco": {1: [1702500, 1]}, **eq(10)}, _bst, nx=[1702500])),
                len(_out({"deco": {1: [1702500, 1]}, **eq(10)}, _bst, nx=[1702501, 1702502]))), (7, 7, 5)))
checks.append(("... the held ring and scepter and an NX piece without a price take none",
               len(sp.to_take({"deco": {1: [1112223, 1], 2: [1702048, 1], 3: [1702999, 1]}, **eq(10)}, _bst,
                              lambda i, rec=None: None if i == 1702999 else gfair(i, rec))), 8))
_nxt, _nxw = nx_trade.untradable, store.nx_waiting
nx_trade.untradable = lambda i: i == 1702500
_nxr = [len(_out({**_nxb(5), **eq(10)}, _bst))]
nx_trade.untradable, store.nx_waiting = _nxt, lambda now=None: time.time() + 60
_nxr.append(len(_out({**_nxb(5), **eq(10)}, _bst)))
store.nx_waiting = _nxw
checks.append(("... one that can't be traded takes none; during the first-NX-charge wait none does", _nxr, [4, 8]))
_half = {"use": [{"item_id": 2040500, "units": 4}], "etc": [{"item_id": 4000100, "units": 9}]}      # more of what's held
_hold = {"use": {1: [2040500, 1]}, "etc": {1: [4000100, 3]}}
checks.append(("the rest of a stack we hold comes out only when it's listed: 10 pieces and 8 NX held: neither; 7 NX: the scroll's; 6 NX: "
               "both; 18 pieces: neither",
               [[x[2] for x in sp.to_take({**_hold, **eq(g), **_nxb(n)}, _half, gfair)] for g, n in ((10, 8), (10, 7), (10, 6), (18, 0))],
               [[], [2040500], [2040500, 4000100], []]))
_swh = {"use": {k + 1: [2040010 + k, 1] for k in range(5)}}                                         # 5 scrolls, 10k-14k
_sws = {"use": [{"item_id": 2040050 + k, "units": 1} for k in range(3)] + [{"item_id": 2070900, "units": 1000}]}   # 3 dearer, a star set
_swn = lambda held: [x[5] for x in sp.to_swap(held, _sws, gfair)]   # noqa: E731
checks.append(("a swap takes a dearer scroll out only when it's listed: 12 pieces and 6 NX: the star set alone; 12 and 3: the star set and "
               "2 scrolls",
               (_swn({**_swh, **eq(12), **_nxb(6)}), _swn({**_swh, **eq(12), **_nxb(3)})), ([2070900], [2070900, 2040052, 2040051])))
checks.append(("... and is no trip of its own for scrolls that wouldn't be listed (best_stored: the pieces and NX fill the store)",
               (sp.best_stored({**_swh, **eq(12), **_nxb(6)}, {"use": _sws["use"][:3]}, gfair),
                sp.best_stored({**_swh, **eq(12), **_nxb(3)}, {"use": _sws["use"][:3]}, gfair)), (0, 3)))
checks.append(("... the NX in the bag are never put in storage, nor taken for equipment",
               (sp.to_store({**_nxb(40), **eq(5)}, gfair), sp.take_kind(1702500, "deco"), sp.take_kind(1002000, "equip")),
               ([], "NX", "gear")))

# at storage anyway, a tab over 15 stored down to 15, not swapped one for one (owner, 2026-12-10: "Yes, fix both"; 00:48
# Counterfeits took 5 scrolls out with Use at 25 and stored all 5 again at 00:50, after one more buy)
def _trip(held, kept, listing=False):
    global _inv, _sto
    _inv, _sto = _copy.deepcopy(held), _copy.deepcopy(kept)
    saved = {k: getattr(_stg, k) for k in _saved_stg}
    saved_fair, saved_retry, saved_nx = sp.fair_of, sp._RETRY_AT[0], sp.nx_ids
    sp.nx_ids = lambda feed=None: set(_nx)   # (the feed's NX ids: none unless a check sets _nx; no feed pulled)
    _stg._inventory, _stg.contents = lambda: _copy.deepcopy(_inv), lambda: {"slots": 50, "tabs": _copy.deepcopy(_sto), "from": "packets"}
    _stg.put_slot, _stg.take_at, _stg.refused = _put, _take, lambda: set()
    _stg.open_window = _stg.close_window = lambda *a, **k: None
    _stg.report = lambda *a, **k: None
    sp.fair_of, sp._RETRY_AT[0] = (lambda feed=None: gfair), 0.0
    logs = []
    try:
        got = sp.tick(None, logs.append, listing=listing)
    finally:
        for k, v in saved.items():
            setattr(_stg, k, v)
        sp.fair_of, sp._RETRY_AT[0], sp.nx_ids = saved_fair, saved_retry, saved_nx
    return got, logs


_nx = set()


_cf_held = {"equip": {k + 1: [1000100 + k, 1] for k in range(26)},                    # Equip 26: 100k-125k
            "use": {k + 1: [2040100 + k, 1] for k in range(25)}}                      # Use 25: 100k-124k
_cf_kept = {"use": [{"item_id": 2040001 + k, "units": 1} for k in range(5)]}          # 5 cheap scrolls, 1k-5k
_got, _logs = _trip(_cf_held, _cf_kept)
checks.append(("Counterfeits 00:47 again: Equip 26 stored to 15, Use 25 stored to 15 too while there (the 10 "
               "cheapest), the 5 cheaper ones stored stay there",
               (_got, len(_inv["equip"]), len(_inv["use"]), sorted(it["item_id"] for it in _sto["use"]),
                sorted(v[0] for v in _inv["use"].values())),
               (("store", 21), 15, 15, [2040001 + k for k in range(5)] + list(range(2040100, 2040110)),
                list(range(2040110, 2040125)))))
_inv["use"][99] = [2040200, 1]   # (the next buy: Use 16)
_stg_saved = (_stg._inventory, _stg.contents)
_stg._inventory, _stg.contents = lambda: _copy.deepcopy(_inv), lambda: {"slots": 50, "tabs": _copy.deepcopy(_sto)}
checks.append(("... the next buy: Use 16, no trip (the old way: Use 26, the 5 taken out stored again)",
               sp.plan(False, fair=gfair)[0], None))
_stg._inventory, _stg.contents = _stg_saved
_got, _logs = _trip({"use": {k + 1: [2040100 + k, 1] for k in range(20)}},
                    {"use": [{"item_id": 2070900, "units": 1000}] + _cf_kept["use"]})
checks.append(("a swap trip (a star set stored, Use 20 held): Use stored down to 15 first, then swapped",
               (_got[0], len(_inv["use"]), any("5 stored to bring a tab down to 15" in m for m in _logs)), ("swap", 15, True)))
_got, _logs = _trip({"equip": {k + 1: [1000100 + k, 1] for k in range(26)},
                     "use": {k + 1: [2040100 + k, 1] for k in range(20)}}, _cf_kept, listing=True)
checks.append(("a seller about to list: no storing down while there (it keeps what it lists), the swaps as before",
               (_got[0], len(_inv["use"]), len(_inv["equip"])), ("store", 20, 18)))

# a seller about to list that came to store takes out its missing equipment in the same trip (owner, 2026-12-10: "if you
# are going to list a shop and you can have 18 equipment items but some are in your storage, you are going to the storage
# then getting them right to list")
_got, _logs = _trip({"equip": {k + 1: [1000100 + k, 1] for k in range(10)},                 # 10 pieces held
                     "use": {k + 1: [2040100 + k, 1] for k in range(28)}},                   # Use 28: stored down
                    {"equip": [{"item_id": 1000200 + k, "units": 1} for k in range(12)]}, listing=True)
checks.append(("a seller about to list, Use 28, 10 pieces held, 12 stored: scrolls stored, the 8 dearest pieces out, "
               "18 held for its store",
               (_got[0], len(_inv["use"]), len(_inv["equip"]), sorted(v[0] for v in _inv["equip"].values())[10:],
                any("8 taken out (equipment and star sets for our store" in m for m in _logs)),
               ("store", 15, 18, [1000204 + k for k in range(8)], True)))
_got, _logs = _trip({"equip": {k + 1: [1000100 + k, 1] for k in range(10)}, "use": {k + 1: [2040100 + k, 1] for k in range(28)}},
                    {"equip": [{"item_id": 1000200 + k, "units": 1} for k in range(12)]})
checks.append(("... the buyer (not listing): nothing taken out", (len(_inv["equip"]), _got[0]), (10, "store")))

# the game's answer checked by units: a put onto a stored stack of its own kind is no new stack, not "ANOTHER ITEM"
_d0 = {"tabs": {"use": [{"item_id": 2040800, "units": 1}, {"item_id": 2040504, "units": 1}]}}
_lg, _lg2 = [], []
checks.append(("moved by units: one more onto its stack is that item, gained",
               storage.moved(_d0["tabs"]["use"], [{"item_id": 2040800, "qty": 2}, {"item_id": 2040504, "qty": 1}]),
               ([2040800], [])))
checks.append(("_check: a put onto its own stack is ours (Gloves Attack Scroll: Lesser, 00:48:11)",
               (storage._check(_d0, (None, None, {"tabs": {"use": [{"item_id": 2040800, "qty": 2}, {"item_id": 2040504, "qty": 1}]}}),
                               "use", 2040800, True, _lg.append), _lg), (True, [])))
checks.append(("_check: another item moved: still said",
               storage._check(_d0, (None, None, {"tabs": {"use": [{"item_id": 2040800, "qty": 1}, {"item_id": 2040504, "qty": 2}]}}),
                              "use", 2040800, True, _lg2.append), False))
checks.append(("_check: a take of one from a stack of 3 is ours",
               storage._check({"tabs": {"use": [{"item_id": 2040800, "units": 3}]}},
                              (None, None, {"tabs": {"use": [{"item_id": 2040800, "qty": 2}]}}), "use", 2040800, False, _lg2.append), True))

# the server: what each account has stored, and its holdings' rows
import buyers  # noqa: E402
db = sqlite3.connect(":memory:")
db.executescript(buyers.SCHEMA)
ans = buyers.post_storage(db, {"account": "Counterfeits", "machine": "home-2-8", "at": "2026-12-09T21:06:40-06:00",
                               "slots": 50, "from": "packets",
                               "items": [{"tab": "use", "item_id": 2040000, "units": 2},
                                         {"tab": "equip", "item_id": 1092002, "units": 1},
                                         {"tab": "use", "item_id": 2040000, "units": 1}],
                               "events": [{"at": "2026-12-09T21:06:10-06:00", "step": "put", "item_id": 1092002,
                                           "units": 1, "tab": "equip", "fee": 100}, {"step": "refused"}]})
st = buyers.storage_of(db, "Counterfeits")
checks.append(("the server: the latest storage and its steps", (ans, st["used"], st["slots"], st["tabs"], st["units"]),
               ({"ok": True, "events": 1}, 3, 50, {"use": 2, "equip": 1}, {2040000: 3, 1092002: 1})))
checks.append(("the server: storage by the Storage Keeper's own tabs, never Deco (owner, 2026-12-17: \"storage can't store deco items\")",
               buyers.storage_of(db, "Counterfeits", lambda i: "NX" if i == 1092002 else "Scroll")["tabs"],
               {"use": 2, "equip": 1}))
h = buyers.holdings({"taken_at": "2026-12-09T20:00:00Z", "items": json.dumps(
    [{"where": "use", "item_id": 2040001, "units": 2}, {"where": "storage", "tab": "use", "item_id": 2040000, "units": 3}])},
    {}, lambda i: 10, 1796871600)
checks.append(("holdings: what's stored is held, its tab its own, not in the tabs' slots",
               (sorted((r["item_id"], r["units"], r["where"]) for r in h["items"]), h["tabs"]),
               ([(2040000, 3, "storage"), (2040001, 2, "use")], {"use": 1})))

# the pace (owner, 2026-12-10: "use humanized speed ... top 90 percentile fast not unhuman fast"): every step in RUSH
sr = storage.sr
seen = []
with storage.pace():
    seen.append((sr.RUSH, sr.rush()))
checks.append(("pace(): the fastest people's timings inside, the process's own after", (seen, sr.RUSH), ([(True, True)], False)))
checks.append(("every step taken at that pace", [hasattr(f, "__wrapped__") for f in
                                                 (storage.open_window, storage.close_window, storage.put_slot, storage.take_at)],
               [True] * 4))

storage._TAB[0] = None
checks.append(("the tab clicked only when another is wanted (it stays open between items)",
               [storage.switch_tab(t) for t in ("use", "use", "use", "etc", "etc", "use")],
               [True, False, False, True, False, True]))

# the stored list's place in view (Counterfeits, 2026-12-10 09:2x and 10:05: with 43-49 stored, every take after a put
# was the wrong cell, 22 scrolls out for one Dark Shadow Pants): not known after the window opens and after every step,
# so the list goes to the top first; a take that moved another item stops the takes
_sr_saved = {k: getattr(sr, k) for k in ("client_rect", "move_mouse", "require_game_in_front", "click")}
_gio_saved = (sr.gio.wheel_up, sr.gio.wheel_down)
_wheel = []
sr.client_rect, sr.move_mouse, sr.require_game_in_front = (lambda h: (0, 0, 800, 600)), (lambda *a: None), (lambda: None)
sr.click = lambda *a, **kw: None
sr.gio.wheel_up, sr.gio.wheel_down = (lambda n: _wheel.append(-n)), (lambda n: _wheel.append(n))
storage._SCROLL[0] = None
_rows = [storage._show_row(0, 2), storage._show_row(0, 8), storage._show_row(0, 7)]
checks.append(("not known: to the top first (12 notches up), then down only as far as a row needs",
               (_rows, list(_wheel), storage._SCROLL[0]), ([2, 5, 4], [-storage.HOME_NOTCHES, 3], 3)))
_stg_saved = {k: getattr(storage, k) for k in ("contents", "_inventory", "_feeds", "_message_since", "_through_boxes",
                                                "_save", "_step")}
_D = lambda: {"tabs": {"equip": [{"item_id": 1060000 + k, "units": 1, "name": f"Pants {k}"} for k in range(3)],  # noqa: E731
                       "use": [{"item_id": 2040800, "units": 4, "name": "Gloves Attack Scroll: Lesser"}]}, "slots": 50}
storage.contents, storage._inventory, storage._feeds = _D, (lambda: {}), (lambda: [object()])
storage._through_boxes, storage._save, storage._step = (lambda *a, **kw: None), (lambda d: None), (lambda *a, **kw: None)


class _Feed:
    storage = {}


storage._SESSION["feed"] = _Feed()
_answer = {}
storage._message_since = lambda t0, kinds, feeds: (_Feed(), None, _answer)
_answer.update(tabs={"use": [{"item_id": 2040800, "qty": 3}]}, slots=50)   # (a scroll came out, not Pants 1)
storage._SCROLL[0] = 2
_lg3 = []
try:
    storage.take_at(0, "equip", 1, log=_lg3.append)
    _took = "returned"
except storage.Failed as e:
    _took = str(e)
checks.append(("a take that moved another item: logged, the place in view not known, and no more taken out",
               (_took, storage._SCROLL[0], any("ANOTHER ITEM" in m for m in _lg3)),
               ("another item than Pants 1 came out (the stored list's cell was off): none more taken out", None, True)))
_answer.update(tabs={"equip": [{"item_id": 1060000, "qty": 1}, {"item_id": 1060002, "qty": 1}]})   # (Pants 1 out)
_wheel.clear()
checks.append(("the right one: its units, the list gone to the top before the click",
               (storage.take_at(0, "equip", 1, log=_lg3.append), _wheel[:1], storage._SCROLL[0]),
               (1, [-storage.HOME_NOTCHES], None)))
for k, v in _sr_saved.items():
    setattr(sr, k, v)
sr.gio.wheel_up, sr.gio.wheel_down = _gio_saved
for k, v in _stg_saved.items():
    setattr(storage, k, v)
storage._SESSION["feed"] = None

fails = 0
# take-outs never fill a tab past OVER (owner, 2026-12-10: "counterfeits has 30 slots in use and storage spaces ... if
# there is a buy order for use it won't be able to get it"): star sets taken out for the store land in Use
_held = {"use": {k + 1: (2040100 + k, 1) for k in range(18)}, "equip": {}, "setup": {}, "etc": {}}
_kept = {"use": [{"item_id": 2070000 + k, "units": 500} for k in range(10)],
         "equip": [{"item_id": 1000200 + k, "units": 1} for k in range(5)]}
_tk = sp.to_take(_held, _kept, lambda i, r=None: 100_000)
checks.append(("Use 18, no gear held, 10 star sets and 5 pieces stored: the 5 pieces and 2 star sets out (Use to 20, not 28)",
               (sum(1 for s in _tk if s[0] == "equip"), sum(1 for s in _tk if s[0] == "use")), (5, 2)))
# only what our store would list counts toward the 18 and comes out; the rest is stored first to make room (owner,
# 2026-12-10, decision 172: "its not listing just the 18 equipments but also scrolls"): Counterfeits at 19:00 held 11
# priced pieces, 4 NPC Blue Sauna Robes and 2 copies without a price (17 "held"), took 1 out and listed 6 scrolls while
# an 830,000 Sai and a 325,000 Pan Lid stayed stored. (Since decision 177 no copy is an NPC copy: those 4, and the 3
# stored, are copies without a price here, which the store doesn't list either.)
_cf = {1000100 + k: 100_000 + 10_000 * k for k in range(11)}                                  # 11 listed pieces
_cf.update({1000300 + k: 80_000 + 50_000 * k for k in range(8)})                              # 8 stored, 80k-430k
_cf.update({2070001: 2_900_000})                         # 1000200-03 held, 1000400-02 stored: no price; a Tobi
_cff = lambda i, r=None: _cf.get(i)   # noqa: E731  (1000500, 1000501: no price)
_cf_inv = {"equip": {**{k + 1: [1000100 + k, 1] for k in range(11)}, **{k + 12: [1000200 + k, 1] for k in range(4)},
                     16: [1000500, 1], 17: [1000501, 1]},
           "use": {1: [2070001, 1000], **{k + 2: [2040100 + k, 1] for k in range(10)}}}
_cf_sto = {"equip": [{"item_id": 1000400 + k, "units": 1} for k in range(3)]
           + [{"item_id": 1000300 + k, "units": 1} for k in range(8)][::-1]}
checks.append(("listable: a priced piece, a star set; not an NPC copy, one without a price, one on the hold list",
               [sp.listable(i, None, _cff) for i in (1000100, 2070001, 1000200, 1000500)]
               + [sp.listable(next(iter(__import__("trade_items").HOLD_IDS)), None, lambda i, r=None: 10 ** 7)],
               [True, True, False, False, False]))
checks.append(("... a piece of 49,999 is listable (no NPC line since decision 177)",
               sp.listable(1000200, None, lambda i, r=None: 49_999.0), True))
checks.append(("Counterfeits 19:00: 12 listable held (17 pieces + the Tobi), so 6 out, the dearest listable first: 3 into "
               "Equip 17 -> 20, then each of 3 more after an NPC or unpriced copy stored for room; no NPC copy out",
               [(s[2], s[5]) for s in sp.to_take(_cf_inv, _cf_sto, _cff)],
               [(1000307, "gear"), (1000306, "gear"), (1000305, "gear"),
                (1000200, "room"), (1000304, "gear"), (1000201, "room"), (1000303, "gear"),
                (1000202, "room"), (1000302, "gear")]))
checks.append(("... storage full: no room made, only the 3 that fit", [s[5] for s in sp.to_take(_cf_inv, _cf_sto, _cff, free=0)],
               ["gear"] * 3))
checks.append(("... the game won't store the NPC copies: the unpriced ones make the room",
               [s[2] for s in sp.to_take(_cf_inv, _cf_sto, _cff, skip={1000200, 1000201, 1000202, 1000203}) if s[5] == "room"],
               [1000500, 1000501]))
checks.append(("gear_count: 18 held, 12 our store would list", (sp.gear_count(_cf_inv), sp.gear_count(_cf_inv, _cff)), (18, 12)))
checks.append(("at storage: an NPC copy held goes in for a listable one stored, never the other way round",
               [(x[2], x[5]) for x in sp.to_swap({"equip": {1: [1000200, 1], 2: [1000100, 1]}},
                                                {"equip": [{"item_id": 1000301, "units": 1}, {"item_id": 1000400, "units": 1}]},
                                                _cff)],
               [(1000200, 1000301)]))
checks.append(("a seller listing, Equip 24 (17 listable, 4 NPC, 2 unpriced, 1 more): the 6 it wouldn't list stored first, "
               "its 18 listable kept",
               sorted(x[2] for x in sp.to_store({"equip": {**_cf_inv["equip"], 18: [1000300, 1], 19: [1000301, 1],
                                                           20: [1000302, 1], 21: [1000303, 1], 22: [1000304, 1],
                                                           23: [1000305, 1], 24: [1000306, 1]}},
                                                _cff, keep=18, keep_gear=18)),
               sorted([1000200, 1000201, 1000202, 1000203, 1000500, 1000501])))
# a full tab while our store stands: closed for storage (task_runner), not when storage is full or the tab has room
import traders  # noqa: E402
_st, _ct = dict(traders.STATUS), storage.contents
storage.contents = lambda: {"tabs": {"use": [{"item_id": 1}] * 35}, "slots": 50}
_ft = []
for _tabs in ({"equip": 14, "use": 30, "etc": 8}, {"equip": 14, "use": 29, "etc": 8}):
    traders.STATUS["tabs"] = _tabs
    _ft.append(sp.full_tab())
storage.contents = lambda: {"tabs": {"use": [{"item_id": 1}] * 50}, "slots": 50}
traders.STATUS["tabs"] = {"equip": 14, "use": 30, "etc": 8}
_ft.append(sp.full_tab())
storage.contents = _ct
traders.STATUS.clear()
traders.STATUS.update(_st)
checks.append(("full_tab: Use 30 (its store's rows counted) and 15 free in storage: use; Use 29: none; storage full: none",
               _ft, ["use", None, None]))

# our store standing from before the runner started: its rows held for the take rules, so no trip for nothing (owner,
# 2026-12-10: "it shouldn't go to storage if it doesn't need to do a storage transaction": Counterfeits at 19:30 planned
# "take 12" holding 6 pieces with 15 in its standing store, closed it at the storage, and took 0 out)
_sd_held = {"equip": {k + 1: [1000100 + k, 1] for k in range(6)}}                       # 6 pieces held, 100k-105k
_sd_kept = {"equip": [{"item_id": 1000300 + k, "units": 1} for k in range(12)]}         # 12 stored, 300k-311k
_sd_store = [1000110 + k for k in range(12)] + [2040001, 2040002, 2040003]               # 12 pieces and 3 scrolls listed
checks.append(("6 held, 12 pieces in our standing store: nothing taken out",
               sp.to_take(_sd_held, _sd_kept, gfair, listed=_sd_store), []))
checks.append(("... the store sold down to 6 pieces: the 6 dearest stored out",
               [(s[2], s[5]) for s in sp.to_take(_sd_held, _sd_kept, gfair, listed=_sd_store[6:])],
               [(1000311 - k, "gear") for k in range(6)]))
_sd_saved = sp.standing
_sd_got = []
for _sd in (None, _sd_store, _sd_store[6:], "?"):
    sp.standing = lambda hwnd, _v=_sd: _v
    _got, _logs = _trip(_sd_held, _sd_kept, listing=True)
    _sd_got.append((_got and _got[0], _logs[0][:21] if _logs else None))   # (the planned count: the trip's own
    #                                       count differs here, the store's rows don't come back to this fake inventory)
sp.standing = _sd_saved
checks.append(("tick, a seller at its start: no store standing: take 12; 12 pieces standing: no trip, nothing logged; "
               "6 standing: take 6; standing, rows not known: no trip (logged)",
               _sd_got, [("take", "=== storage: take 12 "), (None, None), ("take", "=== storage: take 6 ("),
                         (None, "=== storage: a take p")]))
# short(): a relist the runner does by itself goes by way of storage when the store's next listing is short of 18 and
# storage can fill it (owner, 2026-12-15: "have relists go to storage anytime it's short of 18"; decision 235)
_sh_saved = (storage.contents, storage._inventory, sp.fair_of, sp.nx_ids, sp._RETRY_AT[0])
sp._RETRY_AT[0] = 0.0
sp.fair_of = lambda feed=None: gfair
sp.nx_ids = lambda feed=None: set(_sh_nx)


def _short(listed, held=_sd_held, kept=_sd_kept, nx=(), slots=50):
    global _sh_nx
    _sh_nx = nx
    storage.contents, storage._inventory = (lambda: {"tabs": kept, "slots": slots}), (lambda: held)
    sp.standing = lambda hwnd: listed
    return sp.short(None)


checks.append(("short: 6 held, 12 pieces still in our store: 0; one sold: 1; 6 sold: 6; its 12 rows NX pieces: 12 (the equipment before "
               "the NX)",
               [_short(_sd_store), _short(_sd_store[1:]), _short(_sd_store[6:]), _short(_sd_store[:12], nx=_sd_store[:12])],
               [0, 1, 6, 12]))
checks.append(("short: no equipment stored, 10 pieces and 3 scrolls to list, 5 other scrolls stored: 5 of the 5 taken; the rest "
               "of a stack we hold alone: 0",
               [_short(_sd_store[8:], kept={"use": [{"item_id": 2040011 + k, "units": 1} for k in range(5)]}),
                _short(_sd_store, held={**_sd_held, "use": {1: [2040001, 1]}}, kept={"use": [{"item_id": 2040001, "units": 4}]})],
               [5, 0]))
_sh = [_short(None), _short("?"), _short(_sd_store[6:], held=None), _short(_sd_store[6:], kept={})]
sp._RETRY_AT[0] = time.time() + 60
_sh.append(_short(_sd_store[6:]))
sp._RETRY_AT[0] = 0.0
sp.fair_of = lambda feed=None: 1 / 0
_sh.append(_short(_sd_store[6:]))
checks.append(("short: 0 (the quick relist) when our store or its rows, or what we hold, aren't known, storage is empty, a "
               "failed trip is waited out, or it goes wrong", _sh, [0] * 6))
storage.contents, storage._inventory, sp.fair_of, sp.nx_ids, sp._RETRY_AT[0] = _sh_saved
sp.standing = _sd_saved
# a standing store of NX pieces: their ids look like equipment's (1xxxxxx) but they aren't (owner, 2026-12-11: "how come
# we are just directly selling nx": Brahma's 13 standing NX rows counted as equipment, 6 of 23 stored scroll stacks out)
_nx = set(_sd_store[:12])
sp.standing = lambda hwnd: list(_sd_store[:12])
_got, _logs = _trip(_sd_held, _sd_kept, listing=True)
sp.standing = _sd_saved
_nx = set()
checks.append(("tick, a seller at its start, 12 NX pieces in our standing store: they aren't equipment, take 12 as with none",
               (_got and _got[0], _logs[0][:21] if _logs else None), ("take", "=== storage: take 12 ")))
# ... and they keep their slots before the Use tab's: 10 pieces held, 8 or 5 NX standing, 5 scrolls stored (decision 338)
_st_got = []
for _n in (8, 5):
    _nx = {1702500 + k for k in range(_n)}
    sp.standing = lambda hwnd: sorted(_nx)
    _got, _logs = _trip(eq(10), {"use": [{"item_id": 2040001 + k, "units": 1} for k in range(5)]}, listing=True)
    _st_got.append(_logs[0][:20] if _logs else None)
sp.standing, _nx = _sd_saved, set()
checks.append(("tick, a seller at its start, 10 pieces held: 8 NX in our standing store: no trip for the scrolls; 5 NX: 3 out",
               _st_got, [None, "=== storage: take 3 "]))
# the summoning sacks out ahead of the scrolls (owner, 2026-12-11: "the sacks like stumpy or whatever sacks go above
# scrolls. not under it"; decision 197): 16 pieces held, room for 2 more: the 11k sack, then the 5k scroll
_sk_held = {"equip": {k + 1: [1000100 + k, 1] for k in range(16)}}
_sk_kept = {"use": [{"item_id": 2040001 + k, "units": 1} for k in range(5)] + [{"item_id": 2100011, "units": 1}]}
checks.append(("to_take, 16 pieces held, 5 scrolls (1k-5k) and a sack (11k) stored: the sack, then the dearest scroll",
               [(x[2], x[5]) for x in sp.to_take(_sk_held, _sk_kept, gfair)], [(2100011, "tabs"), (2040005, "tabs")]))
# before our store is set up, what it would list first is fetched though 18 are held (owner, 2026-12-24: "we should list most
# expensive first rather than cheapest", OWNER_DECISIONS 326): the dearest had been stored by the rule before
_bs_held = {"equip": {k + 1: [1000100 + k, 1] for k in range(18)}, "use": {1: [2040300, 1]}}      # 18 pieces, 200k-217k
_bs_kept = {"equip": [{"item_id": 1000050, "units": 1}, {"item_id": 1000500, "units": 1}, {"item_id": 1000400, "units": 1}],
            "use": [{"item_id": 2040999, "units": 1}]}
checks.append(("best_stored: 18 pieces held, a 600k and a 500k piece stored: 2 of the next 18; not the 150k one, nor the scroll, "
               "dearer than all (its kind's turn never comes)", sp.best_stored(_bs_held, _bs_kept, gfair), 2))
_got, _logs = _trip(_bs_held, _bs_kept, listing=True)
checks.append(("a seller about to list: a swap trip, the two dear pieces out for the two cheapest held",
               (_got[0], sorted(v[0] for v in _inv["equip"].values())[-2:], sorted(it["item_id"] for it in _sto["equip"]),
                any("2 of the 18 our store would list first are stored" in m for m in _logs)),
               ("swap", [1000400, 1000500], [1000050, 1000100, 1000101], True)))
checks.append(("... none for a buyer (not listing), nor with the 150k piece alone stored",
               (_trip(_bs_held, _bs_kept)[0], _trip(_bs_held, {"equip": _bs_kept["equip"][:1]}, listing=True)[0]), (None, None)))
checks.append(("nx_ids: the feed's NX pieces and NX stackables; not equipment, stars or scrolls",
               sorted(sp.nx_ids({1057295: {"kind": "NX piece", "group": "NX"}, 1472018: {"kind": "equip piece", "group": "Equipment"},
                                 2070006: {"kind": "NX piece", "group": "Throwing Stars"}, 5390000: {"kind": "stackable", "group": "NX"},
                                 2040804: {"kind": "stackable", "group": "Scroll"}})), [1057295, 5390000]))
# standing(): our own store's window up: the rows it opened with, less the units sold since it opened, row by row
import store as _store  # noqa: E402
import store_policy as _spol  # noqa: E402
import types as _types  # noqa: E402
from datetime import datetime as _dt  # noqa: E402
_sd_dir = tempfile.mkdtemp(prefix="mm_standing_")
_sd_saved = (sys.modules.get("shop_reader"), _store.is_own_store, _spol.OPEN_ROWS, _spol.STORE_SALES)
_spol.OPEN_ROWS, _spol.STORE_SALES = os.path.join(_sd_dir, "rows.json"), os.path.join(_sd_dir, "sales.jsonl")
_T = 1_800_000_000.0
json.dump({"opened_at": _T, "rows": [{"item_id": i, "quantity": q, "sold": False}
                                     for i, q in ((1000100, 1), (1000101, 1), (1000102, 1), (2040001, 5), (2070001, 1))]},
          open(_spol.OPEN_ROWS, "w"))
with open(_spol.STORE_SALES, "w") as _f:
    for _iid, _u, _dt_s in ((2070001, 1, -60), (1000101, 1, 30), (2040001, 3, 40)):   # (the star set's: before it opened)
        _f.write(json.dumps({"item_id": _iid, "units": _u, "at": _dt.fromtimestamp(_T + _dt_s).astimezone().isoformat()}) + "\n")
_sd_out = []
for _anchor, _own in (((10, 10), True), ((10, 10), False), (None, True)):
    sys.modules["shop_reader"] = _types.SimpleNamespace(grab=lambda h: None, find_anchor=lambda f, _a=_anchor: _a)
    _store.is_own_store = lambda f, a, _o=_own: _o
    _sd_out.append(sp.standing(None))
os.remove(_spol.OPEN_ROWS)
sys.modules["shop_reader"] = _types.SimpleNamespace(grab=lambda h: None, find_anchor=lambda f: (10, 10))
_store.is_own_store = lambda f, a: True
_sd_out.append(sp.standing(None))
if _sd_saved[0] is None:
    sys.modules.pop("shop_reader", None)
else:
    sys.modules["shop_reader"] = _sd_saved[0]
_store.is_own_store, _spol.OPEN_ROWS, _spol.STORE_SALES = _sd_saved[1:]
checks.append(("standing: ours: the rows less the piece sold and 3 of 5 scrolls (the star set sold before it opened "
               "stands); another's shop window: None; no window: None; ours, no rows file: '?'",
               _sd_out, [[1000100, 1000102, 2040001, 2070001], None, None, "?"]))

# the hold list's (owner, 2026-12-17): always stored, whatever the tab holds; never taken out or swapped out
_ring = 1112223
_heq = {"equip": {k: [1000000 + k, 1] for k in range(1, 28)}}
_heq["equip"][28] = [_ring, 1]
checks.append(("held: the ring stored though Equip holds 2; none with storage full; Equip 28 with it: the ring first, then "
               "the rest down to 15",
               (ids(sp.to_store({"equip": {1: [1000100, 1], 2: [_ring, 1]}}, gfair)),
                sp.to_store({"equip": {1: [_ring, 1]}}, gfair, free=0),
                ids(sp.to_store(_heq, gfair))[0], len(sp.to_store(_heq, gfair))),
               ([_ring], [], _ring, 13)))
checks.append(("held: GFA 60% stored as soon as it's bought, alone in the Use tab; another scroll stays (OWNER_DECISIONS 316)",
               ids(sp.to_store({"use": {1: [2040801, 1], 2: [2040800, 1]}}, gfair)), [2040801]))
import trade_items as _ti
_ti.HOLD_IDS[2040500] = "a held scroll (test)"
try:
    _hs = {"use": [{"item_id": 2040500, "units": 1}]}
    _hout = (sp.to_swap({"use": {1: [2040999, 1]}}, _hs, gfair), ids(sp.to_take({}, _hs, gfair)))
finally:
    del _ti.HOLD_IDS[2040500]
checks.append(("held: never swapped out for a dearer stackable, never taken out to fill a store", _hout, ([], [])))

for what, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), what, "" if ok else f": got {got!r}, want {want!r}")
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
