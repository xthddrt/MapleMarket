"""Three money accounts (AMWF, Thrifty, Brahma; owner 2026-10-16, OWNER_DECISIONS 19), the server's part: the top-18
trade between two buyers (central_server.top18_plan), the spot handover (handover_plan: nothing moves), who the shops
are after each (_shops_after: a handover swaps the two, other shops stay; a top-18 trade changes nothing), and the
handover right after the same receiver's top-18 trade needing no hour between (one rotation). Offline: a temp server
folder, a feed file, no game."""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="three_accounts_")
os.environ["MARKET_ROOT"] = TMP
import central_server as cs  # noqa: E402
cs.SWAP_NX = True

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def row(where, slot, iid, name, units):
    return {"where": where, "slot": slot, "item_id": iid, "name": name, "units": units}


FEED = ([{"item_id": 100 + i, "name": f"NX {i}", "kind": "NX piece", "fair": 20_000 + i} for i in range(10)] +
        [{"item_id": 300 + i, "name": f"Big {i}", "kind": "NX piece", "fair": 150_000 + i} for i in range(3)] +
        [{"item_id": 400 + i, "name": f"Scroll {i}", "kind": "stackable", "fair": 1_000 * (i + 1)} for i in range(20)])
names = lambda rs: sorted(r["name"] for r in rs)

# top18_plan: the two buyers' stock together, in the store's order; the receiver's own rows stay
recv = [row("use", 0, 400, "Scroll 0", 5), row("deco", 0, 101, "NX 1", 1)]   # (Scroll 0: 5,000 a stack; cheap)
giv = ([row("deco", k, 100 + k, f"NX {k}", 1) for k in range(4)] + [row("deco", 9, 300, "Big 0", 1)] +
       [row("use", k, 400 + k, f"Scroll {k}", 2) for k in range(1, 20)])
p = cs.top18_plan(recv, giv, FEED)
lst = [l["name"] for l in p["listings"]]
check("top 18 of both: the 4 NX under 100k first (NX 1 the receiver's own copy, not moved), then 14 scrolls by value",
      (len(lst), lst[:4], lst[4:6], "Big 0" in lst), (18, ["NX 3", "NX 2", "NX 1", "NX 0"], ["Scroll 19", "Scroll 18"], False))
check("the giver gives what it holds of those: 3 NX + 14 scrolls; the receiver's NX 1 and cheap Scroll 0 stay put",
      (len(p["giver_gives"]), "NX 1" in names(p["giver_gives"]), p["trade"], p["receiver_gives"]), (17, False, True, []))
p = cs.top18_plan(recv, [row("deco", 0, 300, "Big 0", 1)], FEED)
check("slots left: an NX at 100k+ comes in last", [l["name"] for l in p["listings"]], ["NX 1", "Scroll 0", "Big 0"])
p = cs.top18_plan(recv + [row("deco", 1, 1112100, "Held", 1)], [row("deco", 0, 1112100, "Held", 1)], FEED)
check("held items never count or move", ([l["name"] for l in p["listings"]], p["giver_gives"]), (["NX 1", "Scroll 0"], []))

# handover_plan: nothing moves; the new shop lists its own
p = cs.handover_plan(recv, giv, FEED)
check("handover: nothing moves; the listings are the receiver's own", (p["trade"], p["giver_gives"],
                                                                       sorted(l["name"] for l in p["listings"])),
      (False, [], ["NX 1", "Scroll 0"]))

# The server: modes, the shops after each, the cooldown
os.makedirs(os.path.join(TMP, "feed_web"), exist_ok=True)
with open(os.path.join(TMP, "feed_web", "items.json"), "w", encoding="utf-8") as fh:
    json.dump({"meta": {}, "items": FEED}, fh)
cs.ROOT = TMP
cs.DB = cs.open_db()
cs.MONEY_DB_PATH = os.path.join(TMP, "money.db")
cs.MONEY = cs.open_money_db(cs.DB)
shops_now = lambda: sorted(cs._shops_now(cs.MONEY))
cs.money_shop({"account": "AMWF", "op": "set", "why": "test"})
cs.money_shop({"account": "Thrifty", "op": "add", "why": "test"})
cs.SWAP_COOLDOWN_S = 3600

sid = cs.money_swap({"account": "Brahma", "giver": "Thrifty", "reason": "top 18 first", "mode": "top18", "owner": True})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "stock", "info": {"stock": giv}})
sw = cs.money_step({"swap_id": sid, "account": "Brahma", "step": "stock", "info": {"stock": recv}})["swap"]
check("a top18 swap gets the top-18 plan", (sw["info"]["plan"]["trade"], len(sw["info"]["plan"]["giver_gives"])), (True, 17))
cs.money_step({"swap_id": sid, "account": "Brahma", "step": "received", "status": "done"})
check("a top-18 trade done: the shops as they were", shops_now(), ["AMWF", "Thrifty"])

got = cs.money_swap({"account": "Brahma", "giver": "AMWF", "reason": "handover", "mode": "handover"})
check("the handover right after the same receiver's top-18 trade: no hour between", got["swap"] is not None, True)
sid = got["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "stock", "info": {"stock": giv[:3]}})
sw = cs.money_step({"swap_id": sid, "account": "Brahma", "step": "stock", "info": {"stock": recv}})["swap"]
check("a handover plan: no trade", (sw["info"]["plan"]["trade"], sw["info"]["plan"]["giver_gives"]), (False, []))
cs.money_step({"swap_id": sid, "account": "Brahma", "step": "store open", "status": "done"})
check("handover done: AMWF out, Brahma in, Thrifty's store stays", shops_now(), ["Brahma", "Thrifty"])

got = cs.money_swap({"account": "AMWF", "giver": "Brahma", "reason": "another", "mode": "handover"})
check("a handover not right after its own top-18 trade: the hour applies", (got["swap"], got.get("cooldown_s", 0) > 0),
      (None, True))
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "another top 18", "mode": "top18"})
check("a top-18 trade within the hour of the last swap: the hour applies", got["swap"], None)

# a handover that fails after the giver closed ("given 0 all"): the receiver is the shop (it holds its stock and the
# spot is gone), the other shop stays
cs.SWAP_COOLDOWN_S = 0
sid = cs.money_swap({"account": "AMWF", "giver": "Thrifty", "reason": "handover fails", "mode": "handover"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "given 0 all"})
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "the spot was refused", "status": "failed"})
check("a handover failed after the giver closed: the giver out, the receiver in, the other shop stays",
      shops_now(), ["AMWF", "Brahma"])
sid = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "top18 fails", "mode": "top18"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "given 2 all"})
cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "x", "status": "failed"})
check("a top-18 trade failed after everything was given: the shops as they were", shops_now(), ["AMWF", "Brahma"])

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
