"""Three runners, one shop (owner 2026-10-17, OWNER_DECISIONS 28): the server's part, the top 18 by liquidation value
(central_server.liquidation_top, units x r(fair) x fair), the chain's two plans (give18, take), the chain
itself (money_chain: step 1 opened, each next step opened as the one before is done, a failed step ends it), the start chain with no
shop (money_start) and who
the shops are after each step; the client's part, who starts the chain (money_swap._policy_three: a runner at most
half the shop's mesos and at most 50k, the poorer such runner R1, only R1 asks), buy orders never to the shop
(order_to), one shop at the hour mark (_hour_decision) and each chain step's side (handle). Offline: a temp server
folder, a feed file, no game. Prints each case and ends with "FAILURES: n"."""
import json
import time
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="three_runners_")
os.environ["MARKET_ROOT"] = TMP
import central_server as cs  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def row(where, slot, iid, name, units):
    return {"where": where, "slot": slot, "item_id": iid, "name": name, "units": units}


# the feed's factors (as export_feed's meta "factors"): r 0.5 at 10k up to 1.0 at 1M for both kinds
META = {"factors": {"pi": 0.08, "anchors": {k: {"fair": [10_000, 100_000, 1_000_000], "r": [0.5, 0.8, 1.0],
                                                "b": [0.3, 0.5, 0.7]} for k in ("nx", "scroll")}}}
FEED = [{"item_id": 1, "name": "NX big", "kind": "NX piece", "fair": 1_000_000},
        {"item_id": 2, "name": "NX mid", "kind": "NX piece", "fair": 100_000},
        {"item_id": 3, "name": "NX small", "kind": "NX piece", "fair": 10_000},
        {"item_id": 11, "name": "Scroll A", "kind": "stackable", "fair": 100_000},
        {"item_id": 12, "name": "Scroll B", "kind": "stackable", "fair": 10_000}]
nm = {r["item_id"]: r["name"] for r in FEED}
names = lambda rows: sorted(r["name"] for r in rows)
top_ids = lambda top: [c[1] for c in top]

import trade_items  # noqa: E402
check("the server's held items are the buyer's (central_server.HOLD_IDS = trade_items.HOLD_IDS; was test_swap_plan)",
      set(cs.HOLD_IDS), set(trade_items.HOLD_IDS))

# ---- the liquidation value (owner, 2026-10-17: one list price for all, so units x fair; the feed's factors don't count)
top = cs.liquidation_top({"receiver": [row("use", 0, 12, "Scroll B", 30)],
                          "giver": [row("use", 0, 12, "Scroll B", 50), row("use", 1, 11, "Scroll A", 2),
                                    row("deco", 0, 2, "NX mid", 1), row("deco", 1, 3, "NX small", 1)]}, FEED, META)
check("value = units x fair (the factors in meta ignored); a scroll's units on every side together (80 x 10k first)",
      [(c[1], round(c[0])) for c in top], [(12, 800_000), (11, 200_000), (2, 100_000), (3, 10_000)])
check("the scroll's candidate holds both sides' stacks (whole stacks move)", sorted(s for s, _ in top[0][2]),
      ["giver", "receiver"])
top = cs.liquidation_top({"receiver": [row("deco", 5, 2, "NX mid", 1)],
                          "giver": [row("deco", 0, 2, "NX mid", 1), row("deco", 1, 2, "NX mid", 1)]}, FEED, META)
check("an NX item: one candidate (one of each per store), the receiver's copy so nothing moves",
      (len(top), [s for s, _ in top[0][2]]), (1, ["receiver"]))
held = next(iter(cs.HOLD_IDS)) if cs.HOLD_IDS else None
rows = [row("deco", 0, 999, "Not in feed", 1), row("use", 0, None, "???", 3), row("use", 1, 11, "Scroll A", 0)]
if held is not None:
    rows.append(row("deco", 1, held, "Held", 1))
check("held items, items the feed doesn't price, unknown items, empty rows: never counted",
      cs.liquidation_top({"giver": rows}, FEED + ([{"item_id": held, "name": "Held", "kind": "NX piece",
                                                    "fair": 9_000_000}] if held is not None else []), META), [])
check("without the feed's factors: the value is units x fair",
      [round(c[0]) for c in cs.liquidation_top({"giver": [row("use", 0, 12, "Scroll B", 3)]}, FEED, {})], [30_000])
many = [row("use", k, 12, "Scroll B", 1) for k in range(3)] + [row("deco", k, 1, "NX big", 1) for k in range(3)]
check("the top N cut: slots", len(cs.liquidation_top({"giver": many}, FEED, META, slots=1)), 1)

# ---- the chain's plans
R1 = [row("use", 0, 12, "Scroll B", 10), row("deco", 0, 3, "NX small", 1)]
R2 = [row("use", 0, 11, "Scroll A", 3), row("deco", 0, 2, "NX mid", 1), row("deco", 1, 3, "NX small", 1)]
SHOP = [row("store", None, 1, "NX big", 1), row("use", 0, 12, "Scroll B", 5)]
p = cs.give18_plan(R1, R2, FEED, slots=3, shop_stock=SHOP, meta=META)
check("give18 (R2 -> R1): the top 3 of all three stocks are NX big (the shop's, 1M), Scroll A (3 x 100k), Scroll B "
      "(15 x 10k, above NX mid's 100k): R2 gives its Scroll A only; R1 gives back its NX small, not in the top (owner "
      "2026-10-18: the non-top items go to the other account)",
      ([nm[t["item_id"]] for t in p["top"]], names(p["giver_gives"]), names(p["receiver_gives"]), p["trade"],
       p["listings"]), (["NX big", "Scroll A", "Scroll B"], ["Scroll A"], ["NX small"], True, []))
p = cs.give18_plan(R1, R2, FEED, slots=18, shop_stock=SHOP, meta=META)
check("give18 with room for all: R2 gives everything of its in the top (an NX the receiver holds stays: its copy); "
      "R1 gives back nothing (all its items in the top)", (names(p["giver_gives"]), p["receiver_gives"]),
      (["NX mid", "Scroll A"], []))
p = cs.give18_plan(R1 + [row("deco", 1, 3, "NX small", 1)], [], FEED, slots=18, meta=META)
check("... a second copy of an NX top item goes back (one of each per store)", names(p["receiver_gives"]), ["NX small"])
p = cs.give18_plan([row("store", None, 3, "NX small", 1), row("use", 0, 999, "Not in feed", 4)], [], FEED, slots=0)
check("... never what's in a store, nor what the feed doesn't price", (p["receiver_gives"], p["trade"]), ([], False))
p = cs.take_plan(R1 + R2, R2, FEED, slots=2, meta=META)
check("take (shop -> R1): nothing moves; R1 lists the top 2 of its own stock (Scroll A 240k, NX mid 80k; not Scroll B 50k)",
      (p["trade"], p["giver_gives"], [l["name"] for l in p["listings"]]), (False, [], ["Scroll A", "NX mid"]))

# ---- the server: the chain
os.makedirs(os.path.join(TMP, "feed_web"), exist_ok=True)
with open(os.path.join(TMP, "feed_web", "items.json"), "w", encoding="utf-8") as fh:
    json.dump({"meta": META, "items": FEED}, fh)
cs.ROOT = TMP
cs.DB = cs.open_db()
cs.MONEY_DB_PATH = os.path.join(TMP, "money.db")
cs.MONEY = cs.open_money_db(cs.DB)
cs.SWAP_COOLDOWN_S = 3600   # (the hour between swaps: the chain's steps aren't held by it)
shops_now = lambda: sorted(cs._shops_now(cs.MONEY))
check("an account without a stock record: [] (step 1 then ranks R1's and R2's)", cs._latest_stock("Nobody"), [])
seen_shop = []
cs._latest_stock = lambda a: seen_shop.append(a) or (SHOP if a else [])
cs.money_shop({"account": "AMWF", "op": "set", "why": "test"})

ask = {"r1": "Brahma", "r2": "Thrifty", "shop": "AMWF", "reason": "Brahma low"}
try:
    cs.money_chain({**ask, "r2": "Brahma"})
    same = "no error"
except ValueError:
    same = "ValueError"
check("R2, when given, must be a third account", same, "ValueError")
got = cs.money_chain({**ask, "shop": "Thrifty", "r2": "AMWF"})
check("refused: the shop named isn't the shop (or a runner is one)", (got["swap"], bool(got.get("refused"))), (None, True))

got = cs.money_chain(ask)
sw = got["swap"]
info = sw["info"]
# (owner, 2026-10-18, OWNER_DECISIONS 45: "1. r2 trades top 18 for rest with r1 2. r2 shop swaps with shop acc 3. shop
# trades top 18 for rest with r1 4. r1 shop swaps with r2"; "the entire purpose is so that the eventual new shop account
# has all the top 18 items from the other 2 accounts"; R1 Brahma, R2 Thrifty, the shop AMWF)
check("step 1 opened: give18, R1 receives from R2; steps 2-4 kept (take, give18, take); chain_id its own id",
      (got["created"], info["mode"], sw["receiver"], sw["giver"], [s["mode"] for s in info["chain"]],
       info["chain_id"] == sw["id"]),
      (True, "give18", "Brahma", "Thrifty", ["take", "give18", "take"], True))
check("asked again while it's open: the open swap back, nothing new",
      (cs.money_chain(ask)["created"], cs.money_chain(ask)["swap"]["id"]), (False, sw["id"]))


def run_step(sw, receiver_stock, giver_stock, status="done"):
    cs.money_step({"swap_id": sw["id"], "account": sw["giver"], "step": "stock", "info": {"stock": giver_stock}})
    done = cs.money_step({"swap_id": sw["id"], "account": sw["receiver"], "step": "stock",
                          "info": {"stock": receiver_stock}})["swap"]
    cs.money_step({"swap_id": sw["id"], "account": sw["receiver"], "step": "x", "status": status})
    return done, cs.money_state(cs.MONEY).get("swap")


step = lambda nxt: nxt and (nxt["info"]["mode"], nxt["receiver"], nxt["giver"], nxt["info"]["chain_step"],
                            nxt["info"]["chain_id"], [s["mode"] for s in nxt["info"]["chain"]])
done, nxt = run_step(sw, R1, R2)
check("step 1's plan: the two runners' stock only (no third read): R1 (the new shop) takes R2's NX mid and Scroll A "
      "(in the top), keeps all of its own (all in the top: nothing back)",
      (list(seen_shop), [nm[t["item_id"]] for t in done["info"]["plan"]["top"]][:3],
       names(done["info"]["plan"]["giver_gives"]), done["info"]["plan"]["receiver_gives"]),
      ([None], ["Scroll A", "NX mid", "Scroll B"], ["NX mid", "Scroll A"], []))
check("step 1 done: the shops as they were; step 2 opened at once (take: the shop's spot to R2, holding it)",
      (shops_now(), step(nxt)), (["AMWF"], ("take", "Thrifty", "AMWF", 2, sw["id"], ["give18", "take"])))
R1_NOW = R1 + [row("use", 1, 11, "Scroll A", 3), row("deco", 1, 2, "NX mid", 1)]
done, nxt = run_step(nxt, [row("deco", 0, 3, "NX small", 1)], SHOP)
check("step 2 done: nothing traded; the old shop out, R2 the shop; step 3 opened (give18: the old shop -> R1)",
      (done["info"]["plan"]["trade"], shops_now(), step(nxt)),
      (False, ["Thrifty"], ("give18", "Brahma", "AMWF", 3, sw["id"], ["take"])))
check("step 3 ranks its two sides only (third None: the old shop isn't counted twice)", nxt["info"].get("third", "absent"),
      None)
SHOP_NOW = [row("deco", 0, 1, "NX big", 1), row("use", 0, 12, "Scroll B", 5)]   # (its store closed: back in its tabs)
seen_shop.clear()
done, nxt = run_step(nxt, R1_NOW, SHOP_NOW)
check("step 3's plan: R1 takes the old shop's NX big and Scroll B (in the top of the two), gives nothing back: R1 holds "
      "the top of all three",
      (list(seen_shop), [nm[t["item_id"]] for t in done["info"]["plan"]["top"]],
       names(done["info"]["plan"]["giver_gives"]), done["info"]["plan"]["receiver_gives"]),
      ([None], ["NX big", "Scroll A", "Scroll B", "NX mid", "NX small"], ["NX big", "Scroll B"], []))
check("step 3 done: the shops as they were (R2); step 4 opened (take: R2's spot to R1), the last",
      (shops_now(), step(nxt)), (["Thrifty"], ("take", "Brahma", "Thrifty", 4, sw["id"], [])))
done, nxt = run_step(nxt, R1_NOW + SHOP_NOW, [row("deco", 0, 3, "NX small", 1)])
check("step 4 done: nothing traded; R2 out, R1 the one shop; the chain over",
      (done["info"]["plan"]["trade"], shops_now(), nxt), (False, ["Brahma"], None))
check("each step's swap says which step of which chain",
      [r[0] for r in cs.MONEY.execute("SELECT reason FROM swaps ORDER BY id").fetchall()][-4:],
      ["Brahma low [step 1: give18]", "Brahma low [step 2: take]", "Brahma low [step 3: give18]",
       "Brahma low [step 4: take]"])

got = cs.money_chain({"r1": "AMWF", "r2": None, "shop": "Brahma", "reason": "one runner"})
check("one runner (R2 None): the take alone, shop -> R1, nothing after it",
      (got["created"], got["swap"]["info"]["mode"], got["swap"]["receiver"], got["swap"]["giver"],
       got["swap"]["info"]["chain"]), (True, "take", "AMWF", "Brahma", []))
_, nxt = run_step(got["swap"], R1, SHOP)
check("... done: R1 the shop, nothing opened", (shops_now(), nxt), (["AMWF"], None))
cs.money_shop({"account": "Brahma", "op": "set", "why": "test"})

got = cs.money_chain({"r1": "AMWF", "r2": "Thrifty", "shop": "Brahma", "reason": "again"})
_, nxt = run_step(got["swap"], R1, R2, status="failed")
check("a failed step ends the chain: nothing opened, the shops as they were", (nxt, shops_now()), (None, ["Brahma"]))
got = cs.money_chain({"r1": "AMWF", "r2": None, "shop": "Brahma", "reason": "never came"})
cs.money_step({"swap_id": got["swap"]["id"], "account": "Brahma", "step": "given 0 all",
               "info": {"given": [], "receiver_came": False}})
cs.money_step({"swap_id": got["swap"]["id"], "account": "AMWF", "step": "stopped on the way", "status": "failed"})
check("a take failed, R1 never came under the store: the old shop out, R1 NOT made a shop (the Mac's review)",
      shops_now(), [])
cs.money_shop({"account": "Brahma", "op": "set", "why": "test"})

# ---- the server: no shop, the start chain (owner 2026-10-17: "get the 18 top item swap first from all other 2 accounts
# before starting shop")
seen_shop.clear()
got = cs.money_start({"account": "Thrifty", "givers": ["AMWF", "Brahma"], "reason": "no shop"})
check("with a shop: refused", (got["swap"], bool(got.get("refused"))), (None, True))
cs.money_shop({"account": None, "op": "set", "why": "test"})
try:
    cs.money_start({"account": "Thrifty", "givers": ["Thrifty"]})
    bad_ask = "no error"
except ValueError:
    bad_ask = "ValueError"
check("the receiver can't be a giver", bad_ask, "ValueError")
got = cs.money_start({"account": "Thrifty", "givers": ["AMWF", "Brahma"], "reason": "no shop"})
sw = got["swap"]
check("step 1: AMWF gives Thrifty; Brahma's step to follow (it opens the store)",
      (got["created"], sw["info"]["mode"], sw["receiver"], sw["giver"], sw["info"]["opens"],
       [(c["giver"], c["opens"]) for c in sw["info"]["chain"]]),
      (True, "give18", "Thrifty", "AMWF", False, [("Brahma", True)]))
done, nxt = run_step(sw, R1, R2)
check("step 1's plan counts the other giver's (Brahma's) latest stock; step 1 done: still no shop; step 2 opened",
      (list(seen_shop), shops_now(), nxt and (nxt["info"]["mode"], nxt["receiver"], nxt["giver"], nxt["info"]["opens"])),
      (["Brahma"], [], ("give18", "Thrifty", "Brahma", True)))
seen_shop.clear()
done, nxt = run_step(nxt, R1 + R2, SHOP)
check("step 2: no third stock (what AMWF kept wasn't in the top 18); done: Thrifty the one shop, nothing more",
      (list(seen_shop), shops_now(), nxt), ([None], ["Thrifty"], None))
cs.money_shop({"account": None, "op": "set", "why": "test"})
got = cs.money_start({"account": "Thrifty", "givers": ["AMWF"], "reason": "one giver"})
check("one giver: one step, it opens the store", (got["swap"]["info"]["opens"], got["swap"]["info"]["chain"]), (True, []))
_, nxt = run_step(got["swap"], R1, R2)
check("... done: Thrifty the shop", shops_now(), ["Thrifty"])
cs.money_shop({"account": None, "op": "set", "why": "test"})
got = cs.money_start({"account": "Thrifty", "givers": ["AMWF"], "reason": "fails after all given"})
cs.money_step({"swap_id": got["swap"]["id"], "account": "AMWF", "step": "given 3 all"})
cs.money_step({"swap_id": got["swap"]["id"], "account": "Thrifty", "step": "x", "status": "failed"})
check("the opening step failed after everything was given: the receiver the shop (it holds the stock)", shops_now(),
      ["Thrifty"])

# ---- the server: the pre-shop (OWNER_DECISIONS 43)
cs.money_shop({"account": None, "op": "set", "why": "test"})
check("43: no pre-shop at first", cs.money_state(cs.MONEY)["preshop"], None)
got = cs.money_start({"account": "Brahma", "givers": ["AMWF", "Thrifty"], "reason": "pre-shop test", "pre": True})
sw = got["swap"]
check("43: a pre start chain: Brahma the pre-shop at once; no step opens a store",
      (cs.money_state(cs.MONEY)["preshop"], sw["info"]["pre"], sw["info"]["opens"], [c["opens"] for c in sw["info"]["chain"]]),
      ("Brahma", True, False, [False]))
done, nxt = run_step(sw, R1, R2)
done, nxt = run_step(nxt, R1 + R2, SHOP)
check("43: ... both steps done: still no shop, Brahma still the pre-shop, nothing more open",
      (shops_now(), cs.money_state(cs.MONEY)["preshop"], nxt), ([], "Brahma", None))
got = cs.money_preshop({"account": "Thrifty", "op": "clear"})
check("43: clearing someone else's pre-shop: no change", got["preshop"], "Brahma")
cs.money_shop({"account": "Brahma", "op": "add", "why": "store opened at a spot seen while scraping"})
check("43: a shop added: the pre-shop cleared", (shops_now(), cs.money_state(cs.MONEY)["preshop"]), (["Brahma"], None))
got = cs.money_preshop({"account": "Thrifty", "op": "set", "why": "test"})
check("43: set with a shop: refused, unchanged", (bool(got.get("refused")), got["preshop"]), (True, None))
cs.money_shop({"account": None, "op": "set", "why": "test"})
got = cs.money_preshop({"account": "Thrifty", "op": "set", "why": "no other runner"})
check("43: set with no shop (nobody else running): Thrifty", got["preshop"], "Thrifty")
check("43: cleared by its own account", cs.money_preshop({"account": "Thrifty", "op": "clear"})["preshop"], None)
cs.money_shop({"account": None, "op": "set", "why": "test"})

# ---- the server: two shops (OWNER_DECISIONS 44)
cs.money_shop({"account": None, "op": "set", "why": "test"})
check("44: max shops 1 by default", cs.money_state(cs.MONEY)["max_shops"], 1)
check("44: set to 2 (the owner's word)", cs.money_maxshops({"n": 2, "why": "owner: two shops"})["max_shops"], 2)
cs.money_shop({"account": "AMWF", "op": "add", "why": "test"})
check("44: one shop with max 2: stays 2 (it only drops when two shops become one)", cs.money_state(cs.MONEY)["max_shops"], 2)
cs.money_shop({"account": "Brahma", "op": "add", "why": "test"})
got = cs.money_chain({"r1": "Thrifty", "r2": "AMWF", "shop": "Brahma", "r2_shop": True, "reason": "two-shop test"})
sw = got["swap"]
check("44: the two-shop chain: step 1 give18 AMWF (the richer shop) -> Thrifty, it closes; step 2 take Brahma's spot",
      (got["created"], sw["info"]["mode"], sw["giver"], sw["receiver"], sw["info"]["r2_closes"],
       [(c["mode"], c["giver"]) for c in sw["info"]["chain"]]), (True, "give18", "AMWF", "Thrifty", True, [("take", "Brahma")]))
done, nxt = run_step(sw, R1, R2)
check("44: ... step 1 done: AMWF out of the shops (a runner), Brahma still a shop, max shops back to 1, step 2 open",
      (shops_now(), cs.money_state(cs.MONEY)["max_shops"], nxt and (nxt["info"]["mode"], nxt["giver"], nxt["receiver"])),
      (["Brahma"], 1, ("take", "Brahma", "Thrifty")))
cs.money_step({"swap_id": nxt["id"], "account": "Thrifty", "step": "x", "status": "failed"})
cs.money_shop({"account": None, "op": "set", "why": "test"})
cs.money_shop({"account": "AMWF", "op": "add", "why": "test"})
got = cs.money_chain({"r1": "Thrifty", "r2": "Brahma", "shop": "AMWF", "r2_shop": True, "reason": "one shop only"})
check("44: r2_shop with one shop: refused", (got["swap"], bool(got.get("refused"))), (None, True))
got = cs.money_chain({"r1": "Thrifty", "r2": "Brahma", "shop": "AMWF", "reason": "one-shop chain"})
check("44: the usual one-shop chain still works (R2 a runner)", (got["created"], got["swap"]["info"].get("r2_closes")),
      (True, False))
cs.money_step({"swap_id": got["swap"]["id"], "account": "Thrifty", "step": "x", "status": "failed"})
cs.money_shop({"account": None, "op": "set", "why": "test"})

# ---- the client
cfgp = os.path.join(TMP, "cfg.json")
json.dump({"machine": "mac", "server": "http://127.0.0.1:9", "token": "t"}, open(cfgp, "w"))
import sync_client  # noqa: E402
sync_client.CONFIG = cfgp
import money_swap as ms  # noqa: E402
ms.ACCOUNTS = ms.ACCOUNTS_THREE
ms._alert = lambda msg, kind="": None
ms._too_few_lately = lambda: False
posted = []


def fake_post(path, body, retry=True):
    posted.append((path, body))
    if path == "/api/money/chain":
        return {"swap": {"id": 9, "receiver": body["r1"], "giver": body["r2"], "info": {"mode": "give18"}}}
    if path == "/api/money/start":
        return {"swap": {"id": 20, "receiver": body["account"], "giver": body["givers"][0],
                         "info": {"mode": "give18", "chain_id": 20}}}
    return {}


ms._post = fake_post
MACH = {"AMWF": "desk2", "Thrifty": "desk1", "Brahma": "mac"}
ITEMS = [20]   # (the items for sale across the accounts: 18+ unless a check says otherwise; OWNER_DECISIONS 30)
_real_items_for_sale = ms.items_for_sale
ms.items_for_sale = lambda st, own=None: ITEMS[0]
WAITING = [0]   # (the fresh buy orders not done yet: _orders_waiting)
ms._orders_waiting = lambda accounts: WAITING[0]


def S(m, shops=(), run=("AMWF", "Thrifty", "Brahma"), swap=None):
    return {"shops": list(shops), "swap": swap,
            "accounts": {a: {"age_s": 5 if a in run else 9999, "mesos": v, "machine": MACH[a]} for a, v in m.items()},
            "worth": {"accounts": {a: {"mesos": v, "mesos_known": True} for a, v in m.items()}},
            "cooldown_s": 0, "last_swap": None, "now": "2026-10-17T20:30:00Z"}


def as_(acct):
    ms._cfg = lambda: {"account": acct}


def policy(st):
    posted.clear()
    try:
        sw = ms._policy_three(st, lambda *a: None)
        return ("swap" if sw else None, [(p, b.get("r1"), b.get("r2"), b.get("shop")) for p, b in posted])
    except ms.ShopTime:
        return ("ShopTime", [(p, b.get("account"), b.get("op")) for p, b in posted])


def start(st):
    posted.clear()
    try:
        sw = ms._policy_three(st, lambda *a: None)
        return ("swap" if sw else None, [(p, b.get("account"), b.get("givers") or b.get("op")) for p, b in posted])
    except ms.ShopTime:
        return ("ShopTime", [(p, b.get("account"), b.get("givers") or b.get("op")) for p, b in posted])


low = {"AMWF": 400_000, "Thrifty": 40_000, "Brahma": 30_000}
as_("Brahma")
check("Brahma 30k, Thrifty 40k, shop AMWF 400k: Brahma (the poorer) asks for the chain, Thrifty helps",
      policy(S(low, ["AMWF"])), ("swap", [("/api/money/chain", "Brahma", "Thrifty", "AMWF")]))
as_("Thrifty")
check("... and Thrifty (a candidate too, but not the poorer) asks nothing", policy(S(low, ["AMWF"])), (None, []))
as_("AMWF")
check("... nor the shop", policy(S(low, ["AMWF"])), (None, []))
as_("Brahma")
check("at 50k exactly with the shop at 100k: the chain (at most, both)",
      policy(S({"AMWF": 100_000, "Thrifty": 900_000, "Brahma": 50_000}, ["AMWF"]))[0], "swap")
check("over 50k (60k) though under half the shop's 400k: nothing",
      policy(S({"AMWF": 400_000, "Thrifty": 900_000, "Brahma": 60_000}, ["AMWF"])), (None, []))
check("under 50k (30k) but over half the shop's (50k): nothing",
      policy(S({"AMWF": 50_000, "Thrifty": 900_000, "Brahma": 30_000}, ["AMWF"])), (None, []))
check("Thrifty the only candidate (Brahma 60k): it's R1 even though not the poorest overall",
      (as_("Thrifty"), policy(S({"AMWF": 400_000, "Thrifty": 45_000, "Brahma": 60_000}, ["AMWF"])))[1],
      ("swap", [("/api/money/chain", "Thrifty", "Brahma", "AMWF")]))
as_("Brahma")
check("the shop not running: nothing", policy(S(low, ["AMWF"], run=("Thrifty", "Brahma"))), (None, []))
check("the other runner not running: the take alone (R2 None)", policy(S(low, ["AMWF"], run=("AMWF", "Brahma"))),
      ("swap", [("/api/money/chain", "Brahma", None, "AMWF")]))
scrape_only = S({"Thrifty": 400_000, "Brahma": 30_000}, ["Thrifty"], run=("Thrifty", "Brahma"))
check("AMWF scrape-only (no heartbeat, its mesos unknown): Thrifty shop, Brahma runner at 30k: the take alone",
      policy(scrape_only), ("swap", [("/api/money/chain", "Brahma", None, "Thrifty")]))
check("... Brahma at 300k (over 50k): nothing", policy(S({"Thrifty": 400_000, "Brahma": 300_000}, ["Thrifty"],
                                                        run=("Thrifty", "Brahma"))), (None, []))
check("... no shop: Brahma (the poorer) takes the top 18 from Thrifty only, then opens",
      start(S({"Thrifty": 400_000, "Brahma": 30_000}, run=("Thrifty", "Brahma"))),
      ("swap", [("/api/money/start", "Brahma", ["Thrifty"])]))
unknown = S(low, ["AMWF"])
unknown["worth"]["accounts"]["Thrifty"]["mesos_known"] = False
check("a running account's mesos unknown: nothing (not decidable)", policy(unknown), (None, []))
check("a swap open: nothing", policy(S(low, ["AMWF"], swap={"id": 3, "receiver": "AMWF", "giver": "Thrifty"})),
      (None, []))
check("two shops, the runner (Brahma 30k) at most 50k and half the richer shop's (AMWF 400k): the chain, AMWF (the "
      "richer) gives the top 18, Brahma takes Thrifty's spot (OWNER_DECISIONS 44)",
      (policy(S(low, ["AMWF", "Thrifty"])), posted[-1][1].get("r2_shop")),
      (("swap", [("/api/money/chain", "Brahma", "AMWF", "Thrifty")]), True))
check("no shop: the poorest running account (us) first asks the top 18 from the other two (owner 2026-10-17)",
      start(S(low)), ("swap", [("/api/money/start", "Brahma", ["AMWF", "Thrifty"])]))
failed = S(low)
failed["last_swap"] = {"id": 21, "status": "failed", "info": {"chain_id": 20, "mode": "give18"}}
check("... that chain failed: we open with what we hold (one shop at all times; no retry loop)", start(failed),
      ("ShopTime", [("/api/money/shop", "Brahma", "add")]))
check("... and the next time there's no shop: the top 18 first again", start(failed)[1][0][0], "/api/money/start")
check("no shop, only one other running: the top 18 from that one", start(S(low, run=("AMWF", "Brahma"))),
      ("swap", [("/api/money/start", "Brahma", ["AMWF"])]))
check("no shop, nobody else running: we open with our own stock", start(S(low, run=("Brahma",))),
      ("ShopTime", [("/api/money/shop", "Brahma", "add")]))
WAITING[0] = 1
check("no shop, a buy order waiting to be bought: no top-18 chain yet (owner 2026-10-18: buy orders first)",
      start(S(low)), (None, []))
check("... nor an opening with our own stock", start(S(low, run=("Brahma",))), (None, []))
WAITING[0] = None
check("... the orders can't be checked: waited too", start(S(low)), (None, []))
WAITING[0] = 0
check("... the order done: the top 18 from the other two", start(S(low)),
      ("swap", [("/api/money/start", "Brahma", ["AMWF", "Thrifty"])]))
as_("Thrifty")
check("no shop: not the poorest, nothing", policy(S(low)), (None, []))
check("no shop, the poorest not running: the poorest running one asks the top 18 from the other running one",
      start(S(low, run=("AMWF", "Thrifty"))), ("swap", [("/api/money/start", "Thrifty", ["AMWF"])]))

# OWNER_DECISIONS 31 (owner, 2026-10-17): no shop -> all scrape until a running account is at or under 50k, or sent a
# buy order for a deal it couldn't pay for; that account opens (the top 18 from the others first); no item count to open
as_("Brahma")
rich = {"AMWF": 400_000, "Thrifty": 300_000, "Brahma": 150_000}
ms._last["couldnt_afford_at"] = 0
check("31: no shop, nobody at or under 50k (Brahma 150k the poorest): all keep scraping", start(S(rich)), (None, []))
check("31: no shop, Brahma at 50k exactly: it opens (top 18 from the others first)",
      start(S(dict(rich, Brahma=50_000))), ("swap", [("/api/money/start", "Brahma", ["AMWF", "Thrifty"])]))
check("31: ... at 60k: not the opening; the pre-shop's top 18 instead (OWNER_DECISIONS 43, below)",
      (start(S(dict(rich, Brahma=60_000))), posted[-1][1].get("pre")),
      (("swap", [("/api/money/start", "Brahma", ["AMWF", "Thrifty"])]), True))
ITEMS[0] = 3
check("31: ... at 40k with only 3 items for sale: it opens all the same (no item count to open)",
      start(S(dict(rich, Brahma=40_000)))[0], "swap")
ITEMS[0] = 20
ms._last["couldnt_afford_at"] = time.time()
check("31: Brahma 150k sent a buy order for a deal it couldn't pay for: it opens", start(S(rich))[1][0][:2],
      ("/api/money/start", "Brahma"))
ms._last["couldnt_afford_at"] = time.time() - ms.AFFORD_S - 60
check("31: ... that order over AFFORD_S ago: no longer a reason", start(S(rich)), (None, []))
ms._last["couldnt_afford_at"] = 0
as_("Thrifty")
check("31: Thrifty at 40k, Brahma 150k: Thrifty opens",
      start(S({"AMWF": 400_000, "Thrifty": 40_000, "Brahma": 150_000}))[1][0][:2], ("/api/money/start", "Thrifty"))
as_("Brahma")
check("30: with a shop open the usual chain rules still apply (Brahma 30k, shop 400k)",
      policy(S(low, ["AMWF"])), ("swap", [("/api/money/chain", "Brahma", "Thrifty", "AMWF")]))

# items_for_sale: each active account's latest stock record; a scroll kind once (stacks merged), an NX item once,
# held NX and unpriced items not counted, a stopped account's stock not counted
ms.items_for_sale = _real_items_for_sale
FEED = {"items": [{"item_id": 2040001, "fair": 50_000}, {"item_id": 2040002, "fair": 9_000},
                  {"item_id": 1077060, "fair": 80_000}, {"item_id": 1007145, "fair": 400_000},
                  {"item_id": 1057093, "fair": 0}]}
INV = {"inventories": [
    {"machine": "mac", "items": [{"item_id": 2040001, "units": 5}, {"item_id": 1077060, "units": 1},
                                 {"item_id": None, "units": 3}]},
    {"machine": "desk1", "items": [{"item_id": 2040001, "units": 2}, {"item_id": 2040002, "units": 4},
                                   {"item_id": 1077060, "units": 1}, {"item_id": 1007145, "units": 1},
                                   {"item_id": 1057093, "units": 1}]},
    {"machine": "desk2", "items": [{"item_id": 2040002, "units": 0}]}]}
_get = sync_client.get
sync_client.get = lambda cfg, path, timeout=15: FEED if path == "/api/feed" else INV
st = S({"AMWF": 1, "Thrifty": 1, "Brahma": 1})
check("items_for_sale: Hat Acc stacks on two accounts once, Cacao on two once, Hat Acc Gr once, Black Cat Beanie (no hold "
      "list since 2026-11-19); an unpriced item and an unread slot not counted", ms.items_for_sale(st), 4)
check("... our own rows given (the shop's live store): those instead of our record",
      ms.items_for_sale(st, own=[{"item_id": 2040001, "units": 1}]), 4)
check("... a stopped account's stock (Thrifty) not counted", ms.items_for_sale(S({"AMWF": 1, "Thrifty": 1, "Brahma": 1},
                                                                               run=("AMWF", "Brahma"))), 2)
sync_client.get = _get
ms.items_for_sale = lambda st, own=None: ITEMS[0]

# buy orders: never to the shop; between the runners, the one with the most mesos
as_("Brahma")
check("an order we can't pay: to the other runner, never the shop (richer)",
      ms.order_to(S({"AMWF": 900_000, "Thrifty": 200_000, "Brahma": 1_000}, ["AMWF"]), cost=100_000), "Thrifty")
check("the other runner can't pay it either: nobody (the shop never chases)",
      ms.order_to(S({"AMWF": 900_000, "Thrifty": 50_000, "Brahma": 1_000}, ["AMWF"]), cost=100_000), None)
check("no shop: the richer of the other two", ms.order_to(S({"AMWF": 900_000, "Thrifty": 200_000, "Brahma": 1_000}),
                                                          cost=100_000), "AMWF")

# the hour mark: a store closes only in a swap (owner, 2026-10-17: "there should only be shop closing if it is a swap
# nothing else")
hour_cases = [("AMWF", S(low, ["AMWF"])), ("AMWF", S(low, ["AMWF", "Thrifty"])), ("Thrifty", S(low, ["AMWF", "Thrifty"])),
              ("Thrifty", S(low, ["AMWF", "Thrifty"], run=("Thrifty",))),
              ("Brahma", S({"Thrifty": 100_000, "Brahma": 300_000}, ["Thrifty", "Brahma"], run=("Thrifty", "Brahma")))]
check("the hour mark: one shop never closes; two shops with max shops 1 (OWNER_DECISIONS 44): the richer closes (AMWF "
      "400k, Brahma 300k), the poorer stays, a shop's mesos unknown (stopped): nothing",
      [(as_(a), ms._hour_decision(st)[0])[1] for a, st in hour_cases], [None, "close", None, None, "close"])
two_ok = [(a, dict(st, max_shops=2)) for a, st in hour_cases]
check("... max shops 2 (the owner's word): the hour mark never closes either shop",
      [(as_(a), ms._hour_decision(st)[0])[1] for a, st in two_ok], [None] * len(two_ok))

# each chain step's side (handle): give / receive, then what next
calls = []
ms.give = lambda hwnd, sw, log: calls.append("give")
ms.receive = lambda hwnd, sw, log: calls.append("receive")
ms.shop_turn = lambda hwnd, log: calls.append("shop_turn")


next_swap = [None]
ms.state = lambda max_age_s=1.0: {**S(low, ["AMWF"]), "swap": next_swap[0]}


def handled(mode, receiver, giver, opens=False):
    calls.clear()
    ms.handle({"id": 1, "receiver": receiver, "giver": giver, "both_shops": False,
               "info": {"mode": mode, **({"opens": True} if opens else {})}}, None, lambda *a: None)
    return calls[:]


as_("Brahma")
check("give18 received, no next step open: back to running", handled("give18", "Brahma", "Thrifty"), ["receive"])
next_swap[0] = {"id": 2, "receiver": "Brahma", "giver": "AMWF", "both_shops": False, "info": {"mode": "take"}}
check("give18 received, the take open: straight on to it (no room in between), then our store",
      handled("give18", "Brahma", "Thrifty"), ["receive", "receive", "shop_turn"])
next_swap[0] = None
check("take received: our store on the shop's spot (shop_turn)", handled("take", "Brahma", "AMWF"),
      ["receive", "shop_turn"])
check("the start chain's last give18 received: our store (shop_turn)", handled("give18", "Brahma", "Thrifty", opens=True),
      ["receive", "shop_turn"])
as_("AMWF")
check("take given (the old shop): back to running", handled("take", "Brahma", "AMWF"), ["give"])
as_("Thrifty")
check("give18 given: back to running", handled("give18", "Brahma", "Thrifty"), ["give"])

# the hour mark's relist with three accounts (owner, 2026-10-17: "at most relist once ... make sure we don't lose shop
# spots"): more than RELIST_SOLD rows sold out -> relisted once per shop turn, with any number of listings
_saved = (ms.three, ms.sold_out_rows, ms.open_store, ms._mark_reprice, ms.give_up_shop)
opened, gave = [], []
ms.three = lambda: True
ms.sold_out_rows = lambda hwnd, log=print: 5
ms.open_store = lambda hwnd, log, least: opened.append(least)
ms._mark_reprice = lambda: None
ms.give_up_shop = lambda *a, **k: gave.append(a)
ms._last["relisted"] = False
r1, r2 = ms._relist_check(None, lambda *a: None, lambda: 12), ms._relist_check(None, lambda *a: None, lambda: 12)
check("three accounts: 5 rows sold out -> relisted once, any number of listings (least None); the next hour kept, "
      "never given up", (r1, r2, list(opened), list(gave)), (True, True, [None], []))
ms._last["relisted"] = False   # (a new shop turn: shop_loop resets it)
ms._relist_check(None, lambda *a: None, lambda: 12)
check("a new shop turn may relist once again", list(opened), [None, None])
(ms.three, ms.sold_out_rows, ms.open_store, ms._mark_reprice, ms.give_up_shop) = _saved
check("the store look and the mesos read: one look every 15 min (owner 2026-10-17)", (ms.STORE_LOOK_S, ms.CASH_LOOK_S),
      (900, 900))

# OWNER_DECISIONS 43 (owner, 2026-10-18): three runners, no shop: the poorest running account at or under 100k is the
# pre-shop: the top 18 from the others at once ("pre": nothing opened by it), scraping and buying on, the first free
# store spot seen on entering a room taken; at 50k or an unpayable deal it opens with no second swap
as_("Brahma")
ms._last["couldnt_afford_at"] = 0
pre = {"AMWF": 400_000, "Thrifty": 300_000, "Brahma": 90_000}
def P(m, preshop=None, **k):
    st = S(m, **k)
    st["preshop"] = preshop
    return st
got = start(P(pre))
check("43: Brahma 90k the poorest, no pre-shop yet: the top-18 start chain from the other two, as the pre-shop",
      (got, posted[-1][1].get("pre"), "pre-shop" in posted[-1][1].get("reason", "")),
      (("swap", [("/api/money/start", "Brahma", ["AMWF", "Thrifty"])]), True, True))
check("43: ... at 100k exactly: the same", start(P(dict(pre, Brahma=100_000)))[1][0][0], "/api/money/start")
check("43: ... at 110k: nothing (all scrape)", start(P(dict(pre, Brahma=110_000))), (None, []))
check("43: Thrifty the poorer at 80k: it's the pre-shop, not us", start(P(dict(pre, Thrifty=80_000))), (None, []))
check("43: a pre-shop already (Thrifty, running): nobody else starts one", start(P(pre, preshop="Thrifty")), (None, []))
check("43: ... Thrifty not running: it doesn't hold us back (we start ours)",
      start(P(pre, preshop="Thrifty", run=("AMWF", "Brahma")))[1][0][:2], ("/api/money/start", "Brahma"))
check("43: we're the pre-shop at 80k: nothing more (the rooms do the rest)", start(P(dict(pre, Brahma=80_000), "Brahma")),
      (None, []))
st = P(dict(pre, Brahma=80_000), "Brahma")
st["last_swap"] = {"id": 30, "status": "failed", "receiver": "Brahma", "info": {"mode": "give18", "pre": True}}
check("43: our pre-shop top-18 trade failed, the hour up: tried again", start(st)[1][0][:2], ("/api/money/start", "Brahma"))
st["cooldown_s"] = 1200
check("43: ... within the hour: not yet", start(st), (None, []))
check("43: we're the pre-shop and hit 50k: we open, no second swap (the shop added)",
      start(P(dict(pre, Brahma=45_000), "Brahma")), ("ShopTime", [("/api/money/shop", "Brahma", "add")]))
ms._last["couldnt_afford_at"] = time.time()
check("43: ... or sent an unpayable buy order (after the buy orders): the same",
      start(P(pre, "Brahma")), ("ShopTime", [("/api/money/shop", "Brahma", "add")]))
WAITING[0] = 1
check("43: ... a buy order still waiting: the opening waits for it", start(P(pre, "Brahma")), (None, []))
WAITING[0] = 0
ms._last["couldnt_afford_at"] = 0
WAITING[0] = 1
check("43: a buy order waiting: no pre-shop top 18 yet", start(P(pre)), (None, []))
WAITING[0] = 0
check("43: nobody else running: the pre-shop with what we hold (set on the server, no swap)",
      start(P(pre, run=("Brahma",))), (None, [("/api/money/preshop", "Brahma", "set")]))
check("43: Thrifty at 40k while we're the pre-shop at 80k: Thrifty opens (its own start chain), we ask nothing",
      start(P(dict(pre, Brahma=80_000, Thrifty=40_000), "Brahma")), (None, []))
check("43: a shop already: no pre-shop (the one-shop rules)",
      ms.preshop(dict(P(pre, "Brahma"), shops=["AMWF"])), None)
ms._last["state"] = P(pre, "Brahma")
check("43: preshop_me: we're it", ms.preshop_me(), True)
as_("Thrifty")
check("43: ... not for another account", ms.preshop_me(), False)
as_("Brahma")
ms._last["state"] = None

# OWNER_DECISIONS 44 (owner, 2026-10-18): two shops only on the owner's word (max shops 2, back to 1 by itself); the
# runner low: the richer shop closes and gives it the top 18, the runner takes the poorer shop's spot; its unpayable deals
# to the richer shop
as_("Thrifty")
two = {"AMWF": 300_000, "Brahma": 100_000, "Thrifty": 40_000}
check("44: two shops (AMWF 300k richer, Brahma 100k), Thrifty 40k: the chain AMWF -> Thrifty, then Brahma's spot",
      policy(S(two, ["AMWF", "Brahma"])), ("swap", [("/api/money/chain", "Thrifty", "AMWF", "Brahma")]))
check("44: ... Thrifty at 60k (over 50k): nothing", policy(S(dict(two, Thrifty=60_000), ["AMWF", "Brahma"])), (None, []))
check("44: ... Thrifty 40k but over half the richer's (AMWF 70k, Brahma 60k): nothing",
      policy(S(dict(two, AMWF=70_000, Brahma=60_000), ["AMWF", "Brahma"])), (None, []))
check("44: ... a shop not running (Brahma stopped): nothing (each shop does its step)",
      policy(S(two, ["AMWF", "Brahma"], run=("AMWF", "Thrifty"))), (None, []))
as_("AMWF")
check("44: ... the shops ask nothing themselves", policy(S(two, ["AMWF", "Brahma"])), (None, []))
as_("Thrifty")
check("44: an order Thrifty can't pay with two shops and no other runner: the richer shop that can pay (AMWF)",
      ms.order_to(S(two, ["AMWF", "Brahma"]), cost=150_000), "AMWF")
check("44: ... one only Brahma can't pay but AMWF can: still AMWF; one neither can: nobody",
      (ms.order_to(S(two, ["AMWF", "Brahma"]), cost=200_000), ms.order_to(S(two, ["AMWF", "Brahma"]), cost=400_000)),
      ("AMWF", None))
check("44: ... one shop and the other runner can't pay: still nobody (unchanged: the shop never chases)",
      ms.order_to(S({"AMWF": 900_000, "Thrifty": 50_000, "Brahma": 1_000}, ["AMWF"]), cost=100_000), None)
check("44: max_shops: 1 by default, the server's otherwise", (ms.max_shops({}), ms.max_shops({"max_shops": 2})), (1, 2))
as_("Brahma")

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
