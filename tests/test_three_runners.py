"""Three runners, one shop (owner 2026-10-17, OWNER_DECISIONS 28): the server's part, the top 18 by liquidation value
(central_server.liquidation_top, units x r(fair) x fair), the chain's four plans (give18, hold, shop18, take), the chain
itself (money_chain: step 1 opened, each next step opened as the one before is done, a failed step ends it) and who
the shops are after each step; the client's part, who starts the chain (money_swap._policy_three: a runner at most
half the shop's mesos and at most 50k, the poorer such runner R1, only R1 asks), buy orders never to the shop
(order_to), one shop at the hour mark (_hour_decision) and each chain step's side (handle). Offline: a temp server
folder, a feed file, no game. Prints each case and ends with "FAILURES: n"."""
import json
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

# ---- r(fair), the liquidation value, the top N
check("r at an anchor / below the first / above the last / halfway on log fair",
      [round(cs._factor_r(META, "nx", f), 6) for f in (100_000, 1_000, 5_000_000, 31_622.7766)],
      [0.8, 0.5, 1.0, 0.65])
check("no factors: r None (the value is the fair alone)", (cs._factor_r({}, "nx", 50_000), cs._factor_r(None, "nx", 1)),
      (None, None))
top = cs.liquidation_top({"receiver": [row("use", 0, 12, "Scroll B", 30)],
                          "giver": [row("use", 0, 12, "Scroll B", 50), row("use", 1, 11, "Scroll A", 2),
                                    row("deco", 0, 2, "NX mid", 1), row("deco", 1, 3, "NX small", 1)]}, FEED, META)
check("value = units x r(fair) x fair; a scroll's units on every side together (80 x 0.5 x 10k = 400k first)",
      [(c[1], round(c[0])) for c in top], [(12, 400_000), (11, 160_000), (2, 80_000), (3, 5_000)])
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
check("give18 (R2 -> R1): the top 3 of all three stocks are NX big (the shop's, 1M), Scroll A (3 x 80k), NX mid (80k; "
      "above Scroll B's 15 x 5k): R2 gives Scroll A and NX mid, not its NX small",
      ([nm[t["item_id"]] for t in p["top"]], names(p["giver_gives"]), p["receiver_gives"], p["trade"], p["listings"]),
      (["NX big", "Scroll A", "NX mid"], ["NX mid", "Scroll A"], [], True, []))
p = cs.give18_plan(R1, R2, FEED, slots=18, shop_stock=SHOP, meta=META)
check("give18 with room for all: R2 gives everything of its in the top (an NX the receiver holds stays: its copy)",
      names(p["giver_gives"]), ["NX mid", "Scroll A"])
p = cs.shop18_plan(R1 + [row("use", 1, 11, "Scroll A", 3)], SHOP, FEED, slots=3, meta=META)
check("shop18 (old shop -> R1): the old shop's items in the top 3 of its and R1's stock: NX big (a store row: it was "
      "listed) and its Scroll B stack; nothing back",
      (names(p["giver_gives"]), p["receiver_gives"]), (["NX big", "Scroll B"], []))
p = cs.hold_plan(R2, SHOP, FEED, meta=META)
check("hold (shop -> R2): nothing moves, nothing listed", (p["trade"], p["giver_gives"], p["receiver_gives"],
                                                            p["listings"], p.get("hold")), (False, [], [], [], True))
p = cs.take_plan(R1 + R2, R2, FEED, slots=2, meta=META)
check("take (R2 -> R1): nothing moves; R1 lists the top 2 of its own stock (Scroll A 240k, NX mid 80k; not Scroll B 50k)",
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
cs._latest_stock = lambda a: seen_shop.append(a) or SHOP
cs.money_shop({"account": "AMWF", "op": "set", "why": "test"})

ask = {"r1": "Brahma", "r2": "Thrifty", "shop": "AMWF", "reason": "Brahma low"}
try:
    cs.money_chain({**ask, "r2": "Brahma"})
    same = "no error"
except ValueError:
    same = "ValueError"
check("a chain needs three different accounts", same, "ValueError")
got = cs.money_chain({**ask, "shop": "Thrifty", "r2": "AMWF"})
check("refused: the shop named isn't the shop (or a runner is one)", (got["swap"], bool(got.get("refused"))), (None, True))

got = cs.money_chain(ask)
sw = got["swap"]
info = sw["info"]
check("step 1 opened: give18, R1 receives from R2; the steps after it kept; chain_id its own id",
      (got["created"], info["mode"], sw["receiver"], sw["giver"], [s["mode"] for s in info["chain"]],
       info["chain_id"] == sw["id"]),
      (True, "give18", "Brahma", "Thrifty", ["hold", "shop18", "take"], True))
check("asked again while it's open: the open swap back, nothing new",
      (cs.money_chain(ask)["created"], cs.money_chain(ask)["swap"]["id"]), (False, sw["id"]))


def run_step(sw, receiver_stock, giver_stock, status="done"):
    cs.money_step({"swap_id": sw["id"], "account": sw["giver"], "step": "stock", "info": {"stock": giver_stock}})
    done = cs.money_step({"swap_id": sw["id"], "account": sw["receiver"], "step": "stock",
                          "info": {"stock": receiver_stock}})["swap"]
    cs.money_step({"swap_id": sw["id"], "account": sw["receiver"], "step": "x", "status": status})
    return done, cs.money_state(cs.MONEY).get("swap")


done, nxt = run_step(sw, R1, R2)
check("step 1's plan: liquidation value with the feed's factors, the shop's latest stock counted",
      (list(seen_shop), names(done["info"]["plan"]["giver_gives"])), (["AMWF"], ["NX mid", "Scroll A"]))
check("step 1 done: the shops as they were; step 2 opened at once (hold: R2 receives from the shop; no hour between)",
      (shops_now(), nxt and (nxt["info"]["mode"], nxt["receiver"], nxt["giver"], nxt["info"]["chain_step"],
                             nxt["info"]["chain_id"])),
      (["AMWF"], ("hold", "Thrifty", "AMWF", 2, sw["id"])))
done, nxt = run_step(nxt, R2, SHOP)
check("step 2 done: the old shop out, R2 the shop (it holds the spot); step 3 opened (shop18: old shop -> R1)",
      (shops_now(), done["info"]["plan"]["trade"], nxt and (nxt["info"]["mode"], nxt["receiver"], nxt["giver"])),
      (["Thrifty"], False, ("shop18", "Brahma", "AMWF")))
done, nxt = run_step(nxt, R1, SHOP)
check("step 3 done: R2 still the shop; step 4 opened (take: R2 -> R1)",
      (shops_now(), nxt and (nxt["info"]["mode"], nxt["receiver"], nxt["giver"], nxt["info"]["chain"])),
      (["Thrifty"], ("take", "Brahma", "Thrifty", [])))
done, nxt = run_step(nxt, R1, R2)
check("step 4 done: R1 the one shop, the chain over (nothing opened)", (shops_now(), nxt), (["Brahma"], None))
check("each step's swap says which step of which chain",
      [r[0] for r in cs.MONEY.execute("SELECT reason FROM swaps ORDER BY id").fetchall()][-4:],
      [f"Brahma low [step {i}: {m}]" for i, m in enumerate(("give18", "hold", "shop18", "take"), 1)])

got = cs.money_chain({"r1": "AMWF", "r2": "Thrifty", "shop": "Brahma", "reason": "again"})
_, nxt = run_step(got["swap"], R1, R2, status="failed")
check("a failed step ends the chain: nothing opened, the shops as they were", (nxt, shops_now()), (None, ["Brahma"]))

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
    return {}


ms._post = fake_post
MACH = {"AMWF": "desk2", "Thrifty": "desk1", "Brahma": "mac"}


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
check("the other runner not running: nothing", policy(S(low, ["AMWF"], run=("AMWF", "Brahma"))), (None, []))
check("a swap open: nothing", policy(S(low, ["AMWF"], swap={"id": 3, "receiver": "AMWF", "giver": "Thrifty"})),
      (None, []))
check("two shops (left from before): nothing here", policy(S(low, ["AMWF", "Thrifty"])), (None, []))
check("no shop: the poorest running account (us) opens one", policy(S(low)),
      ("ShopTime", [("/api/money/shop", "Brahma", "add")]))
as_("Thrifty")
check("no shop: not the poorest, nothing", policy(S(low)), (None, []))
check("no shop, the poorest not running: the poorest running one opens",
      policy(S(low, run=("AMWF", "Thrifty"))), ("ShopTime", [("/api/money/shop", "Thrifty", "add")]))

# buy orders: never to the shop; between the runners, the one with the most mesos
as_("Brahma")
check("an order we can't pay: to the other runner, never the shop (richer)",
      ms.order_to(S({"AMWF": 900_000, "Thrifty": 200_000, "Brahma": 1_000}, ["AMWF"]), cost=100_000), "Thrifty")
check("the other runner can't pay it either: nobody (the shop never chases)",
      ms.order_to(S({"AMWF": 900_000, "Thrifty": 50_000, "Brahma": 1_000}, ["AMWF"]), cost=100_000), None)
check("no shop: the richer of the other two", ms.order_to(S({"AMWF": 900_000, "Thrifty": 200_000, "Brahma": 1_000}),
                                                          cost=100_000), "AMWF")

# the hour mark: one shop at all times
as_("AMWF")
check("the one shop at its hour: it stays", ms._hour_decision(S(low, ["AMWF"]))[0], None)
check("two shops, we have the more mesos: we close", ms._hour_decision(S(low, ["AMWF", "Thrifty"]))[0], "close")
as_("Thrifty")
check("two shops, the other has more: we stay", ms._hour_decision(S(low, ["AMWF", "Thrifty"]))[0], None)

# each chain step's side (handle): give / receive, then what next
calls = []
ms.give = lambda hwnd, sw, log: calls.append("give")
ms.receive = lambda hwnd, sw, log: calls.append("receive")
ms.shop_turn = lambda hwnd, log: calls.append("shop_turn")
ms.hold_loop = lambda hwnd, log: calls.append("hold_loop")
ms.HOLDING = os.path.join(TMP, "holding.json")


def handled(mode, receiver, giver, holding=False):
    calls.clear()
    if holding:
        open(ms.HOLDING, "w").write("{}")
    elif os.path.exists(ms.HOLDING):
        os.remove(ms.HOLDING)
    ms.handle({"id": 1, "receiver": receiver, "giver": giver, "both_shops": False, "info": {"mode": mode}}, None,
              lambda *a: None)
    return calls[:], os.path.exists(ms.HOLDING)


as_("Brahma")
check("give18 / shop18 received: back to running (the next step comes)",
      (handled("give18", "Brahma", "Thrifty"), handled("shop18", "Brahma", "AMWF")),
      ((["receive"], False), (["receive"], False)))
check("take received: R1's store (shop_turn)", handled("take", "Brahma", "Thrifty"), (["receive", "shop_turn"], False))
as_("Thrifty")
check("hold received (the spot set up): we hold it (hold_loop)", handled("hold", "Thrifty", "AMWF", holding=True),
      (["receive", "hold_loop"], True))
check("take given: our held store gone, the hold note removed, back to running",
      handled("take", "Brahma", "Thrifty", holding=True), (["give"], False))
check("give18 given: back to running", handled("give18", "Brahma", "Thrifty"), (["give"], False))

# a restart while holding: the runner goes straight back to holding
ms.state = lambda max_age_s=1.0: S(low, ["Thrifty"])
calls.clear()
open(ms.HOLDING, "w").write("{}")
ms.run_turn(None, lambda *a: None)
check("run_turn as the shop with the hold note: hold_loop (never a store opened over the held one)", calls, ["hold_loop"])
os.remove(ms.HOLDING)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
