"""The swap plan (central_server.swap_plan / money_step, owner 2026-10-14: the shop gets the 18 most valuable items of
both accounts' stock, fair x units; everything else it holds goes to the scrape-buyer). Offline: a temp server folder,
a feed file, no game."""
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
p = cs.swap_plan(shop, giver, FEED, slots=3)
check("top 3: Scroll A (5 x 10k), ONE NX hat (one of each NX item per store, owner 2026-10-15), then Scroll B",
      [(l["name"], l["units"], l["value"]) for l in p["listings"]],
      [("Scroll A", 5, 50000), ("NX Hat", 1, 50000), ("Scroll B", 5, 5000)])
check("the giver gives its Scroll A stack, one hat and Scroll B (keeps the other hat)",
      sorted((r["name"], r["slot"]) for r in p["giver_gives"]), [("NX Hat", 0), ("Scroll A", 0), ("Scroll B", 1)])
check("the shop gives what isn't listed: the cheap scroll and the unpriced item (store rows aren't stock to trade)",
      sorted(r["name"] for r in p["receiver_gives"]), ["???", "Cheap Scroll"])
p = cs.swap_plan(shop, giver, FEED, slots=18)
check("room for all: everything priced is listed (one hat), only the unpriced item leaves the shop",
      ([r["name"] for r in p["receiver_gives"]], len(p["listings"])), (["???"], 4))
check("a tie: the shop's own piece first (fewer moves)",
      cs.swap_plan([row("deco", 0, 3, "NX Hat", 1)], [row("deco", 0, 3, "NX Hat", 1)], FEED, slots=1)["giver_gives"], [])
# The shop gets the top 18 (owner, 2026-10-15; 2026-10-14 briefly 20)
many = FEED + [{"item_id": 100 + i, "name": f"NX {i}", "kind": "NX piece", "fair": 1_000 + i} for i in range(25)]
hats = [row("deco", i, 100 + i, f"NX {i}", 1) for i in range(25)]
p = cs.swap_plan([], hats, many)
check("25 different NX items, the default plan: the shop gets the top 18 (SWAP_KEEP, owner 2026-10-15); the giver "
      "keeps 7", (cs.SWAP_KEEP, cs.STORE_SLOTS, len(p["listings"]), len(p["giver_gives"])), (18, 18, 18, 18))
p = cs.swap_plan([], [row("deco", i, 3, "NX Hat", 1) for i in range(25)], FEED)
check("25 of the same NX hat: one listed (owner, 2026-10-15: 'we can only list 1 per shop'), the giver keeps 24",
      (len(p["listings"]), len(p["giver_gives"])), (1, 1))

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
sid = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test 2"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "at the spot", "info": {"stock": giver}})
sw = cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "at the spot", "info": {"stock": shop}})["swap"]
plan = sw["info"].get("plan", {})
check("both stocks in: the plan with the feed's fair (4 listings, one hat; the giver gives 3 of its 4 rows)",
      (len(plan.get("listings", [])), len(plan.get("giver_gives", [])), "made_at" in plan), (4, 3, True))
sw = cs.money_step({"swap_id": sid, "account": "AMWF", "step": "round 1", "info": {"stock": []}})["swap"]
check("the plan is made once: a later post doesn't change it", sw["info"]["plan"]["made_at"], plan["made_at"])

cs.SWAP_NX = False
p = cs.swap_plan(shop, giver, FEED, slots=3)
check("scrolls only (owner, 2026-10-15): no NX hat among the shop's items; the giver keeps its hats",
      ([l["name"] for l in p["listings"]], sorted(r["name"] for r in p["giver_gives"])),
      (["Scroll A", "Scroll B", "Cheap Scroll"], ["Scroll A", "Scroll B"]))
cs.SWAP_NX = True
cs.HOLD_IDS = cs.HOLD_IDS | {3}   # (as if the NX hat were on the owner's hold list)
p = cs.swap_plan(shop, giver, FEED, slots=3)
check("the owner's hold list (2026-10-16: never sold): the NX hat never among the shop's items, the giver keeps its hats",
      ([l["name"] for l in p["listings"]], any(r["name"] == "NX Hat" for r in p["giver_gives"])),
      (["Scroll A", "Scroll B", "Cheap Scroll"], False))
cs.HOLD_IDS = cs.HOLD_IDS | {1}   # (as if Scroll A were held too: scrolls on the hold list, owner 2026-10-16)
p = cs.swap_plan(shop, giver, FEED, slots=3)
check("a held scroll (stackable) is never among the shop's items; the giver keeps its stack",
      ("Scroll A" in [l["name"] for l in p["listings"]], any(r["name"] == "Scroll A" for r in p["giver_gives"])),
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
