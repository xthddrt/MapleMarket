"""Three money accounts (AMWF, Thrifty, Brahma; owner 2026-10-16, OWNER_DECISIONS 19), the server's part: the top-18
trade between two buyers (central_server.top18_plan), the spot handover (handover_plan: nothing moves), who the shops
are after each (_shops_after: a handover swaps the two, other shops stay; a top-18 trade changes nothing), and the
handover right after the same receiver's top-18 trade needing no hour between (one rotation). Offline: a temp server
folder, a feed file, no game."""
import json
import time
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


def retired(name, got, want):
    """A case of the rules OWNER_DECISIONS 28 replaced (the shop count by mesos, the top-18 trade, the rotation,
    the spot handover by rank): kept as a record, not checked (tests/test_three_runners.py: the rules now)."""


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
check("the giver gives what it holds of those: 3 NX + 14 scrolls; the receiver keeps its NX 1 (in the 18) and gives "
      "back its cheap Scroll 0 (owner: the scraping account gets all the rest)",
      (len(p["giver_gives"]), "NX 1" in names(p["giver_gives"]), p["trade"], names(p["receiver_gives"])),
      (17, False, True, ["Scroll 0"]))
p = cs.top18_plan(recv + [row("deco", 1, 1112100, "Held", 1), row("use", 5, None, "???", 1),
                          row("use", 6, 999999, "Not traded", 2), row("store", None, 401, "Scroll 1", 1),
                          row("deco", 2, 101, "NX 1", 1)], giv, FEED)
check("given back: not held, not unknown, not an item the feed doesn't price, not a store row; a 2nd copy of an NX "
      "in the 18 goes back", names(p["receiver_gives"]), ["NX 1", "Scroll 0"])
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

sid = cs.money_swap({"account": "Brahma", "giver": "Thrifty", "reason": "top 18 first", "mode": "top18", "owner": True,
                     "then": "handover:AMWF"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "stock", "info": {"stock": giv}})
sw = cs.money_step({"swap_id": sid, "account": "Brahma", "step": "stock", "info": {"stock": recv}})["swap"]
check("a top18 swap gets the top-18 plan, its next step kept", (sw["info"]["plan"]["trade"],
      len(sw["info"]["plan"]["giver_gives"]), sw["info"].get("then")), (True, 17, "handover:AMWF"))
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

# review 2026-10-16: a handover only from a shop to a non-shop; a failed handover whose receiver never came (the
# giver's receiver_came False) leaves the receiver out
got = cs.money_swap({"account": "Brahma", "giver": "Thrifty", "reason": "Thrifty isn't a shop", "mode": "handover"})
got2 = cs.money_swap({"account": "AMWF", "giver": "Brahma", "reason": "AMWF is a shop", "mode": "handover"})
check("a handover from a non-shop, or to a shop: refused", (got["swap"], bool(got.get("refused")), got2["swap"],
                                                           bool(got2.get("refused"))), (None, True, None, True))
sid = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "never came", "mode": "handover"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "given 0 all", "info": {"given": [], "receiver_came": False}})
cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "stopped on the way", "status": "failed"})
check("a handover failed, the receiver never came: the giver out, the receiver NOT in", shops_now(), ["Brahma"])
cs.money_shop({"account": "AMWF", "op": "add", "why": "test"})

# owner 2026-10-16 "1B": the top-18 trade before a NEW store ("then": "store") isn't held by the hour; one before a
# rotation ("then": "handover:...") is
cs.SWAP_COOLDOWN_S = 3600
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "rotation", "mode": "top18", "then": "handover:Brahma"})
held = (got["swap"], got.get("cooldown_s", 0) > 0)
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "new store", "mode": "top18", "then": "store"})
check("within the hour: a top-18 before a rotation held, before a new store not", (held, got["swap"] is not None),
      ((None, True), True))
cs.money_step({"swap_id": got["swap"]["id"], "account": "Thrifty", "step": "x", "status": "failed"})
cs.SWAP_COOLDOWN_S = 0
import money_swap as _ms  # noqa: E402
check("owner 2B: a handover on every floor, the top too",
      (_ms._handover({"dot": [60, 20], "sign_y": 5}), _ms._handover({"dot": [60, 80], "sign_y": 548}), _ms._handover(None)),
      (True, True, False))

# ---- the client's decisions (money_swap), three accounts: the server calls stubbed
cfgp = os.path.join(TMP, "cfg.json")
json.dump({"machine": "mac", "server": "http://127.0.0.1:9", "token": "t"}, open(cfgp, "w"))
import sync_client  # noqa: E402
sync_client.CONFIG = cfgp
import money_swap as ms  # noqa: E402
ms.ACCOUNTS = ms.ACCOUNTS_THREE
ms._alert = lambda msg, kind="": None
posted = []
ms._post = lambda path, body, retry=True: posted.append((path, body)) or (
    {"swap": {"id": 7, "receiver": body.get("account"), "giver": body.get("giver"), "info": {"mode": body.get("mode")}}}
    if path == "/api/money/swap" else {})


def S3(m, shops=(), last=None, run=("AMWF", "Thrifty", "Brahma"), listings=99):
    return {"shops": list(shops), "accounts": {a: {"age_s": 5 if a in run else 9999} for a in m},
            "worth": {"accounts": {a: {"mesos": v, "mesos_known": True} for a, v in m.items()}, "listings": listings},
            "cooldown_s": 0, "last_swap": last, "now": "2026-10-16T20:30:00Z"}


def as_(acct):
    ms._cfg = lambda: {"account": acct}


def policy(st):
    posted.clear()
    try:
        sw = ms._policy_three(st, lambda *a: None)
        return ("swap", sw and sw["info"]["mode"], posted[-1][1].get("giver") if posted else None)
    except ms.ShopTime:
        return ("ShopTime", posted[-1][1].get("op") if posted else None, None)


as_("Brahma")
check("three: the shop count by all three's mesos: 1.35M+ none, 450k+ one, 150k+ two, under three",
      [ms.target_shops(S3({"AMWF": t, "Thrifty": 0, "Brahma": 0}))[0]
       for t in (1_350_000, 1_349_999, 450_000, 449_999, 150_000, 149_999)], [0, 1, 1, 2, 2, 3])
check("three: a 2nd store only with ~36 listings in the stocks (unknown: one); the 3rd store no guard",
      [ms.target_shops(S3({"AMWF": t, "Thrifty": 0, "Brahma": 0}, listings=n))[0]
       for t, n in ((300_000, 36), (300_000, 35), (300_000, None), (100_000, 5))], [2, 1, 1, 3])
TOP18 = {"receiver": "Brahma", "status": "done", "info": {"mode": "top18"}, "done_at": "2026-10-16T20:20:00Z"}
retired("one shop (AMWF 400k), Brahma 0, Thrifty 128k: Brahma asks the top 18 from Thrifty first",
      policy(S3({"AMWF": 400_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"])), ("swap", "top18", "Thrifty"))
retired("... its top-18 trade just done: the handover with AMWF",
      policy(S3({"AMWF": 400_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"], TOP18)), ("swap", "handover", "AMWF"))
retired("... the top-18 trade over 30 min ago: the top 18 again",
      policy(S3({"AMWF": 400_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"],
                dict(TOP18, done_at="2026-10-16T19:50:00Z"))), ("swap", "top18", "Thrifty"))
retired("Thrifty not running: straight to the handover",
      policy(S3({"AMWF": 400_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"], run=("AMWF", "Brahma"))),
      ("swap", "handover", "AMWF"))
retired("the richest shop has no more than us: no swap",
      policy(S3({"AMWF": 50_000, "Thrifty": 420_000, "Brahma": 60_000}, ["AMWF"])), ("swap", None, None))
retired("two shops (AMWF 300k, Thrifty 90k): Brahma swaps in for the richer one (AMWF), no other buyer, no top 18",
      policy(S3({"AMWF": 300_000, "Thrifty": 90_000, "Brahma": 10_000}, ["AMWF", "Thrifty"])), ("swap", "handover", "AMWF"))
def with_notes(st, notes):
    for a, n in notes.items():
        st["accounts"][a]["note"] = n
    return st


check("spot rank: the rock (by the portal) 1, bottom/middle 2, top or not known 3; then room, then channel",
      [ms.spot_rank({"accounts": {"A": {"note": n}}}, "A") for n in (
          "store open: channel 15 room 9 floor rock", "store open: channel 3 room 8 floor middle",
          "store open: channel 14 room 7 floor top", "store open: channel 14 room 7", "store open")],
      [(1, 9, 15), (2, 8, 3), (3, 7, 14), (3, 7, 14), (9, 99, 99)])
two = {"AMWF": 200_000, "Thrifty": 190_000, "Brahma": 10_000}   # (400k: two shops wanted, two open)
retired("two shops richer than us: the better spot wins (Thrifty on the rock beats AMWF on the top floor, though AMWF "
      "has more mesos)", policy(with_notes(S3(two, ["AMWF", "Thrifty"]), {
          "AMWF": "store open: channel 14 room 7 floor top", "Thrifty": "store open: channel 15 room 9 floor rock"})),
      ("swap", "handover", "Thrifty"))
retired("same tier: the smaller room wins (room 8 over room 10)", policy(with_notes(S3(two, ["AMWF", "Thrifty"]), {
          "AMWF": "store open: channel 3 room 10 floor middle", "Thrifty": "store open: channel 18 room 8 floor bottom"})),
      ("swap", "handover", "Thrifty"))
retired("same tier and room: the lower channel wins", policy(with_notes(S3(two, ["AMWF", "Thrifty"]), {
          "AMWF": "store open: channel 3 room 9 floor rock", "Thrifty": "store open: channel 15 room 9 floor rock"})),
      ("swap", "handover", "AMWF"))
retired("the better spot's shop has no more mesos than us: only richer shops count (AMWF's top floor then)",
      policy(with_notes(S3({"AMWF": 300_000, "Thrifty": 5_000, "Brahma": 10_000}, ["AMWF", "Thrifty"]), {
          "AMWF": "store open: channel 14 room 7 floor top", "Thrifty": "store open: channel 15 room 9 floor rock"})),
      ("swap", "handover", "AMWF"))
import store  # noqa: E402
spot_file = os.path.join(TMP, "last_spot.json")
store.LAST_SPOT = spot_file
store.store_location = lambda: (15, 9)
json.dump({"channel": 15, "room": 9, "sign_y": 455, "dot": [65.5, 72.5]}, open(spot_file, "w"))
n1 = ms._store_note()
json.dump({"channel": 14, "room": 7, "sign_y": None, "dot": [65.5, 44.5]}, open(spot_file, "w"))
store.store_location = lambda: (14, 7)
n2 = ms._store_note()
json.dump({"channel": 3, "room": 7, "sign_y": 455, "dot": [65.5, 72.5]}, open(spot_file, "w"))
n3 = ms._store_note()
json.dump({"channel": 14, "room": 7, "sign_y": 463, "dot": None}, open(spot_file, "w"))
check("no dot, a sign height a few px off a floor's (the name tag's y): that floor",
      ms._store_note(), "store open: channel 14 room 7 floor rock")
check("the shop's note carries its floor (the spot it opened on; from the dot when the floor isn't saved; another "
      "store's spot: no floor)", (n1, n2, n3), ("store open: channel 15 room 9 floor rock",
                                                 "store open: channel 14 room 7 floor top", "store open: channel 14 room 7"))
retired("our mesos 100k or more: nothing",
      policy(S3({"AMWF": 400_000, "Thrifty": 0, "Brahma": 100_000}, ["AMWF"])), ("swap", None, None))
retired("more shops wanted (318k: two), Brahma the poorest buyer: the top 18 from Thrifty first",
      policy(S3({"AMWF": 190_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"])), ("swap", "top18", "Thrifty"))
retired("... then its own store (op add, ShopTime)",
      policy(S3({"AMWF": 190_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"], TOP18)), ("ShopTime", "add", None))
unknown = S3({"AMWF": 190_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"])
unknown["worth"]["accounts"]["Thrifty"]["mesos_known"] = False   # (a top-18 giver's mesos aren't known right after it)
retired("top-18 trade done with its next step 'store': the store at once, though a giver's mesos aren't known",
      policy(dict(unknown, last_swap=dict(TOP18, info={"mode": "top18", "then": "store"}))), ("ShopTime", "add", None))
retired("... 'handover:AMWF': the handover with AMWF at once",
      policy(dict(unknown, last_swap=dict(TOP18, info={"mode": "top18", "then": "handover:AMWF"}))),
      ("swap", "handover", "AMWF"))
retired("... no next step kept (an older swap) and a mesos unknown: nothing yet", policy(dict(unknown, last_swap=TOP18)),
      ("swap", None, None))
retired("the top-18 request carries its next step",
      (policy(S3({"AMWF": 190_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"])), posted[-1][1].get("then"),
       policy(S3({"AMWF": 400_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"])), posted[-1][1].get("then")),
      (("swap", "top18", "Thrifty"), "store", ("swap", "top18", "Thrifty"), "handover:AMWF"))
as_("Thrifty")
retired("more shops wanted, Thrifty not the poorest buyer: nothing",
      policy(S3({"AMWF": 190_000, "Thrifty": 128_000, "Brahma": 0}, ["AMWF"])), ("swap", None, None))
retired("fewer shops wanted than open: nothing for a buyer",
      policy(S3({"AMWF": 900_000, "Thrifty": 50_000, "Brahma": 0}, ["AMWF", "Brahma"])), ("swap", None, None))
st = S3({"AMWF": 900_000, "Thrifty": 50_000, "Brahma": 10_000}, ["AMWF", "Thrifty"])
as_("AMWF")
d_amwf = ms._hour_decision(st)[0]
as_("Thrifty")
retired("hourly, fewer shops wanted: the richest shop closes (AMWF), the other stays; no rotation",
      (d_amwf, ms._hour_decision(st)[0], ms._hour_decision(S3({"AMWF": 300_000, "Thrifty": 5_000, "Brahma": 0},
                                                               ["Thrifty"]))[0]), ("close", None, None))
st = {"shops": ["AMWF", "Brahma"], "accounts": {"AMWF": {"note": "store open: channel 14 room 7"},
                                                "Brahma": {"note": "store open: channel 3 room 9"}}}
check("the stores to avoid: every other shop's", sorted(ms.other_stores(st)), [(3, 9), (14, 7)])

# buy orders we can't pay: to the other running account with the most mesos that can pay and hasn't passed it
as_("Brahma")
st = {"shops": ["Brahma"], "accounts": {"AMWF": {"age_s": 5, "mesos": 190_000, "machine": "desk2"},
                                        "Thrifty": {"age_s": 5, "mesos": 128_000, "machine": "desk1"},
                                        "Brahma": {"age_s": 5, "mesos": 0, "machine": "mac"}}}
check("an order Brahma can't pay: the richest other that can (AMWF); 150k: AMWF; 200k: nobody; AMWF passed: Thrifty",
      (ms.order_to(st, 50_000), ms.order_to(st, 150_000), ms.order_to(st, 200_000), ms.order_to(st, 50_000, {"desk2"})),
      ("AMWF", "AMWF", None, "Thrifty"))
check("...not running: not handed to it", ms.order_to(dict(st, accounts={**st["accounts"], "AMWF": {
    "age_s": 9999, "mesos": 190_000, "machine": "desk2"}}), 50_000), "Thrifty")
check("passed_by read from the order", ms.passed_by({"passed_by": '["desk1", "mac"]'}), {"desk1", "mac"})

# the server: an order passed on goes open again for the next account while that one hasn't passed it
for a, mch in (("AMWF", "desk2"), ("Thrifty", "desk1"), ("Brahma", "mac")):
    cs.money_beat({"account": a, "machine": mch, "role": "buyer", "mesos": 1})
oid = cs.post_orders({"orders": [{"machine": "desk1", "channel": 1, "room": 1, "seller": "X", "slot": 1, "item_id": 400,
                                  "item_name": "Scroll 0", "price": 1, "bundle_size": 1, "units": 1}]})["ids"][0]
st_of = lambda: cs.OPS.execute("SELECT status, for_account, passed_by FROM buy_orders WHERE id = ?", (oid,)).fetchone()
cs.order_results({"machine": "mac", "results": [{"id": oid, "result": "can't", "pass": True, "to_account": "AMWF"}]})
r1 = st_of()
cs.order_results({"machine": "desk2", "results": [{"id": oid, "result": "can't", "pass": True, "to_account": "Thrifty"}]})
r2 = st_of()
cs.order_results({"machine": "desk1", "results": [{"id": oid, "result": "can't", "pass": True, "to_account": "AMWF"}]})
r3 = st_of()
check("passed on: open for AMWF; AMWF passes: open for Thrifty (3 accounts); Thrifty back to AMWF (passed): not again",
      ((r1[0], r1[1]), (r2[0], r2[1]), r3[0]), (("open", "AMWF"), ("open", "Thrifty"), "claimed"))

# a shop due its 12-hour client restart: a buyer keeps its spot first (owner, 2026-10-16)
as_("AMWF")
saved_state = ms.state
def refresh_case(st, asked=0.0):
    posted.clear()
    ms._last["refresh_swap_at"] = asked
    ms.state = lambda max_age_s=1.0: st
    got = ms._refresh_handover(lambda *a: None)
    body = posted[-1][1] if posted else {}
    return (got, body.get("mode"), body.get("account"), body.get("giver"), body.get("then"), body.get("owner"))
two_buyers = S3({"AMWF": 100_000, "Thrifty": 60_000, "Brahma": 20_000}, ["AMWF"])
check("refresh, two buyers: the poorer (Brahma) takes the top 18 from Thrifty, then our spot; no hour between",
      refresh_case(two_buyers), (True, "top18", "Brahma", "Thrifty", "handover:AMWF", True))
check("refresh, one buyer running: the handover with it straight away",
      refresh_case(S3({"AMWF": 100_000, "Thrifty": 60_000, "Brahma": 20_000}, ["AMWF"], run=("AMWF", "Thrifty"))),
      (True, "handover", "Thrifty", "AMWF", None, True))
check("refresh, no buyer: as before (the store closes, the client restarts)",
      refresh_case(S3({"AMWF": 100_000, "Thrifty": 60_000, "Brahma": 20_000}, ["AMWF", "Thrifty", "Brahma"])),
      (False, None, None, None, None, None))
check("refresh, asked 10 min ago: still waiting for it (nothing asked again)",
      refresh_case(two_buyers, time.time() - 600), (True, None, None, None, None, None))
check("refresh, asked 31 min ago and nothing came of it: as before",
      refresh_case(two_buyers, time.time() - 31 * 60), (False, None, None, None, None, None))
ms.state = saved_state
ms._last["refresh_swap_at"] = 0

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
