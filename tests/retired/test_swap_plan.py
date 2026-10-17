"""The swap plan (central_server.swap_plan / money_step, owner 2026-10-16: AMWF holds the 18 most valuable items of
both accounts' stock, fair x units; Thrifty the next 18; outside the 36 nothing moves, except a scroll split between the
two, all to Thrifty; held items never move). Offline: a temp server folder, a feed file, no game."""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="swap_plan_")
os.environ["MARKET_ROOT"] = TMP
import central_server as cs  # noqa: E402
cs.SWAP_NX = True   # (NX among the shop's items, owner 2026-10-16; the day of scrolls only and the hold list:
                    #  checked at the end)

checks = []


def check(name, got, want):
    checks.append((name, got, want))


FEED = [{"item_id": 1, "name": "Scroll A", "kind": "stackable", "fair": 10_000},
        {"item_id": 2, "name": "Scroll B", "kind": "stackable", "fair": 1_000},
        {"item_id": 3, "name": "NX Hat", "kind": "NX piece", "fair": 50_000},
        {"item_id": 4, "name": "Cheap Scroll", "kind": "stackable", "fair": 10}]


def row(where, slot, iid, name, units):
    return {"where": where, "slot": slot, "item_id": iid, "name": name, "units": units}


# A stackable item held by both sides is one candidate (fair x both sides' units); pieces one each
shop = [row("use", 0, 1, "Scroll A", 2), row("use", 1, 4, "Cheap Scroll", 50), row("use", 2, None, "???", 1),
        row("store", None, 2, "Scroll B", 9)]
giver = [row("use", 0, 1, "Scroll A", 3), row("use", 1, 2, "Scroll B", 5), row("deco", 0, 3, "NX Hat", 1),
         row("deco", 1, 3, "NX Hat", 1)]
names = lambda rs: sorted(r["name"] for r in rs)
p = cs.swap_plan(shop, giver, FEED, "Thrifty", slots=3)
check("Thrifty the shop: its store is the 2nd 3 (one hat, the cheap scroll); AMWF keeps the 1st 3 (a hat, Scroll A, "
      "Scroll B)", [(l["name"], l["units"], l["value"]) for l in p["listings"]],
      [("NX Hat", 1, 50000), ("Cheap Scroll", 50, 500)])
check("... Thrifty gives its Scroll A rows (AMWF's tier), AMWF gives its 2nd hat; the unpriced item stays",
      (names(p["receiver_gives"]), [(r["name"], r["slot"]) for r in p["giver_gives"]]), (["Scroll A"], [("NX Hat", 1)]))
p = cs.swap_plan(shop, giver, FEED, "AMWF", slots=3)
check("AMWF the shop (same stocks): its store is the 1st 3", [(l["name"], l["units"], l["value"]) for l in p["listings"]],
      [("Scroll A", 5, 50000), ("NX Hat", 1, 50000), ("Scroll B", 5, 5000)])
check("... the other gives Scroll A, a hat and Scroll B; AMWF gives the cheap scroll (Thrifty's tier)",
      (names(p["giver_gives"]), names(p["receiver_gives"])), (["NX Hat", "Scroll A", "Scroll B"], ["Cheap Scroll"]))
p = cs.swap_plan(shop, giver, FEED, "Thrifty")
check("18 a tier: AMWF's tier is all 4 priced (one hat), Thrifty's the 2nd hat; the unpriced item never moves",
      (len(p["listings"]), names(p["receiver_gives"]), names(p["giver_gives"])),
      (1, ["Cheap Scroll", "Scroll A"], ["NX Hat"]))
check("a copy on each side: each account's own copy is its tier's, nothing moves",
      cs.swap_plan([row("deco", 0, 3, "NX Hat", 1)], [row("deco", 0, 3, "NX Hat", 1)], FEED, "Thrifty", slots=1),
      {"receiver_gives": [], "giver_gives": [], "trade": False,
       "listings": [{"item_id": 3, "name": "NX Hat", "units": 1, "value": 50000}]})
many = FEED + [{"item_id": 100 + i, "name": f"NX {i}", "kind": "NX piece", "fair": 1_000 + i} for i in range(25)]
hats = [row("deco", i, 100 + i, f"NX {i}", 1) for i in range(25)]
p = cs.swap_plan([], hats, many, "Thrifty")
check("25 different NX items, all AMWF's: AMWF keeps the top 18 (SWAP_KEEP), Thrifty gets and lists the other 7",
      (cs.SWAP_KEEP, cs.STORE_SLOTS, len(p["listings"]), len(p["giver_gives"])), (18, 18, 7, 7))
p = cs.swap_plan([], [row("deco", i, 3, "NX Hat", 1) for i in range(25)], FEED, "Thrifty")
check("25 of the same NX hat, AMWF's: one in each tier (one per store), Thrifty gets 1; 23 stay with AMWF",
      (len(p["listings"]), len(p["giver_gives"])), (1, 1))
# Outside the 36: nothing moves, except a scroll split between the two (all of it to Thrifty)
FEED2 = FEED + [{"item_id": 5, "name": "Scroll C", "kind": "stackable", "fair": 100}]
t_stock = [row("use", 0, 5, "Scroll C", 3), row("use", 1, 2, "Scroll B", 1)]
a_stock = [row("use", 0, 1, "Scroll A", 1), row("use", 1, 5, "Scroll C", 4), row("deco", 0, 3, "NX Hat", 1)]
p = cs.swap_plan(t_stock, a_stock, FEED2, "Thrifty", slots=1)
check("1 a tier, Thrifty the shop: AMWF gives Scroll A (Thrifty's tier) and its Scroll C (split, outside); Thrifty's "
      "Scroll B (outside, not split) stays", (names(p["giver_gives"]), names(p["receiver_gives"])),
      (["Scroll A", "Scroll C"], []))
p = cs.swap_plan(a_stock, t_stock, FEED2, "AMWF", slots=1)
check("... AMWF the shop: the same items move, from AMWF's side", (names(p["receiver_gives"]), names(p["giver_gives"])),
      (["Scroll A", "Scroll C"], []))

# money_step: the plan is added once both sides have posted their stock; no feed -> an error, the old swap
os.makedirs(os.path.join(TMP, "feed_web"), exist_ok=True)
cs.ROOT = TMP
cs.DB = cs.open_db()
cs.MONEY_DB_PATH = os.path.join(TMP, "money.db")
cs.MONEY = cs.open_money_db(cs.DB)
cs.SWAP_COOLDOWN_S = 0
sid = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test"})["swap"]["id"]
sw = cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "at the spot", "info": {"stock": shop}})["swap"]
check("one side's stock only: no plan yet", "plan" in sw["info"], False)
sw = cs.money_step({"swap_id": sid, "account": "AMWF", "step": "at the spot", "info": {"stock": giver}})["swap"]
check("no feed on the server: a plan with an error (the sides use the old swap)", "error" in sw["info"].get("plan", {}), True)
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "test over", "status": "failed"})
with open(os.path.join(TMP, "feed_web", "items.json"), "w", encoding="utf-8") as fh:
    json.dump({"meta": {}, "items": FEED}, fh)
sid = plan_sid = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test 2"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "at the spot", "info": {"stock": giver}})
sw = cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "at the spot", "info": {"stock": shop}})["swap"]
plan = sw["info"].get("plan", {})
check("both stocks in, one store (fill_plan): the shop's 3 scrolls (its parts of split Scroll A and B count) + AMWF's "
      "hat to reach 4", (len(plan.get("listings", [])), names(plan.get("giver_gives", [])), plan.get("trade"),
                         "made_at" in plan), (4, ["NX Hat"], True, True))
sw = cs.money_step({"swap_id": sid, "account": "AMWF", "step": "round 1", "info": {"stock": []}})["swap"]
check("the plan is made once: a later post doesn't change it", sw["info"]["plan"]["made_at"], plan["made_at"])

# fill_plan (owner, 2026-10-16: one or no store: the new shop's 18 of the top 36, traded only as far as it lacks them)
nxf = FEED + [{"item_id": 100 + i, "name": f"NX {i}", "kind": "NX piece", "fair": 1_000 + i} for i in range(30)]
nx_rows = lambda ids, where="deco": [row(where, k, 100 + i, f"NX {i}", 1) for k, i in enumerate(ids)]
p = cs.fill_plan(nx_rows(range(20)), nx_rows(range(20, 25)), nxf)
check("the shop holds 20 of the top 25: no trade; it lists its own best 18",
      (p["trade"], p["giver_gives"], [l["name"] for l in p["listings"]][:2], len(p["listings"])),
      (False, [], ["NX 19", "NX 18"], 18))
p = cs.fill_plan(nx_rows(range(10)), nx_rows(range(10, 25)), nxf)
check("the shop holds 10: the other gives the 8 best of the rest, no more",
      (p["trade"], names(p["giver_gives"])), (True, sorted(f"NX {i}" for i in range(17, 25))))
p = cs.fill_plan(nx_rows(range(17)) + [row("use", 0, 1, "Scroll A", 2)], [row("use", 0, 1, "Scroll A", 3)], nxf)
check("a scroll split between the two counts (owner, OWNER_DECISIONS 20): the shop's 2 of Scroll A make its 18th, "
      "no trade", ([(r["name"], r["units"]) for r in p["giver_gives"]], len(p["listings"]),
                   [(l["name"], l["units"]) for l in p["listings"] if l["name"] == "Scroll A"]), ([], 18, [("Scroll A", 2)]))
p = cs.fill_plan(nx_rows(range(18), "store"), nx_rows(range(18, 30)), nxf)
check("the shop's own store listings count: 18 listed, no trade", (p["trade"], len(p["listings"])), (False, 18))
p = cs.fill_plan(nx_rows([0, 0]) + nx_rows(range(1, 17)), nx_rows(range(17, 25)), nxf)
check("two copies of one NX item count once: 17 of its own, 1 more from the other",
      (p["trade"], names(p["giver_gives"])), (True, ["NX 24"]))
p = cs.fill_plan(nx_rows(range(5)), nx_rows(range(5, 8)), nxf)
check("too few in all (8): the other gives all of its top ones", (p["trade"], len(p["giver_gives"]), len(p["listings"])),
      (True, 3, 8))
# The listing order (owner, 2026-10-16 evening, OWNER_DECISIONS 20; as store.plan): NX under 100k first, then scrolls
# (split ones too); NX at 100k+ only in slots left (a store open: they save a swap); a swap brings NX under 100k first
big = nxf + [{"item_id": 300 + i, "name": f"Big {i}", "kind": "NX piece", "fair": 150_000 + i} for i in range(10)] +     [{"item_id": 400 + i, "name": f"Scroll {i}", "kind": "stackable", "fair": 500 + i} for i in range(10)]
bigs = lambda ids, where="deco": [row(where, k, 300 + i, f"Big {i}", 1) for k, i in enumerate(ids)]
scrolls = lambda ids: [row("use", k, 400 + i, f"Scroll {i}", 1) for k, i in enumerate(ids)]
p = cs.fill_plan(scrolls(range(3)) + nx_rows(range(15)), bigs(range(5)), big)
check("NX under 100k first in the store's 18, then the scrolls; 3 scrolls + 15 NX under 100k: no trade",
      (p["trade"], [l["name"] for l in p["listings"]][:2], [l["name"] for l in p["listings"]][-3:], len(p["listings"])),
      (False, ["NX 14", "NX 13"], ["Scroll 2", "Scroll 1", "Scroll 0"], 18))
p = cs.fill_plan(nx_rows(range(10)) + bigs(range(8), "store"), scrolls(range(5)), big)
check("a store open: its 8 NX at 100k+ make up the 18: no trade (a swap saved), the big ones listed last",
      (p["trade"], [l["name"] for l in p["listings"]][-1], len(p["listings"])), (False, "Big 0", 18))
p = cs.fill_plan(nx_rows(range(10)) + bigs(range(8)), scrolls(range(5)) + nx_rows(range(20, 25)), big)
check("no store open: the NX at 100k+ don't count; the other gives its 5 NX under 100k first, then its 3 best scrolls",
      (p["trade"], names(p["giver_gives"])), (True, sorted([f"NX {i}" for i in range(20, 25)] + ["Scroll 2", "Scroll 3", "Scroll 4"])))
# The owner's one-off "top scrolls" swap: the most valuable scrolls of both stocks, whole stacks, all to the receiver
p = cs.top_scrolls_plan(shop, giver, FEED, slots=2)
check("top scrolls: Scroll A (both sides, 50k) and Scroll B (5k) to the receiver, the hats stay",
      ([l["name"] for l in p["listings"]], names(p["giver_gives"]), p["trade"]), (["Scroll A", "Scroll B"], ["Scroll A", "Scroll B"], True))
cs.money_step({"swap_id": plan_sid, "account": "AMWF", "step": "test over", "status": "failed"})   # (one swap at a time)
sid = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "top scrolls test", "owner": True, "mode": "top_scrolls"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "stock", "info": {"stock": giver}})
sw = cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "stock", "info": {"stock": shop}})["swap"]
check("a swap made with mode top_scrolls gets that plan (all the scrolls here, no hat)",
      (sw["info"].get("mode"), names(sw["info"]["plan"].get("giver_gives", []))), ("top_scrolls", ["Scroll A", "Scroll B"]))
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "test over", "status": "failed"})

cs.SWAP_NX = False
p = cs.swap_plan(shop, giver, FEED, "Thrifty", slots=3)
check("scrolls only (owner, 2026-10-15): no NX hat moves; the 3 scrolls are AMWF's tier (Thrifty gives its rows)",
      ([l["name"] for l in p["listings"]], names(p["giver_gives"]), names(p["receiver_gives"])),
      ([], [], ["Cheap Scroll", "Scroll A"]))
cs.SWAP_NX = True
cs.HOLD_IDS = cs.HOLD_IDS | {3}   # (as if the NX hat were on the owner's hold list)
p = cs.swap_plan(shop, giver, FEED, "Thrifty", slots=3)
check("the owner's hold list (2026-10-16: never sold): a held NX hat is never listed and never moves",
      (any(l["name"] == "NX Hat" for l in p["listings"]), any(r["name"] == "NX Hat" for r in p["giver_gives"] + p["receiver_gives"])),
      (False, False))
cs.HOLD_IDS = cs.HOLD_IDS | {1}   # (as if Scroll A were held too: scrolls on the hold list, owner 2026-10-16)
p = cs.swap_plan(shop, giver, FEED, "Thrifty", slots=3)
check("a held scroll (stackable), split between the two: never listed and never moved (not even to Thrifty)",
      ("Scroll A" in [l["name"] for l in p["listings"]], any(r["name"] == "Scroll A" for r in p["giver_gives"] + p["receiver_gives"])),
      (False, False))
cs.HOLD_IDS = cs.HOLD_IDS - {1}
import trade_items  # noqa: E402
check("the server's hold list is trade_items.HOLD_IDS", (cs.HOLD_IDS - {3}), set(trade_items.HOLD_IDS))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
