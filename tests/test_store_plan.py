"""store.plan's choice of the store's slots (owner, 2026-10-13: "what maximizes liquidity at sale first. so if all sold
then we get most mesos back"): the SLOTS that bring the most mesos back if all sell, not the most profit; NX first in
store order. Made-up stock, feed and buy log. Prints each case and ends with "FAILURES: n"."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tempfile

import store
import trade_items  # noqa: E402
import buy_rule  # noqa: E402
store._live_factors = lambda: None   # (the LIST_EXTRA prices; factors in the feed: the last check)

store.STORE_LOCATION = os.path.join(tempfile.mkdtemp(), "store_location.json")   # (not this PC's store's location)
# (the three "scrolls" stat scrolls by id: the store's first tier is NX and the stat scrolls, owner 2026-11-30; they were
#  made-up ids 1-3, which the store now ranks with the Etc items in the second tier)
S1, S2, S3 = 2040001, 2040005, 2040300
NAMES = {"Cheap Bulk": S1, "Dear Single": S2, "Big Margin": S3, "Hat NX": 4}
store.traded_names = lambda: NAMES
inventory = {"use": [{"slot": 0, "name": "Cheap Bulk", "count": 10, "why": "ok"},     # 10 x 9,999: ~97k back, 2k profit
                     {"slot": 1, "name": "Dear Single", "count": 1, "why": "ok"},     # 1 x 59,999: ~58k back, 8k profit
                     {"slot": 2, "name": "Big Margin", "count": 1, "why": "ok"}],     # 1 x 29,999: ~29k back, 24k profit
             "deco": [{"slot": 0, "name": "Hat NX", "count": 1, "why": "ok"}]}        # 1 x 19,999: ~19k back
fair = {S1: 10_700, S2: 64_000, S3: 32_000, 4: 21_400}
feed = {i: {"item_id": i, "fair": f} for i, f in fair.items()}
cost = {S1: 9_500, S2: 50_000, S3: 5_000, 4: 10_000}
units = {S1: 10, S2: 1, S3: 1, 4: 1}
buys = [{"outcome": "bought", "item_id": i, "units": units[i], "cost": cost[i] * units[i]} for i in fair]
checks = []
store.SELL_NX = True   # (NX listed, owner 2026-10-16; the day of scrolls only and the hold list: checked after)
real = store.SLOTS
store.SLOTS = 2
chosen, notes = store.plan(inventory, feed, buys)
checks.append(("2 slots: the scrolls the cheapest by fair first (owner, 2026-12-09: \"we try to list the cheapest items "
               "first\"; till then the most mesos back): 10.7k, 32k, not the 64k",
               sorted(e["name"] for e in chosen), ["Big Margin", "Cheap Bulk"]))
store.SLOTS = 3
chosen, _ = store.plan(inventory, feed, buys)
checks.append(("3 slots: then the big margin (29k back) over the NX hat (19k back)",
               sorted(e["name"] for e in chosen), ["Big Margin", "Cheap Bulk", "Dear Single"]))
store.SLOTS = 4
chosen, _ = store.plan(inventory, feed, buys)
checks.append(("store order: NX before the scrolls, each by price each, the dearest first (owner, 2026-10-14)",
               [e["name"] for e in chosen], ["Hat NX", "Dear Single", "Big Margin", "Cheap Bulk"]))
chosen, _ = store.plan(inventory, feed, [b for b in buys if b["item_id"] != S1])
checks.append(("held but never bought by the buyer (owner, 2026-11-25: \"list all the item of value we have\"): every unit "
               "listed, cost 0", [(e["count"], e["cost_each"]) for e in chosen if e["name"] == "Cheap Bulk"], [(10, 0)]))
# Equipment (owner, 2026-11-25: bought, so listed): an Equip tab's piece by its own copy's fair, never the feed's
_fair_of, store.equip_fair = store.equip_fair, lambda item_id, copy, *_: {"good": 87_650.0}.get((copy or {}).get("is"))
_inv = {"use": inventory["use"][:1],
        "equip": [{"slot": 0, "name": "Red Hat", "count": 1, "item_id": 1002000, "why": "ok", "copy": {"is": "good"}},
                  {"slot": 1, "name": "Red Hat", "count": 1, "item_id": 1002000, "why": "ok", "copy": {"is": "odd"}}]}
chosen, notes = store.plan(_inv, {**feed, 1002000: {"item_id": 1002000, "fair": 5}}, buys)
checks.append(("an equipment piece: listed at its copy's fair, rounded down (not the feed's 5), one unit; a copy the "
               "equipment table can't price: kept, not listed, and not to the NPC either (owner, 2026-11-29: \"make it such "
               "that only those ever bought for npc sell can ever be sold to npc\"; until then it went to the NPC)",
               ([(e["name"], e["kind"], e["count"], e["price"]) for e in chosen if e["tab"] == "equip"],
                [n for n in notes if "Red Hat" in n]),
               ([("Red Hat", "equip", 1, 87_599)], ["Red Hat: no price for this copy in the equipment table: not listed"])))
_star = {"slot": 9, "name": "Subi Throwing-Stars", "count": 1, "item_id": 2070006, "why": "ok"}
store.SLOTS = 5
chosen, _ = store.plan({"use": inventory["use"][:2] + [_star], "deco": inventory["deco"], "equip": _inv["equip"][:1]},
                       {**feed, 1002000: {"item_id": 1002000, "fair": 5}, 2070006: {"item_id": 2070006, "fair": 90_000}},
                       buys)
checks.append(("store order: equipment (throwing stars with it), then NX, then scrolls, each the dearest first (owner, "
               "2026-11-25: \"equip first, then nx then scroll. and in order of expensive to cheap\"; 2026-11-27: \"the "
               "throwing stars group it with equips\")", [e["name"] for e in chosen],
               ["Subi Throwing-Stars", "Red Hat", "Hat NX", "Dear Single", "Cheap Bulk"]))
# (owner, 2026-12-01: "stackables should all just get listed at the very bottom and end. so it goes equip+stars, nx,
#  scrolls, etc"): an Etc item dearer than a scroll still after every scroll
NAMES["Mushmom Spore"] = 4000048
store.SLOTS = 6
chosen, _ = store.plan({"use": inventory["use"][:2] + [_star], "deco": inventory["deco"],
                        "etc": [{"slot": 0, "name": "Mushmom Spore", "count": 1, "why": "ok"}]},
                       {**feed, 2070006: {"item_id": 2070006, "fair": 90_000}, 4000048: {"item_id": 4000048, "fair": 40_000}},
                       buys)
checks.append(("store order: the Etc items last, after the scrolls (equip+stars, NX, scrolls, Etc)", [e["name"] for e in chosen],
               ["Subi Throwing-Stars", "Hat NX", "Dear Single", "Cheap Bulk", "Mushmom Spore"]))
# (owner, 2026-12-11: "the sacks like stumpy or whatever sacks go above scrolls. not under it"): a sack cheaper than
#  every scroll shown after the NX, before the scrolls; the Etc item still last
NAMES["Black Sack: Stumpy"] = 2100011
store.SLOTS = 7
chosen, _ = store.plan({"use": inventory["use"][:2] + [_star, {"slot": 5, "name": "Black Sack: Stumpy", "count": 1, "why": "ok"}],
                        "deco": inventory["deco"], "etc": [{"slot": 0, "name": "Mushmom Spore", "count": 1, "why": "ok"}]},
                       {**feed, 2070006: {"item_id": 2070006, "fair": 90_000}, 4000048: {"item_id": 4000048, "fair": 40_000},
                        2100011: {"item_id": 2100011, "fair": 5_000}}, buys)
checks.append(("store order: a summoning sack above the scrolls (equip+stars, NX, sacks, scrolls, Etc)", [e["name"] for e in chosen],
               ["Subi Throwing-Stars", "Hat NX", "Black Sack: Stumpy", "Dear Single", "Cheap Bulk", "Mushmom Spore"]))
del NAMES["Mushmom Spore"], NAMES["Black Sack: Stumpy"]
store.SLOTS = 4
# One of each non-stackable item until it sells (owner, 2026-11-27, after two identical Rowers listed side by side): two
# identical equipment copies -> one listed; a copy of the item with other stats -> listed too
_ck, store._copy_key = store._copy_key, lambda c: (c or {}).get("stats")
store.equip_fair = lambda item_id, copy, *_: 350_000.0
_rowers = {"equip": [{"slot": k, "name": "Rower", "count": 1, "item_id": 1462007, "why": "ok", "copy": {"stats": st}}
                     for k, st in enumerate(("WATK 75", "WATK 75", "WATK 77"))]}
chosen, notes = store.plan(_rowers, feed, buys)
checks.append(("two identical Rowers and one with other stats: all three listed (owner, 2026-12-09 23:10: \"in terms of "
               "listing for equipments, there is no need to try to avoid duplicates\"; one of the twins till then)",
               (sorted(e["slot"] for e in chosen if e["name"] == "Rower"), sum("one already in the store" in n for n in notes)),
               ([0, 1, 2], 0)))
chosen, _ = store.plan({"use": [{"slot": k, "name": "Subi Throwing-Stars", "count": 1, "item_id": 2070006, "why": "ok"}
                               for k in range(3)]}, {**feed, 2070006: {"item_id": 2070006, "fair": 700_000}}, buys)
checks.append(("three Subi sets: all three listed (owner, 2026-12-09 23:40: \"with stars just like equipments you can list "
               "them no quantity restrictions\")", [e["name"] for e in chosen].count("Subi Throwing-Stars"), 3))
chosen, _ = store.plan({"setup": [{"slot": k, "name": "Chair", "count": 1, "item_id": 3010000, "why": "ok"} for k in range(2)]},
                       {**feed, 3010000: {"item_id": 3010000, "fair": 50_000}}, buys)
checks.append(("two of a Set-up item (a chair): one listed", [e["name"] for e in chosen], ["Chair"]))
# After a failed listing the rest found again in the tab read anew (store.find_again): an equipment copy by its own key
# ("ck"), so after the twins became listable side by side ("one" None for equipment) none came up "not found"
# (Counterfeits' store, 2026-12-10 08:41: 7 of 18 listed; owner: "why is our seller's store half open")
chosen, _ = store.plan(_rowers, feed, buys)
_rw = sorted((e for e in chosen if e["name"] == "Rower"), key=lambda e: e["slot"])
_moved = [dict(r, slot=r["slot"] + 5) for r in _rowers["equip"]]   # (the tab read again: every copy 5 slots on)
_left, _lost = store.find_again(_rw, {"equip": _moved})
_left2, _lost2 = store.find_again(_rw, {"equip": _moved[:2]})       # (the WATK 77 copy gone)
_left3, _ = store.find_again(_rw, {"use": []})                       # (another tab read: the equipment as it was)
checks.append(("after a failed listing every equipment copy is found again by its own key, each slot once; a copy gone: "
               "that one only; a tab not read: as it was",
               ([e["ck"] for e in _rw], [(r["slot"], r["ck"]) for r in _left], _lost, [r["ck"] for r in _lost2],
                [r["slot"] for r in _left2], _left3 == _rw),
               (["WATK 75", "WATK 75", "WATK 77"], [(5, "WATK 75"), (6, "WATK 75"), (7, "WATK 77")], [], ["WATK 77"], [5, 6], True)))
store._copy_key, store.equip_fair = _ck, _fair_of
import buyer as _buyer  # noqa: E402
import packet_shop as _ps  # noqa: E402
_tab, _stats = _buyer.equip_table, _ps.copy_stats
_copy = {"serial": "aaaaaaaaaa000000", "stats": {}}
_key = __import__("equip_feed").key_of({"WATK": 7}, 0)
_table = {"items": {"1002000": {_key: {"s": [[90_000, "a", "01"], [100_000, "b", "02"],
                                          [110_000, "c", "03"], [1_000, "d", "aaaaaaaaaa"]], "a": []}}}}
_buyer.equip_table = lambda: _table
_ps.copy_stats = lambda it: {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
_got = _fair_of(1002000, _copy)
checks.append(("a copy's fair: the table's sales of copies with its stats, our own buy of it (its serial) left out",
               (round(_got) if _got else _got, _fair_of(1002001, _copy), _fair_of(1002000, None)), (100_000, None, None)))
import time  # noqa: E402
_g = _table["items"]["1002000"][_key]
_g["a"], _g["w"] = [[120_000, "f", "06"], [80_000, "us", "aaaaaaaaaa"]], [[97_000, "e", "05"]]   # (ours: by its serial, no offer)
_got = [round(_fair_of(1002000, _copy, h) if h is not None else _fair_of(1002000, _copy)) for h in (2.9, 3, None)]
_g["a"][0] = [96_000, "f", "06"]
_got.append(round(_fair_of(1002000, _copy, 4)))
# our other copy (the Rowers of 2026-11-27): still its seller's live ask at the price we paid in the table; held by us, it
# is no offer to price this one by
_g["a"], _g["w"] = [[50_000, "seller", "cccccccccc"]] + [[120_000, "f%d" % k, "1%d" % k] for k in range(3)], []
_rower = [round(_fair_of(1002000, _copy, 99, ours)) for ours in ((), ("cccccccccc000000", "aaaaaaaaaa000000"))]
checks.append(("an identical copy we hold, still its seller's live ask in the table: left out of the other's price",
               (_rower[0] < 100_000, _rower[1]), (True, 100_000)))   # (its fair, the sales median: this table has no quote
# side; until 2026-12-07 half the 10th percentile of the three 120,000 asks, 109,545)
checks.append(("listed 3 h+ unsold (owner, 2026-11-27; listed time, 2026-12-07; 3 h, 2026-12-09): the lowest of fair, the "
               "cheapest offer now and the cheapest unsold one of the last 3 days (97,000); under 3 h listed its fair (100,000); not "
               "listed yet: its fair; a cheaper live offer",
               _got, [100_000, 97_000, 100_000, 96_000]))
_buyer.equip_table, _ps.copy_stats, store.equip_fair = _tab, _stats, _fair_of
# The lone buyer scrapes while it holds nothing to sell (owner, 2026-11-25: "if there isn't any items at all the buyer
# trigger runner also scrapes until the first buy"): nothing = every tab empty by the server's data, never "not known"
_tab_of = store.server_tab
_held = {}
store.server_tab = lambda tab: _held.get(tab, [])
_got = [store.holds_nothing()]
_held["equip"] = [{"slot": 0}]
_got.append(store.holds_nothing())
_held.clear()
_held["deco"] = None
_got.append(store.holds_nothing())
store.server_tab = _tab_of
checks.append(("holds nothing: every tab empty; not with a piece in the Equip tab; not when a tab isn't known",
               _got, [True, False, False]))
import sqlite3  # noqa: E402
import time  # noqa: E402
_db = sqlite3.connect(":memory:")
_db.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, channel, room, started_at, finished_all)")
_db.execute("CREATE TABLE crawl_shops (crawl_id, x, y)")
_ago = lambda h: time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - h * 3600))   # noqa: E731
for _ch, _free in {1: (3, 2, 3), 2: (0, 0, 3), 3: (3, 3, 9), 4: (3, 3, 1), 5: (3, 3, 3), 6: (2, 2, 2)}.items():   # free spots,
    for _i, _n in enumerate(_free):                                                      # the oldest look first
        _id = _db.execute("INSERT INTO crawls (channel, room, started_at, finished_all) VALUES (?, 1, ?, 1)",
                          (_ch, _ago((11, 9, 6)[_i] if _ch == 6 else (6, 3, 1)[_i]))).lastrowid
        _db.executemany("INSERT INTO crawl_shops VALUES (?, ?, 0)",   # (10 shops; channel 5: 2; the fake free_spots below
                        [(_id, _n)] * (2 if _ch == 5 else 10))        #  reads the free spots back from them)
_saved = store.bad_places, store.floors, store.spot_model.free_spots
store.bad_places = lambda *a: []
store.floors = lambda room: [490]
store.spot_model.free_spots = lambda room, fy, signs, *a: [(0, 1.0, 50)] * signs[0][0]
checks.append(("store rooms from this PC's own crawls (no table from the server): 2-4 free spots at a look under 4 h old "
               "and a spot at the look before, 70%+ full (channel 1; not 2, full at the look before; nor 3, 9 free now; "
               "nor 4, 1 free now; nor 5, 2 shops and 3 free: 40% full; nor 6, last seen 6 h ago)",
               store.roomy_places(_db, rooms={1}), [(1, 1)]))
store.bad_places, store.floors, store.spot_model.free_spots = _saved
store.SELL_NX = False
chosen, notes = store.plan(inventory, feed, buys)
checks.append(("scrolls only (owner, 2026-10-15: no more NX sold): the NX hat not listed, noted as held",
               ("Hat NX" in [e["name"] for e in chosen], any(n.startswith("NX: Hat NX") for n in notes)), (False, True)))
store.SELL_NX = True
store.trade_items.HOLD_IDS[4] = "Hat NX"   # (as if on the owner's hold list)
chosen, notes = store.plan(inventory, feed, buys)
checks.append(("the owner's hold list (2026-10-16: bought, never sold): the hat not listed, noted as held; the scrolls are",
               (sorted(e["name"] for e in chosen), any(n.startswith("Hat NX: held") for n in notes)),
               (["Big Margin", "Cheap Bulk", "Dear Single"], True)))
del store.trade_items.HOLD_IDS[4]
# One of each NX item per store (owner, 2026-10-15: "if we have multiple of nx items even if they would each
# individually fall into the top 18, we can only list 1 per shop")
two_hats = dict(inventory, deco=[{"slot": 0, "name": "Hat NX", "count": 1, "why": "ok"},
                                 {"slot": 1, "name": "Hat NX", "count": 1, "why": "ok"}])
two_buys = [b for b in buys if b["item_id"] != 4] + [{"outcome": "bought", "item_id": 4, "units": 2, "cost": 20_000}]
chosen, notes = store.plan(two_hats, feed, two_buys)
checks.append(("two of the same NX hat, room for both: one listed, the other noted",
               ([e["name"] for e in chosen].count("Hat NX"), any("one already in the store" in n for n in notes)),
               (1, True)))
chosen, notes = store.plan(two_hats, feed, two_buys,
                           listed=[{"item_name": "Hat NX", "price": store.sell_price(fair[4]), "quantity": 1}])
checks.append(("one hat already in the store (filled again): the other isn't listed",
               [e["name"] for e in chosen].count("Hat NX"), 0))
# Which items get the slots (owner, 2026-10-16 evening): NX under 100k first, then the scrolls, then NX at 100k+ only in
# slots left; a scroll split with the other account is listed like any other
store.traded_names = lambda: {"Dear NX": 10, "Cheap NX": 11, "Low Scroll": 2040301, "Mid Scroll": 2040302}
inv2 = {"use": [{"slot": 0, "name": "Low Scroll", "count": 1, "why": "ok"}, {"slot": 1, "name": "Mid Scroll", "count": 1, "why": "ok"}],
        "deco": [{"slot": 0, "name": "Dear NX", "count": 1, "why": "ok"}, {"slot": 1, "name": "Cheap NX", "count": 1, "why": "ok"}]}
feed2 = {10: {"item_id": 10, "fair": 400_000}, 11: {"item_id": 11, "fair": 50_000}, 2040301: {"item_id": 2040301, "fair": 9_000},
         2040302: {"item_id": 2040302, "fair": 30_000}}
buys2 = [{"outcome": "bought", "item_id": i, "units": 1, "cost": 1000} for i in feed2]
store.LIQUIDATION_TOP = False   # (the kind order these cases check: the rule before OWNER_DECISIONS 28)
store.KIND_TIERS = True   # (and the kind tiers, before 2026-12-02)
store.SLOTS = 2
chosen, notes = store.plan(inv2, feed2, buys2)
checks.append(("2 slots: the NX under 100k (50k) first, then the best scroll (30k); not the 400k NX nor the 9k scroll",
               sorted(e["name"] for e in chosen), ["Cheap NX", "Mid Scroll"]))
store.SLOTS = 4
chosen, notes = store.plan(inv2, feed2, buys2)
checks.append(("4 slots: every scroll before the 400k NX; it gets the slot left", sorted(e["name"] for e in chosen),
               ["Cheap NX", "Dear NX", "Low Scroll", "Mid Scroll"]))
store.SLOTS = 2
chosen, notes = store.plan(inv2, feed2, buys2, split={2040302})
checks.append(("a scroll the other account holds some of too (split) is listed all the same (owner, 2026-10-16 evening)",
               (sorted(e["name"] for e in chosen), any("split" in n for n in notes)), (["Cheap NX", "Mid Scroll"], False)))
store.LIQUIDATION_TOP = True   # OWNER_DECISIONS 28: the most value (units x our list price) first, whatever the kind
store.SLOTS = 2
chosen, notes = store.plan(inv2, feed2, buys2)
checks.append(("liquidation top, 2 slots: the 400k NX and the 50k NX (the most value), not the scrolls",
               sorted(e["name"] for e in chosen), ["Cheap NX", "Dear NX"]))
store.SLOTS = 3
chosen, notes = store.plan(inv2, feed2, buys2)
checks.append(("liquidation top, 3 slots: then the 30k scroll; the 9k scroll is left out",
               sorted(e["name"] for e in chosen), ["Cheap NX", "Dear NX", "Mid Scroll"]))
store.traded_names = lambda: NAMES
store.SLOTS = real
store.KIND_TIERS = False

# The cost of what we hold: each item's newest buys, as many units as held (owner, 2026-10-14: "some scrolls have been
# bought at multiple different shops with different unit price points"; the all-time average counted sold units too)
import store_policy  # noqa: E402
lots = [{"outcome": "bought", "item_id": 9, "units": 1, "cost": 8_000, "at": "2026-10-13T10:17:00-06:00"},
        {"outcome": "bought", "item_id": 9, "units": 1, "cost": 25_000, "at": "2026-10-14T07:39:00-06:00"},
        {"outcome": "bought", "item_id": 9, "units": 2, "cost": 80_000, "at": "2026-10-14T09:21:00-06:00"},
        {"outcome": "skipped", "item_id": 9, "units": 5, "cost": 1, "at": "2026-10-14T11:00:00-06:00"}]
checks.append(("held 3 of 4 bought (8k, 25k, 2 x 40k): the newest 3, 35,000 each (the all-time average said 28,250)",
               round(store_policy.lot_costs({9: 3}, lots)[9]), 35_000))
checks.append(("...held 1: the newest (40,000); held more than bought: the average of all 4",
               (round(store_policy.lot_costs({9: 1}, lots)[9]), round(store_policy.lot_costs({9: 9}, lots)[9])),
               (40_000, 28_250)))
store.traded_names = lambda: {"Lot Scroll": 9}
chosen, _ = store.plan({"use": [{"slot": 0, "name": "Lot Scroll", "count": 3, "why": "ok"}]},
                       {9: {"item_id": 9, "fair": 60_000}}, lots)
checks.append(("store.plan: the 3 held at their own buys' cost, 35,000 each", (chosen[0]["count"], chosen[0]["cost_each"]),
               (3, 35_000)))
store.traded_names = lambda: NAMES

# Priced at fair, rounded down to 3 leading digits then 9s, wherever the store stands (owner, 2026-11-16: "we are no
# longer going to sell at a discount"; OWNER_DECISIONS 52; was the location table's factor x 0.95)
checks.append(("location not known: fair, rounded down", store.sell_price(47_682), 47_599))
# (owner, 2026-11-25: "the last first two values to be variable. so say its 2039 fair, it should be 1999. if its
# 32392993 fair the listed price is 31999999"): the first two digits kept, the rest 9s, at or under fair
# (owner, 2026-11-27: "right now we do 2 digits before 9s. i want 3 now"): three leading digits, then 9s
checks.append(("the store's price: fair, rounded down to three leading digits then 9s (owner, 2026-11-27; no discount since 2026-12-07)",
               [store.sell_price(f) for f in (44_444, 2_903, 2_039, 32_392_993, 1_500, 1_000, 999, 18_186, 95, 0.5)],
               [44_399, 2_899, 2_039, 32_299_999, 1_499, 999, 999, 18_099, 95, 1]))
_two = lambda f, p: (int(f) - 10 ** (len(str(int(f))) - 3) < p <= f   # noqa: E731
                      and (p + 1) % 10 ** (len(str(p + 1)) - 3) == 0)   # (under fair by less than one step; 3 digits, then 9s)
checks.append(("... always at most fair, three leading digits then 9s, under it by less than one step; and the price "
                "the buy rule's store_price gives at LIST_AT",
               (all(_two(f, store.sell_price(f)) for f in range(1_000, 3_000_000, 7_919)),
                store.sell_price(47_682) == buy_rule.store_price(47_682, buy_rule.LIST_AT), buy_rule.LIST_AT), (True, True, 1.0)))
# (the factors from the table file itself: it's rebuilt as data comes in, 2026-10-14 twice; the prices it gives are
# checked here: the table, the ...999 rounding)
TABLE = json.load(open(store.LOCATION_FACTORS, encoding="utf-8"))["factor"]
store.set_store_location(1, 1, "test", log=lambda *a: None)
f11 = TABLE["1"]["1"]
checks.append((f"channel 1 room 1 (the table's x{f11}): still fair, rounded down", store.sell_price(47_682), 47_599))
store.set_store_location(10, 9, "test", log=lambda *a: None)
f109 = TABLE["10"]["9"]
checks.append((f"channel 10 room 9 (the table's x{f109}): still fair, rounded down", store.sell_price(47_682), 47_599))
checks.append(("a place given: no change", store.sell_price(47_682, (1, 1)), 47_599))
store.set_store_location(None, None, "test", log=lambda *a: None)
checks.append(("location cleared: the same", store.sell_price(47_682), 47_599))
checks.append(("rounding (owner, 2026-10-17): the first 3 digits, then 9s",
               [buy_rule.store_price(f, 0.94) for f in (2_000_000, 200_000, 47_682, 6_377, 800)],
               [1_879_999, 187_999, 44_799, 5_989, 752]))
checks.append(("rounding: always DOWN (owner, 2026-11-16; was the closest, up as well, 2026-10-17)",
               [buy_rule.store_price(f, 1.0) for f in (188_600, 188_400, 5_996, 1_880_000, 6_377, 800)],
               [187_999, 187_999, 5_989, 1_879_999, 6_369, 800]))

# the store's name from what it lists (owner, 2026-11-25: "Eq Nx Scroll if it has any of those. if not just items. and
# if just one then just that. so in this case right now it will be Eq Scroll")
_L = lambda kind, iid: {"kind": kind, "item_id": iid}
_names = []
for _listings in ([_L("equip", 1060063), _L("equip", 1040067), _L("scroll", 2040501)],   # (Brahma's store, 2026-11-25)
                  [_L("equip", 1060063), _L("NX", 5000000), _L("scroll", 2040501), _L("scroll", 2000000)],
                  [_L("NX", 5000000)], [_L("scroll", 2040501)], [_L("scroll", 2000000), _L("scroll", 4000036)], []):
    store.note_plan(_listings)
    _names.append(store.store_name())
# (owner, 2026-12-10: "if all i sell is equipments then shop name is \"Equips\", same with scrolls \"Scrolls\", Nx as \"Nx\"";
# a mix keeps the account's name, "Items" without one)
checks.append(("the store's name: Equips, Scrolls, Nx when it lists only that; a mix or nothing: Items",
               _names, ["Items", "Items", "Nx", "Scrolls", "Items", "Items"]))
_names = []
for _listings in ([_L("equip", 1060063), _L("equip", 1040067)], [_L("scroll", 2040501), _L("scroll", 2043002)],
                  [_L("NX", 2070006), _L("NX", 2070005)], [_L("equip", 1060063), _L("NX", 2070006)],
                  [_L("NX", 5000000), _L("NX", 2430045)]):
    store.note_plan(_listings)
    _names.append(store.store_name())
checks.append(("... only equipment: Equips; only scrolls: Scrolls; star sets (plan's \"NX\") aren't NX: Items; NX: Nx",
               _names, ["Equips", "Scrolls", "Items", "Items", "Nx"]))
_cfg = store._local_cfg
store._local_cfg = lambda: {"store_name": "Low"}
store.note_plan([_L("equip", 1060063), _L("scroll", 2040501)])
_mixed = store.store_name()
store.note_plan([_L("scroll", 2040501)])
checks.append(("... Counterfeits (\"Low\"): a mix Low, only scrolls Scrolls", (_mixed, store.store_name()), ("Low", "Scrolls")))
store._local_cfg = _cfg
store.PLANNED_KINDS[0] = None
# (a plan names only the store it was made for: Brahma's relist 2026-12-11 08:15 reopened with the 07:53 store's plan of
#  18 equips, listed 9 scrolls too and was named "Equips"; owner: "it had eq and scrolls. it should just be named items")
_typed, _saved = [], (store.type_text, store.sr.press_key, store.sr.grab, store.sr.find_anchor, store.sr.click, store.time.sleep)
store.type_text = lambda name, pace: _typed.append(name)
store.sr.press_key = store.sr.click = lambda *a, **k: None
store.sr.grab, store.sr.find_anchor, store.time.sleep = (lambda h: "frame"), (lambda f: (0, 0)), (lambda s: None)
store.note_plan([_L("equip", 1060063), _L("equip", 1040067)])
_got = [store.name_store(1, (0, 0), log=lambda s: None), store.name_store(1, (0, 0), log=lambda s: None)]
(store.type_text, store.sr.press_key, store.sr.grab, store.sr.find_anchor, store.sr.click, store.time.sleep) = _saved
checks.append(("... the plan names one store: a reopen with no new plan (a relist) is Items", (_got, _typed),
               (["open", "open"], ["Equips", "Items"])))

# 18 slots, the NX and scrolls first; equipment and stars (the most mesos back first) in the slots left, no cap (owner,
# 2026-11-28: "go back to 18. but again prioritize nx and scrolls items so list all those if you can list them all. and
# only if theres space you list an equip item + stars"; "no cap for equipments. but they are capped by space left")
_saved = (store.SLOTS, store.equip_fair, store._copy_key)
store.SLOTS = 18
store.equip_fair = lambda item_id, copy, *_: (copy or {}).get("fair")
store._copy_key = lambda c: (c or {}).get("stats")
_nx = lambda n: [{"slot": k, "name": f"NX {k}", "count": 1, "item_id": 5000000 + k, "why": "ok"} for k in range(n)]
_gear = {"equip": [{"slot": k, "name": f"Gear {k}", "count": 1, "item_id": 1302000 + k, "why": "ok",
                    "copy": {"stats": k, "fair": f}} for k, f in enumerate((900_000, 300_000, 500_000))],
         "use": [{"slot": 0, "name": "Subi Throwing-Stars", "count": 1, "item_id": 2070006, "why": "ok"}]}
_feed = {**{5000000 + k: {"item_id": 5000000 + k, "fair": 20_000 + k} for k in range(20)},
         2070006: {"item_id": 2070006, "fair": 700_000}}
_pick = lambda n, listed=(): sorted(e["name"] for e in store.plan({**_gear, "deco": _nx(n)}, _feed, [], listed=listed)[0]
                                    if store.is_gear(e))
# (now: one tier by liquidation value, owner 2026-12-02: "going forward both stores just list their highest liquidatable
#  value items. instead of nx scrolls first": the 900k, 700k, 500k and 300k pieces before any ~20k NX)
checks.append(("by liquidation value, whatever the tab (owner, 2026-12-04: \"by liquidation value\"; the fullest tab first "
               "2026-12-03 to 12-04): 20 NX in Deco, the tab holding the most, and the 4 pieces of equipment and stars "
               "(300k-900k) get slots first, then 14 NX",
               (store.KIND_TIERS, len(store.plan({**_gear, "deco": _nx(20)}, _feed, [])[0]), _pick(20)),
               (False, 18, ["Gear 0", "Gear 1", "Gear 2", "Subi Throwing-Stars"])))
checks.append(("... 2 NX in Deco, 3 pieces in Equip: all listed (room for every one)",
               sorted(e["name"] for e in store.plan({**_gear, "deco": _nx(2)}, _feed, [])[0]),
               ["Gear 0", "Gear 1", "Gear 2", "NX 0", "NX 1", "Subi Throwing-Stars"]))
_bought = [i for i in range(2040000, 2050000) if not trade_items.not_traded(i)][:25]   # (stat scrolls we buy: a cut one goes to an NPC)
_two = {"deco": _nx(20), "use": [{"slot": k, "name": f"Scroll {k}", "count": 1, "item_id": _bought[k], "why": "ok"}
                                 for k in range(25)]}
_fs = {**_feed, **{_bought[k]: {"item_id": _bought[k], "fair": 5_000} for k in range(25)}}
checks.append(("a 30-slot tab nearly full goes first (owner, 2026-12-04): 25 cheap scrolls in Use (5k; 24+ of its 30 slots), "
               "20 NX in Deco (20k): 18 scrolls listed, no NX",
               (sorted({e["tab"] for e in store.plan(_two, _fs, [])[0]}), len(store.plan(_two, _fs, [])[0])), (["use"], 18)))
checks.append(("... and the plan says why (by kind, the cheapest first; the fullest tab first is gone, owner 2026-12-09: "
               "\"no its now always equipment first\")",
               (any("by kind: equipment and stars, Use, Etc, NX; the cheapest first" in n for n in store.plan(_two, _fs, [])[1]),
                any("fullest" in n for n in store.plan(_two, _fs, [])[1])), (True, False)))
_23 = {"deco": _nx(20), "use": _two["use"][:23]}
checks.append(("... 23 in Use: still the fullest limited tab, so first (owner, 2026-12-09: \"always list the tab that is "
               "most full\"; under 24 by liquidation value till then)",
               sorted({e["tab"] for e in store.plan(_23, _fs, [])[0]}), ["use"]))
import traders as _trs  # noqa: E402
_st = (_trs.state, _trs.account)
_trs.account = lambda: "Me"
_trs.state = lambda: {"live": ["Me", "Other"], "traders": [{"account": "Other", "tabs": '{"equip": 29, "use": 3, "etc": 0}'},
                                                           {"account": "Gone", "tabs": '{"etc": 30}'}]}
checks.append(("the other live account's Equip at 29: Equip first here too (its 3 pieces), a dead account's tabs not counted",
               (store.top_tab(_two), sorted(e["name"] for e in store.plan({**_two, **_gear}, {**_fs, **_feed}, [])[0])[:3]),
               (("equip", 29), ["Gear 0", "Gear 1", "Gear 2"])))
_trs.state, _trs.account = _st
# The listing order with storage on (owner, 2026-12-09 22:20): "1. all the equipments ... AND any non-stackable use tab.
# so like stars 2. then scrolls, etc 3. then NX"; "we try to list the cheapest items first"; "scrolls first then etc"
_all = {"equip": _gear["equip"], "use": _gear["use"] + _two["use"], "deco": _nx(20)}
_k = [("gear" if store.is_gear(e) else e["kind"]) for e in store.plan(_all, {**_fs, **_feed}, [])[0]]
checks.append(("equipment and stars first, then scrolls, then NX: 4 pieces and stars, 14 of the 25 scrolls, no NX",
               (_k.count("gear"), len(_k) - _k.count("gear") - _k.count("NX"), _k.count("NX")), (4, 14, 0)))
store.SLOTS = 2
checks.append(("... the equipment and stars the cheapest by fair first: 2 slots, the 300k and 500k pieces (not the 700k "
               "stars or the 900k piece)", sorted(e["name"] for e in store.plan(_all, {**_fs, **_feed}, [])[0]),
               ["Gear 1", "Gear 2"]))
store.SLOTS = _saved[0]
_e = lambda kind, iid, fair: {"kind": kind, "item_id": iid, "fair": fair, "proceeds": fair, "profit": 0}   # noqa: E731
checks.append(("... a 10k star set before a 1M scroll, a 1M scroll before a 1k Etc item, an Etc item before a 1k NX piece",
               (store.list_order(_e("NX", 2070006, 10_000)) < store.list_order(_e("other", 2040001, 1_000_000)),
                store.list_order(_e("other", 2040001, 1_000_000)) < store.list_order(_e("other", 4000000, 1_000)),
                store.list_order(_e("other", 4000000, 1_000_000)) < store.list_order(_e("NX", 5000000, 1_000))),
               (True, True, True)))
checks.append(("a Use item that isn't a stat scroll (2100010) before a cheaper Etc item, after a dearer star set "
               "(owner, 2026-12-11: \"equips + stars then scrolls and all other use tabs stuff then etc then nx\")",
               (store.list_order(dict(_e("other", 2100010, 500_000), tab="use")) < store.list_order(_e("other", 4000000, 1_000)),
                store.list_order(_e("other", 2070006, 900_000)) < store.list_order(dict(_e("other", 2100010, 1_000), tab="use"))),
               (True, True)))
checks.append(("a summoning sack (Black Sack: Stumpy 2100011, Mano 2100010) before a cheaper stat scroll, the sacks the cheapest "
               "first, after a dearer star set; another Use item still with the scrolls (owner, 2026-12-11: \"the sacks like "
               "stumpy or whatever sacks go above scrolls. not under it\")",
               (store.list_order(dict(_e("other", 2100011, 900_000), tab="use")) < store.list_order(dict(_e("other", 2040001, 1_000), tab="use")),
                store.list_order(dict(_e("other", 2100010, 100_000), tab="use")) < store.list_order(dict(_e("other", 2100011, 900_000), tab="use")),
                store.list_order(_e("other", 2070006, 950_000)) < store.list_order(dict(_e("other", 2100011, 900_000), tab="use")),
                store.list_order(dict(_e("other", 2040001, 1_000), tab="use")) < store.list_order(dict(_e("other", 2000000, 2_000), tab="use"))),
               (True, True, True, True)))
_nx40 = {"deco": [{"slot": k, "name": f"NX {k}", "count": 1, "item_id": 5000000 + k, "why": "ok"} for k in range(40)],
         "use": _two["use"][:5]}
_f40 = {**_fs, **{5000000 + k: {"item_id": 5000000 + k, "fair": 3_000} for k in range(40)}}
checks.append(("... a Deco tab of 40 NX never counts as full (300 slots): the 5 dearer scrolls (5k) before the 3k NX",
               sorted(e["name"] for e in store.plan(_nx40, _f40, [])[0])[-5:], [f"Scroll {k}" for k in range(5)]))
store.KIND_TIERS = True   # (the tiers before 2026-12-02: these three checks)
checks.append(("tiers: 20 NX: 18 NX listed, no equipment or stars",
               (len(store.plan({**_gear, "deco": _nx(20)}, _feed, [])[0]), _pick(20)), (18, [])))
checks.append(("tiers: 17 NX: and the one most valuable piece of equipment (900k)", _pick(17), ["Gear 0"]))
checks.append(("tiers: 16 NX: and the 2 most valuable of equipment and stars (900k, the 700k stars), not 500k or 300k",
               _pick(16), ["Gear 0", "Subi Throwing-Stars"]))
store.KIND_TIERS = False
checks.append(("5 NX: and every piece of equipment and the stars (room for them all)", _pick(5),
               ["Gear 0", "Gear 1", "Gear 2", "Subi Throwing-Stars"]))
checks.append(("... with one piece already in the store (filled again after a stop): every piece still (copies of equipment "
               "may stand side by side since 2026-12-09)",
               _pick(5, listed=[{"item_name": "Gear 2", "price": 489_999, "quantity": 1}]),
               ["Gear 0", "Gear 1", "Gear 2", "Subi Throwing-Stars"]))
# (owner, 2026-12-13: "just don't sell anything that is 2.5mil+ in fair value. Until I reviewed it"; OWNER_DECISIONS 206)
_dear = {"equip": [{"slot": 0, "name": "Steel Slain", "count": 1, "item_id": 1472018, "why": "ok",
                    "copy": {"stats": 46, "fair": 10_666_666, "serial": "58f20b"}},
                   {"slot": 1, "name": "Gear 1", "count": 1, "item_id": 1302001, "why": "ok", "copy": {"stats": 1, "fair": 2_499_999}}],
         "use": [{"slot": 0, "name": "Dear Scroll", "count": 1, "item_id": 2049100, "why": "ok"}]}
_dfeed = {2049100: {"item_id": 2049100, "fair": 2_500_000}}
_cfg = store._local_cfg
_plan = lambda cfg: (store.__setattr__("_local_cfg", lambda: cfg), store.plan(_dear, _dfeed, []))[1]
_l, _n = _plan({})
checks.append(("2.5M+ fair held for the owner's review (the copy and the item), 2,499,999 listed",
               ([e["name"] for e in _l], sum("held for the owner's review" in n for n in _n)), (["Gear 1"], 2)))
_l, _ = _plan({"reviewed": {"58f20b": 13_499_999, "2049100": None}})
checks.append(("... reviewed: the copy at the owner's price, the item at its usual price",
               sorted((e["name"], e["price"]) for e in _l),
               [("Dear Scroll", 2_499_999), ("Gear 1", 2_499_999), ("Steel Slain", 13_499_999)]))
store._local_cfg = _cfg
store.SLOTS, store.equip_fair, store._copy_key = _saved

# The store's list checked before opening (owner, 2026-11-28: "its ok if it happens but no need to get stuck here. just
# finish the shop"): a planned listing missing is left out and the store opens; a wrong price still stops it
import packet_shop as _ps
_sl = _ps.store_list
_L2 = [{"name": "A", "item_id": 1, "count": 1, "price": 100}, {"name": "B", "item_id": 2, "count": 1, "price": 200}]
_vchecks = []
for _got in ([(1, 1, 100), (2, 1, 200)], [(1, 1, 100)], [(1, 1, 100), (2, 1, 199)]):
    _ps.store_list = lambda since, g=_got: g
    _ok, _pr = store.verify_listings(None, _L2, since=0)
    _vchecks.append((_ok, len(_pr)))
_ps.store_list = _sl
checks.append(("the list check: all there ok; B missing ok (left out, named); B at another price not ok",
               _vchecks, [(True, 0), (True, 1), (False, 1)]))

# No listing discount any more (owner, 2026-11-16; was 5% for NX and scrolls below fair x the location factor)
import store as _st  # noqa: E402
_loc = _st.store_location
_st.store_location = lambda: None   # (fair x 0.94 when not known)
_ok = [(_st.sell_price(100_000, kind="NX"), 99_999), (_st.sell_price(50_000, item_id=2040506), 49_999),
       (_st.sell_price(50_000, item_id=1057098), 49_999), (_st.sell_price(50_000), 49_999)]
_st.store_location = _loc
checks.append(("listing price: NX, scrolls and unknown kinds alike at fair, rounded down",
               [a for a, _ in _ok], [b for _, b in _ok]))

# The feed's LP factors never change the list price (owner, 2026-10-17: the saved rule only; was tests/test_factors_rule.py)
_lf = _st._live_factors
_st._live_factors = lambda: {"anchors": {"scroll": {"fair": [1, 1e9], "r": [0.5, 0.5], "b": [0.1, 0.1]},
                                         "nx": {"fair": [1, 1e9], "r": [0.5, 0.5], "b": [0.1, 0.1]}}}
_with = _st.sell_price(100_000, kind="scroll")
_st._live_factors = _lf
checks.append(("the feed's factors don't change the list price", _with, _st.sell_price(100_000, kind="scroll")))

# The NX first while the Deco tab holds N items or more (config.local.json "nx_first_while_deco"; owner, 2026-12-08,
# Illusionists: "until the decorations tab inventory is lower than 15, you will list all nx items first", "and you list
# nx by cheapest first")
_cfg_was, _slots_was, _tiers_was, _end_was = store._local_cfg, store.SLOTS, store.KIND_TIERS, store._end_nx_first
_ended = []
store._end_nx_first = lambda held, at: _ended.append((held, at))   # (never this checkout's real config)
store.SLOTS, store.KIND_TIERS = 18, False
store._local_cfg = lambda: {"nx_first_while_deco": 15}
_nxf = {"deco": _nx(20), "use": _two["use"]}   # (20 NX at 20k-20.019k; 25 scrolls at 5k fill Use nearly full)
_c, _n = store.plan({"deco": _nx(20), "use": _two["use"][:5]}, _fs, [])
checks.append(("nx first: Deco holds 20 (15+): the NX ahead of everything (the fullest tab first gone, 2026-12-09), 18 NX, "
               "the cheapest by fair, and the plan says why",
               (sorted(e["name"] for e in _c), any("the NX get the slots first" in n for n in _n)),
               (sorted(f"NX {k}" for k in range(18)), True)))
_c, _ = store.plan({"deco": _nx(14), "use": _two["use"]}, _fs, [])
checks.append(("nx first: Deco holds 14 (under 15): back to the usual order, 18 scrolls (Use nearly full), no NX; "
               "and the one-off ended for good (owner: \"just a one off logic for illusionist account\")",
               (sorted({e["tab"] for e in _c}), list(_ended)), (["use"], [(14, 15)])))
_ended.clear()
_c, _ = store.plan({"use": _two["use"]}, _fs, [])
checks.append(("nx first: the Deco tab not read: the usual order, the one-off kept", list(_ended), []))
_c, _ = store.plan({"deco": _nx(15), "use": _two["use"][:3]}, _fs, [])
checks.append(("nx first: Deco holds exactly 15: NX first after the fullest tab (3 scrolls, then 15 NX)",
               sorted(e["tab"] for e in _c).count("deco"), 15))
store._local_cfg = lambda: {}
_c, _ = store.plan(_nxf, _fs, [])
checks.append(("nx first: no setting (every other account): the usual order, no NX", sorted({e["tab"] for e in _c}), ["use"]))
store._local_cfg, store.SLOTS, store.KIND_TIERS, store._end_nx_first = _cfg_was, _slots_was, _tiers_was, _end_was
# (the ending itself: the key out of a config, every other setting kept)
import sync_client as _sc
_tmpcfg = os.path.join(tempfile.mkdtemp(), "config.local.json")
with open(_tmpcfg, "w") as _f:
    json.dump({"store_slots": 18, "nx_first_while_deco": 15, "npc_only": ["x"]}, _f)
_cfg_path, _sc.CONFIG = _sc.CONFIG, _tmpcfg
store._end_nx_first(14, 15)
_sc.CONFIG = _cfg_path
checks.append(("nx first ended: the key out of the config, the rest kept", json.load(open(_tmpcfg)),
               {"store_slots": 18, "npc_only": ["x"]}))

# The slots by kind on a small store (was tests/test_store_scrolls_equip_first.py; owner, 2026-12-05/06: "make them sell
# scrolls and equipments only if that can fill out the shop", then "in general that is the item listing priority"):
# equipment and stars, then the stat scrolls, then Etc, then NX, each the cheapest first
def _kind_slots():
    out = []
    saved = (store.SLOTS, store.traded_names, store.equip_fair, store.nx_waiting, store._local_cfg)
    store._local_cfg = lambda: {}   # (this checkout's config.local.json not read)
    SCROLL, SCROLL2, HAT, ETC, STAR, NX_BIG, NX_CHEAP = 2040001, 2040005, 1002000, 4000048, 2070006, 1702000, 1702001
    store.traded_names = lambda: {"Scroll A": SCROLL, "Scroll B": SCROLL2, "Mushmom Spore": ETC, "Subi Throwing-Stars": STAR}
    store.equip_fair = lambda item_id, copy, *_: {"hat": 50_000.0}.get((copy or {}).get("is"))
    store.nx_waiting = lambda now=None: None   # (no NX wait: this PC's logs/nx_list_wait.json not read)
    inv = {"use": [{"slot": 0, "name": "Scroll A", "count": 1, "why": "ok"},                      # ~20k back
                   {"slot": 1, "name": "Scroll B", "count": 1, "why": "ok"},                      # ~10k back
                   {"slot": 2, "name": "Subi Throwing-Stars", "count": 1, "item_id": STAR, "why": "ok"}],   # ~30k back
           "equip": [{"slot": 0, "name": "Red Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": {"is": "hat"}}],   # ~47k
           "etc": [{"slot": 0, "name": "Mushmom Spore", "count": 1, "why": "ok"}],               # ~390k back
           "cash": [{"slot": 0, "name": "Big NX", "count": 1, "item_id": NX_BIG, "why": "ok"}]}  # ~290k back
    fairs = {SCROLL: 21_000, SCROLL2: 10_500, STAR: 31_000, HAT: 5, ETC: 400_000, NX_BIG: 300_000}
    fd = {i: {"item_id": i, "fair": f} for i, f in fairs.items()}
    try:
        store.SLOTS = 4
        chosen, notes = store.plan(inv, fd, [])
        out.append(("kinds, 4 slots: the scrolls, the hat and the stars fill it; the Spore and the NX left out",
                    sorted(e["name"] for e in chosen), sorted(["Scroll A", "Scroll B", "Red Hat", "Subi Throwing-Stars"])))
        out.append(("... each left out says why", sorted(n for n in notes if "the cheapest first" in n),
                    ["Big NX: not in the 4 slots (by kind: equipment and stars, Use, Etc, NX; the cheapest first)",
                     "Mushmom Spore: not in the 4 slots (by kind: equipment and stars, Use, Etc, NX; the cheapest first)"]))
        store.SLOTS = 5
        chosen, _ = store.plan(inv, fd, [])
        out.append(("kinds, 5 slots: the slot the 4 leave goes to the Etc item (the Spore), not the NX",
                    sorted(e["name"] for e in chosen),
                    sorted(["Scroll A", "Scroll B", "Red Hat", "Subi Throwing-Stars", "Mushmom Spore"])))
        fd[ETC] = {"item_id": ETC, "fair": 100_000}   # (the Spore now brings back less than the NX)
        chosen, _ = store.plan(inv, fd, [])
        out.append(("kinds, 5 slots, the Spore under the NX: the Etc item still before the NX (owner, 2026-12-06: \"then etc "
                    "and only then nx\")", sorted(e["name"] for e in chosen),
                    sorted(["Scroll A", "Scroll B", "Red Hat", "Subi Throwing-Stars", "Mushmom Spore"])))
        fd[ETC] = {"item_id": ETC, "fair": fairs[ETC]}
        store.SLOTS = 3
        chosen, _ = store.plan(inv, fd, [])
        out.append(("kinds, 3 slots: equipment and stars first, then the scrolls (owner, 2026-12-09 22:20: \"its now always "
                    "equipment first\"): the hat, the stars and the cheaper scroll",
                    sorted(e["name"] for e in chosen), sorted(["Red Hat", "Subi Throwing-Stars", "Scroll B"])))
        out.append(("scroll_or_gear: a stat scroll, a piece, a star set yes; an Etc item, an NX piece no",
                    [store.scroll_or_gear({"kind": k, "item_id": i}) for k, i in
                     (("scroll", SCROLL), ("equip", HAT), ("NX", STAR), ("scroll", ETC), ("NX", NX_BIG))],
                    [True, True, True, False, False]))
        out.append(("... and anything in the Use or Equip tab (owner, 2026-12-06: \"equips and use tab\"): a Black Sack in the "
                    "Use tab yes, the same id in the Etc tab no",
                    [store.scroll_or_gear({"kind": "scroll", "item_id": 2100010, "tab": t}) for t in ("use", "etc")],
                    [True, False]))
        inv["cash"].append({"slot": 1, "name": "Cheap NX", "count": 1, "item_id": NX_CHEAP, "why": "ok"})
        fd[NX_CHEAP] = {"item_id": NX_CHEAP, "fair": 80_000}
        store.SLOTS = 6
        chosen, _ = store.plan(inv, fd, [])
        out.append(("NX: the cheapest by fair takes the one slot left (owner, 2026-12-06: \"choosing the cheapest items in "
                    "terms of fair\")", [e["name"] for e in chosen if e["tab"] == "cash"], ["Cheap NX"]))
        store.SLOTS = 7
        chosen, _ = store.plan(inv, fd, [])
        out.append(("... and the store still shows the dearest NX first", [e["name"] for e in chosen if e["tab"] == "cash"],
                    ["Big NX", "Cheap NX"]))
    finally:
        store.SLOTS, store.traded_names, store.equip_fair, store.nx_waiting, store._local_cfg = saved
    return out


checks += _kind_slots()


# The store's list checked on the screen (verify_listings without the game server's list; was tests/test_store_star_sets.py):
# a set of throwing stars or bullets is listed one a set, but its row shows the stars in it (2026-12-09 13:28, Brahma after
# the patch: three sets read as "not planned", the store left unopened). A set matches on its name and price
def _star_sets():
    plan_ = [{"name": "Steely Throwing Knives", "item_id": 2070007, "price": 17_699_999, "count": 1},
             {"name": "Wooden Top", "item_id": 2070001, "price": 250_999, "count": 1},
             {"name": "Mokbi Throwing Stars", "item_id": 2070003, "price": 218_999, "count": 1},
             {"name": "Earring LUK Scroll: Lesser", "item_id": 2040303, "price": 38_199, "count": 4}]
    shown = [{"item_name": "Steely Throwing Knives", "price": 17_699_999, "quantity": 1000},
             {"item_name": "Wooden Top", "price": 250_999, "quantity": 800},
             {"item_name": "Mokbi Throwing Stars", "price": 218_999, "quantity": 700},
             {"item_name": "Earring LUK Scroll: Lesser", "price": 38_199, "quantity": 4}]
    saved = store.store_all_rows

    def check(rows):
        store.store_all_rows = lambda hwnd: (rows, (0, 0))
        return store.verify_listings(None, plan_)
    try:
        return [
            ("screen check, Brahma's store after the patch: the three sets show their stars, all as planned", check(shown),
             (True, [])),
            ("... a set at another price: not ok", check([dict(shown[0], price=1)] + shown[1:])[0], False),
            ("... a scroll at another count: not ok, as before", check(shown[:3] + [dict(shown[3], quantity=3)])[0], False),
            ("... a set not planned (another set): not ok",
             check(shown + [{"item_name": "Ilbi Throwing-Stars", "price": 5_000_000, "quantity": 500}])[0], False),
            ("_a_set: stars and bullets only", [store._a_set(i) for i in (2070007, 2330000, 2040303, 1302000, None)],
             [True, True, False, False, False])]
    finally:
        store.store_all_rows = saved


checks += _star_sets()

# ---- a slot the game refused for good goes to the plan's next (owner, 2026-12-13: "why did brahma's last shop only list
#      17 items and not 18. fix that": its Sky Blue Laced Cap, "This item is unavailable to trade with others.")
_sp = []
_ch, _ = store.plan(_two, _fs, [], spares=_sp)
checks.append(("the plan's spares: what didn't make the 18 slots, in the slots' order (the 7 other scrolls, then the 20 NX)",
               ([e["tab"] for e in _sp[:7]], [e["tab"] for e in _sp[7:]].count("deco"), len(_sp),
                {e["name"] for e in _sp} & {e["name"] for e in _ch}), (["use"] * 7, 20, 27, set())))
_todo, _next = list(_ch[5:]), _sp[0]
_new = store.top_up(_todo, _sp, 18 - 4 - len(_todo))   # (4 added, the 5th refused for good, 13 still to list)
checks.append(("... one refused for good: the next scroll takes its slot, at its place in the store's list, off the spares",
               ([e["name"] for e in _new], len(_todo), [store.store_order(e) for e in _todo] == sorted(store.store_order(e) for e in _todo),
                _next in _sp, len(_sp)), ([_next["name"]], 14, True, False, 26)))
checks.append(("... no slot free: nothing added", (store.top_up(list(_ch), list(_sp), 0)), []))
_sp2 = []
store.plan(_two, _fs, [], spares=_sp2)
_first, _second = _sp2[0], _sp2[1]
checks.append(("... the refused item's other copy never takes the slot (the next one does)",
               [e["name"] for e in store.top_up(list(_ch[1:]), list(_sp2), 1, {_first["item_id"]})], [_second["name"]]))
_nxs = [e for e in _sp2 if e["tab"] == "deco"]
checks.append(("... during the first-NX-charge wait no NX takes it", store.top_up(list(_ch[1:]), list(_nxs), 1, no_nx=True), []))
_t = list(_ch[1:])
store.top_up(_t, list(_nxs), 1)
checks.append(("... an NX piece goes ahead of the scrolls in the store's list", (_t[0]["tab"], len(_t)), ("deco", 18)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
