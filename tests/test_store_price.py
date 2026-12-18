"""What our store lists at: the blend, then a cut at each set-up after another half hour in the store (owner, 2026-12-15:
"have it fully replace all other listing price logic in terms of price adjustments. you just list at blended fair. and then
use this to cut every 30min"; "dont force a store reopen"; OWNER_DECISIONS 227): pricing.store_fair, store_floor,
list_price, cuts_due, could_list_at; the clocks (store.listed_spans, time_stood, opening_rows, copy_openings;
store_policy.held_since, last_sales); store.plan's prices; the set-up's record (note_list_rule, set_ups) and a store row
told by it (item_id_of_row). Offline: the store's spans, its record, the stock and the equipment table faked.

    python tests/test_store_price.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer_report  # noqa: E402
import price_drops  # noqa: E402
import pricing as P  # noqa: E402
import storage  # noqa: E402
import store  # noqa: E402
import store_policy  # noqa: E402

M, H, T0 = 60, 3600, int(time.time()) - 3 * 86400   # (three days ago: inside the logs' 14 days)
TMP = tempfile.mkdtemp()
store.STORE_LOCATION = os.path.join(TMP, "store_location.json")
store.LIST_RULE_LOG = os.path.join(TMP, "logs", "list_rule.jsonl")
store_policy.STORE_SALES = os.path.join(TMP, "store_sales.jsonl")
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()   # noqa: E731
checks = []

# ---- the rule
checks.append(("a cut: 10% x 500k / (fair + 500k): 8.3% at 100,000, 5% at 500,000, 3.3% at 1M, 0.9% at 5M (500k since "
               "2026-12-18, OWNER_DECISIONS 293)",
               [round(100 * P.list_cut(f), 2) for f in (100_000, 500_000, 1_000_000, 5_000_000)], [8.33, 5.0, 3.33, 0.91]))
checks.append(("the price after 0 to 3 cuts of 500,000: 5% off the price each",
               [round(P.list_price(500_000, n)) for n in range(4)], [500_000, 475_000, 451_250, 428_687]))
checks.append(("no end to the cuts (233: no 70% floor) but an NX piece's floor; a floor over the blend: the blend; no fair: nothing",
               (round(P.list_price(500_000, 99)), P.list_price(500_000, 99, 400_000), P.list_price(500_000, 3, 600_000), P.list_price(None, 2)),
               (3116, 400_000, 500_000, None)))
checks.append(("cuts_due: none under 30 minutes in the store, one at 30; a relist every 20 minutes cuts at every other one; "
               "a night in one opening is one cut",
               [P.cuts_due(x) for x in ([0], [0, 29 / 60], [0, 0.5], [0, 1 / 3, 2 / 3, 1, 4 / 3], [0, 0.5, 1, 1.5], [0, 8])],
               [0, 0, 1, 2, 3, 1]))
nx = {"group": "NX", "fair": 90_000, "blend": 73_000, "floor": 90_000}
checks.append(("store_fair: the blend, over or under the buy side's fair; NX lifted by its floor: that; a row without a blend: fair",
               [P.store_fair(r) for r in ({"fair": 100_000, "blend": 120_000}, {"fair": 100_000, "list_fair": 95_000, "blend": 120_000},
                                          nx, {"fair": 100_000}, {})], [120_000, 120_000, 90_000, 100_000, None]))
checks.append(("store_floor: NX's palette floor; a row from before the feed sent it: its fair (no cut); no floor in force: none; "
               "another kind: none",
               [P.store_floor(r) for r in (nx, {"group": "NX", "fair": 80_000}, {"group": "NX", "fair": 80_000, "floor": None},
                                           {"group": "Scroll", "fair": 80_000, "floor": 5})], [90_000, 80_000, None, None]))
checks.append(("could_list_at: the price at any number of cuts, nothing between, nothing over the blend, far down too; a dear one's small cuts; NX's floor and nothing under it",
               [P.could_list_at(500_000, p) for p in (499_999, 474_999, 480_999, 450_999, 349_999, P.store_price(P.list_price(500_000, 60)),
                                                      494_999, 529_999)]
               + [all(P.could_list_at(80_000_000, P.store_price(P.list_price(80_000_000, n))) for n in (0, 1, 7, 40, 400))]
               + [P.could_list_at(90_000, p, 73_000) for p in (72_999, 71_999)],
               [True, True, False, True, False, True, False, False, True, True, False]))

# ---- the clocks
buyer_report.listed_spans = lambda: ([[1, "A", 0, 4 * H], [1, "A", 5 * H, 8 * H], [2, "B", 0, 10 * H], [3, "C", 0, None]], 0)
spans = store.listed_spans()
checks.append(("the spans by item, each (from, to); one with no end left out", spans, {1: [(0, 4 * H), (5 * H, 8 * H)], 2: [(0, 10 * H)]}))
checks.append(("time_stood: the hours stood at each opening, and now; only since the clock's start; never listed: 0",
               (store.time_stood(spans[1], None, {0, 5 * H}), store.time_stood(spans[1], 3 * H, {0, 5 * H}),
                store.time_stood(spans[2], 11 * H, {0}), store.time_stood((), None, set())),
               ([0.0, 4.0, 7.0], [0.0, 1.0, 4.0], [0.0], [0.0])))
checks.append(("... an opening that didn't go by the timed cuts adds its time and no set-up of its own",
               (store.time_stood(spans[1], None, {5 * H}), store.time_stood(spans[1], None, set())), ([4.0, 7.0], [7.0])))
buyer_report.listed_spans = lambda: 1 / 0
checks.append(("logs unreadable: no spans", store.listed_spans(), {}))

B = lambda iid, units, t, **k: {"outcome": "bought", "item_id": iid, "units": units, "cost": units * 1000, "at": iso(T0 + t * M), **k}   # noqa: E731
lots = [B(9, 10, 0), B(9, 5, 60), dict(B(9, 50, 70), outcome="sold before the click")]
since = lambda n: {k: (v - T0) / M for k, v in store_policy.held_since({9: n}, lots).items()}   # noqa: E731
checks.append(("held_since: bought 10 at 0 min and 5 at 60: all 15 held: 0 (more bought doesn't start it again); 6 held "
               "(the oldest sold first): 0; 5 or fewer: the second buy's 60; 16 held, or none bought: not known",
               [since(n) for n in (15, 6, 5, 1, 16)] + [store_policy.held_since({7: 1}, lots)],
               [{9: 0}, {9: 0}, {9: 60}, {9: 60}, {}, {}]))
checks.append(("lot_costs on the same lots, as before", store_policy.lot_costs(
    {9: 12, 8: 1}, [dict(B(9, 10, 0), cost=10_000), dict(B(9, 5, 60), cost=20_000)]), {9: (5 * 4000 + 7 * 1000) / 12}))


def sales(*rows):
    with open(store_policy.STORE_SALES, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps({"item_id": i, "at": iso(T0 + t * M)}) + "\n" for i, t in rows) + "junk\n{}\n")


sales((9, 10), (9, 5), (8, 1))
checks.append(("last_sales: each item's latest; lines that don't read left out; no log: none",
               ({k: (v - T0) / M for k, v in store_policy.last_sales().items()},
                (os.remove(store_policy.STORE_SALES), store_policy.last_sales())[1]), ({9: 10, 8: 1}, {})))

# ---- the plan
SCROLL, NXP, HAT = 2040804, 1002999, 1002000
feed = {SCROLL: {"item_id": SCROLL, "name": "S", "fair": 100_000, "list_fair": 95_000, "blend": 500_000, "group": "Scroll", "kind": "stackable"},
        NXP: {"item_id": NXP, "name": "N", "fair": 100_000, "blend": 100_000, "floor": 90_000, "group": "NX", "kind": "NX piece"}}
stored, opened = [], []
store.equip_fair = lambda iid, copy, ours=(): 500_000
store._copy_key = lambda copy: (copy or {}).get("ck")
store.traded_names, price_drops.active, storage.record_items = (lambda: {}), (lambda *a, **k: []), (lambda: stored)
USE = {"use": [{"slot": 0, "name": "S", "count": 10, "item_id": SCROLL, "why": "ok"}]}
DECO = {"deco": [{"slot": 0, "name": "N", "count": 1, "item_id": NXP, "why": "ok"}]}


def record(*ups):
    """The store's record: (minute, its rows [{...}])."""
    os.makedirs(os.path.dirname(store.LIST_RULE_LOG), exist_ok=True)
    with open(store.LIST_RULE_LOG, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps({"at": T0 + t * M, "rows": rows}) + "\n" for t, rows in ups))


def plan(openings, buys, inv=USE, fd=feed, ruled=True):
    """{name: (price, cuts, hours stood)} after these openings [(from, to)] (minutes after T0) of every item; ruled: the
    record has each opening's set-up, a minute before it, listing the scroll and the NX piece by the timed cuts (False:
    the record as it is)."""
    if ruled:
        record(*((a - 1, [{"item_id": i, "cuts": 0} for i in (SCROLL, NXP)]) for a, _ in openings))
    buyer_report.listed_spans = lambda: ([[i, "x", T0 + a * M, T0 + b * M] for a, b in openings for i in (SCROLL, NXP, HAT)], 0)
    return {e["name"]: (e["price"], e["rule"]["cuts"], e["listed_h"]) for e in store.plan(inv, fd, buys)[0]}


old = [B(SCROLL, 10, 0)]
half = lambda n: [(40 * k, 40 * k + 30) for k in range(n)]   # (n openings of 30 minutes, 10 apart)   # noqa: E731
checks.append(("never listed: the blend, whatever the buy side's fair (100,000) or list fair (95,000) is", plan([], old), {"S": (499_999, 0, 0.0)}))
checks.append(("29 minutes in the store: still the blend; 30: one cut; 8 hours in one opening: one cut",
               [plan([(0, m)], old)["S"] for m in (29, 30, 480)], [(499_999, 0, 0.48), (474_999, 1, 0.5), (474_999, 1, 8.0)]))
checks.append(("openings of 30 minutes: a cut at each set-up after one: 475,000, 451,250, 428,687, rounded down; then on, no 70% floor",
               [plan(half(n), old)["S"][:2] for n in (1, 2, 3, 40)], [(474_999, 1), (450_999, 2), (427_999, 3), (P.store_price(P.list_price(500_000, 40)), 40)]))
# (owner, 2026-12-15: "say you listed for 1.2 hours, then relist, you can't just cut double the cut amount as you haven't
#  even given it a chance at one cut ... once it hits the next cut, you don't keep adding on to it until you reslist it at
#  that cut")
checks.append(("1.2 hours, then a relist: one cut, not two; 25 more minutes: the same price (the timer from 0 at that relist, "
               "nothing carried over); 5 more: the second cut",
               [plan(o, old)["S"][:2] for o in ([(0, 72)], [(0, 72), (80, 105)], [(0, 72), (80, 105), (110, 115)])],
               [(474_999, 1), (474_999, 1), (450_999, 2)]))
record(*((40 * k - 1, [{"item_id": SCROLL, "key": str(SCROLL), "price": 450_000}]) for k in range(10)))
_before = plan(half(10), old, ruled=False)["S"]
record(*((40 * k - 1, [{"item_id": SCROLL, **({"cuts": 1} if k == 10 else {})}]) for k in range(11)))
checks.append(("ten openings from before the rule (rows without \"cuts\"): the first relist by it takes one cut, not ten; the "
               "next one the second", (_before, plan(half(11), old, ruled=False)["S"]), ((474_999, 1, 5.0), (450_999, 2, 5.5))))
checks.append(("the time between stores isn't counted", plan([(0, 20), (300, 305)], old), {"S": (499_999, 0, 0.42)}))
checks.append(("more of it bought: the clock runs on; only the new ones held: it starts at their buy",
               (plan(half(2), [B(SCROLL, 10, 0), B(SCROLL, 4, 60)])["S"], plan(half(2), [B(SCROLL, 10, 0), B(SCROLL, 10, 60)])["S"]),
               ((450_999, 2, 1.0), (499_999, 0, 0.17))))
stored[:] = [{"item_id": SCROLL, "units": 5}]
checks.append(("... but older ones in storage: the clock runs on from theirs", plan(half(2), [B(SCROLL, 10, 0), B(SCROLL, 10, 60)])["S"],
               (450_999, 2, 1.0)))
stored[:] = []
checks.append(("held from before the buy log: all its hours in our store count", plan(half(2), [])["S"], (450_999, 2, 1.0)))
sales((SCROLL, 35), (NXP, 5000))
checks.append(("one of it sold at minute 35: the clock starts again there, at the blend, then cut again",
               (plan(half(1), old)["S"], plan(half(2), old)["S"]), ((499_999, 0, 0.0), (474_999, 1, 0.5))))
os.remove(store_policy.STORE_SALES)
checks.append(("NX: cut like any other (8.3% at 100,000), never under its palette floor (90,000)",
               [plan(half(n), [], DECO)["N"][:2] for n in (0, 1, 2, 3, 9)], [(99_999, 0), (91_599, 1), (89_999, 2), (89_999, 3), (89_999, 9)]))
fo = {NXP: {k: v for k, v in feed[NXP].items() if k not in ("floor", "blend")}, SCROLL: {"item_id": SCROLL, "fair": 500_000, "group": "Scroll"}}
checks.append(("an older server's feed (no blend, no floor): from its fair; NX, its floor not known, not cut",
               (plan(half(1), old, USE, fo)["S"][0], plan(half(1), [], DECO, fo)["N"][0]), (474_999, 99_999)))
price_drops.active = lambda *a, **k: [{"id": 2, "kind": "use", "pct": 10}]
checks.append(("a percent drop by hand: that far under the blend, or the timed price if lower",
               (plan(half(1), old)["S"][0], plan(half(8), old)["S"][0]), (449_999, 330_999)))
price_drops.active = lambda *a, **k: []

# ---- equipment: each copy its own clock: from its own buy, over the openings it was listed in
A_, B_, C_ = "aaaaaaaaaa000000", "bbbbbbbbbb000000", "cccccccccc000000"
hats = {"equip": [{"slot": k, "name": f"Hat {s[0]}", "count": 1, "item_id": HAT, "why": "ok", "copy": {"serial": s, "ck": ck}}
                  for k, (s, ck) in enumerate(((A_, "x"), (B_, "x"), (C_, "y")))]}
hb = [B(HAT, 1, 0, serial=A_), B(HAT, 1, 45, serial=B_)]
checks.append(("no record of the copies in the set-ups: each copy's time from its own buy (minutes 0 and 45), the one with no "
               "buy of its own from the item's latest; one cut at most",
               plan(half(3), hb, hats), {"Hat a": (474_999, 1, 1.5), "Hat b": (474_999, 1, 0.92), "Hat c": (474_999, 1, 0.92)}))


sr_ = lambda s, ck="x": {"item_id": HAT, "serial": s, "key": f"{HAT}|{ck}", "price": 499_999, "cuts": 0}   # noqa: E731
old_ = lambda ck: {"item_id": HAT, "key": f"{HAT}|{ck}", "price": 499_999}   # noqa: E731
every = [B(HAT, 1, 0, serial=s) for s in (A_, B_, C_)]
record((-2, [sr_(A_)]), (38, [sr_(A_), sr_(B_)]), (78, [sr_(B_)]))
checks.append(("by the record: a listed in the 1st and 2nd openings, b in the 2nd and 3rd, c in none",
               {k: v[1:] for k, v in plan(half(3), every, hats, ruled=False).items()}, {"Hat a": (2, 1.0), "Hat b": (2, 1.0), "Hat c": (0, 0.0)}))
record((-2, [old_("x")]), (38, [old_("y")]), (78, [{"item_id": SCROLL, "key": str(SCROLL)}]))
checks.append(("rows from before the serial and the cuts were kept: the time by the copy's stats (a and b alike), a set-up that "
               "didn't name the item too; one cut",
               {k: v[1:] for k, v in plan(half(3), every, hats, ruled=False).items()},
               {"Hat a": (1, 1.0), "Hat b": (1, 1.0), "Hat c": (1, 1.0)}))
record((-20, [sr_(C_)]), (38, [sr_(C_)]), (39.5, [sr_(A_)]))
checks.append(("a set-up over 15 minutes before an opening isn't its (the opening counts for every copy); a store filled again: "
               "both set-ups' rows",
               {k: v[1] for k, v in plan(half(2), every, hats, ruled=False).items()}, {"Hat a": 2, "Hat b": 1, "Hat c": 2}))
os.remove(store.LIST_RULE_LOG)

# ---- the set-up's record, read back
buyer_report.listed_spans = lambda: ([], 0)
chosen, _ = store.plan({**USE, **hats}, feed, hb)
store.note_list_rule(chosen, now=time.time())
row = {r["name"]: r for r in store.set_ups()[-1][1]}
checks.append(("the record: the item, the copy's key and serial, the blend, the hours, the cuts, the price, the timer and the price after the next cut",
               (row["S"], {k: row["Hat a"][k] for k in ("key", "serial", "fair", "price")}),
               ({"item_id": SCROLL, "name": "S", "kind": "scroll", "key": str(SCROLL), "serial": None, "count": 10, "fair": 500_000,
                 "at_fair": 499_999, "listed_h": 0.0, "cuts": 0, "step": "the blend", "price": 499_999,
                 "timer_min": 0.0, "next": 474_999},
                {"key": f"{HAT}|x", "serial": A_, "fair": 500_000, "price": 499_999})))
store.note_list_rule([{"no": "row"}])
checks.append(("a row that can't be written: nothing written, no error", len(store.set_ups()), 1))
store.note_list_rule(chosen, now=time.time() - 20 * 86400)
checks.append(("set_ups: in time order, only the last 14 days'", len(store.set_ups()), 1))

# ---- a store row with a cut-short name, told by its price
T1, T2 = 2040901, 2040902
store.traded_name_ids = lambda: {"Long Scroll for One-Handed Sword": {T1}, "Long Scroll for One-Handed Axe": {T2}}
tw = {T1: {"item_id": T1, "fair": 500_000, "group": "Scroll"}, T2: {"item_id": T2, "fair": 480_000, "group": "Scroll"}}
which = lambda p: store.item_id_of_row("Long Scroll for One-H...", p, tw)   # noqa: E731
checks.append(("twins by price: the one whose cuts can give it; one both can have, or neither: not told",
               (which(474_999), which(454_999), which(314_999), which(250_000)), (T1, T2, None, None)))
store.note_list_rule([{"item_id": T2, "name": "t", "kind": "scroll", "count": 1, "fair": 480_000, "price": 479_999}], now=time.time() + 1)
checks.append(("... the last set-up's own price first", which(479_999), T2))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {g!r}, want {want!r})")
print("FAILURES:", bad)
