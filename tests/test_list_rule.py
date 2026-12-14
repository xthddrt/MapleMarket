"""The stores' list price (list_rule.py; owner, 2026-12-09, late: "you list at fair. so no more list above fair to the
lowest offer thing. just sell at fair. OR if there is offer in the last 30min less than fair, sell at fair * .975";
OWNER_DECISIONS 118): the rule and its edges, store.plan's price in each mode ("on" since then: the rule's; "log": at fair,
the rule's price only recorded), equipment by its identical copies, what the store asks the server (store.list_lows)
through the server's real store (low_offers.Store), and the set-up's record. Steely is sold again with no rule of its own
(owner, 2026-12-09: "ok lets remove steelies from our no trade list"; OWNER_DECISIONS 114, 115).
Made-up stock and offers. Prints each case and ends with "FAILURES: n"."""
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import list_rule  # noqa: E402
import low_offers  # noqa: E402
import store  # noqa: E402
import trade_items  # noqa: E402

checks = []
T = list_rule.target
plain = lambda f: int(f)   # noqa: E731  (no rounding: the steps alone)

# ---- the steps
U = "2.5% under fair: another seller's offer under fair in the 30 minutes"
U5 = "5% under fair: another seller's offer 5% or more under fair in the 30 minutes"
checks.append(("an offer under fair but not 2.5% under in the 30 minutes: 0.975 x fair, at any price (no 300k step any more)",
               (T(1_000_000, 999_999), T(40_000, 39_500), T(1_000_000, 975_000)), ((975_000.0, U), (39_000.0, U), (975_000.0, U))))
checks.append(("an offer 5% or more under fair: 0.95 x fair, never lower (owner, 2026-12-10: \"up to 5% discount\")",
               (T(1_000_000, 950_000), T(40_000, 1), T(15_000_000, 14_000_000)[0]), ((950_000.0, U5), (38_000.0, U5), 14_250_000.0)))
checks.append(("an offer 2.5% to 5% under fair: at that offer",
               T(1_000_000, 960_000), (960_000, "4.0% under fair: at another seller's offer in the 30 minutes")))
checks.append(("an offer at fair or above it: fair, never above (no more listing toward a higher offer)",
               (T(1_000_000, 1_000_000), T(1_000_000, 5_000_000)[0], T(300_000, 360_000)[0]),
               ((1_000_000, "fair: no other offer under it"), 1_000_000, 300_000)))
checks.append(("no offer read: fair", (T(500_000, None), T(2_000_000, 0)[0]), ((500_000, "fair: no other offer read in the 30 minutes"), 2_000_000)))
checks.append(("no fair: nothing", T(0, 500_000)[0], 0))

# ---- a listing's quote: the server's numbers, the rounding
r3 = store.sell_price
q = list_rule.quote(15_000_000, {"30": [14_000_000.0, 2], "60": [13_000_000.0, 5]}, r3)
checks.append(("the 30-minute number is the one used (6.7% under: 0.95 x fair), rounded down to 3 digits then 9s",
               (q["at_fair"], q["rule"], q["low"], q["step"]), (14_999_999, 14_199_999, 14_000_000.0, U5)))
checks.append(("only the 60-minute number under fair: fair", list_rule.quote(15_000_000, {"30": None, "60": [1e6, 1]}, r3)["rule"], 14_999_999))
checks.append(("no answer from the server (None): the price at fair", list_rule.quote(15_000_000, None, r3)["rule"], 14_999_999))

# ---- store.plan in each mode
STEELY, SCROLL, CHEAP, HAT = 2070005, 2040804, 2040805, 1002000
store.STORE_LOCATION = os.path.join(tempfile.mkdtemp(), "store_location.json")
store._live_factors = lambda: None
store.traded_names = lambda: {"Steely Throwing Knives": STEELY, "Dear Scroll": SCROLL, "Cheap Scroll": CHEAP}
store.SELL_NX = True
store.REVIEW_FAIR = float("inf")   # (the 15M Steely set listed here: the 2.5M review hold has its own checks, test_store_plan)
feed = {STEELY: {"item_id": STEELY, "fair": 15_000_000}, SCROLL: {"item_id": SCROLL, "fair": 500_000},
        CHEAP: {"item_id": CHEAP, "fair": 50_000}}
inv = {"use": [{"slot": 0, "name": "Steely Throwing Knives", "count": 1, "why": "ok", "item_id": STEELY},
               {"slot": 1, "name": "Dear Scroll", "count": 2, "why": "ok", "item_id": SCROLL},
               {"slot": 2, "name": "Cheap Scroll", "count": 3, "why": "ok", "item_id": CHEAP}]}
buys = [{"outcome": "bought", "item_id": i, "units": 3, "cost": 300_000} for i in (STEELY, SCROLL, CHEAP)]
lows = {str(STEELY): {"30": [15_555_555.0, 2], "60": [15_555_555.0, 2]},
        str(SCROLL): {"30": [560_000.0, 1], "60": [560_000.0, 1]},
        str(CHEAP): {"30": [80_000.0, 4], "60": [80_000.0, 4]}}


def prices(lows=None, mode="log"):
    real, list_rule.MODE = list_rule.MODE, mode
    try:
        chosen, notes = store.plan(inv, feed, buys, lows=lows)
    finally:
        list_rule.MODE = real
    return {e["item_id"]: (e["price"], (e["rule"] or {}).get("rule")) for e in chosen}, notes


# Steely sold again (owner, 2026-12-09: "ok lets remove steelies from our no trade list"; OWNER_DECISIONS 114): no star
# on the hold list; the server's copy has the same ids; the plan lists it, by this rule
_src = open(os.path.join(ROOT, "central_server.py"), encoding="utf-8").read()
_server = {int(n) for n in re.findall(r"\d+", re.search(r"^HOLD_IDS = \{([^}]*)\}", _src, re.M).group(1))}
checks.append(("Steely sold again (OWNER_DECISIONS 114): no star on the hold list; central_server.HOLD_IDS has the same ids",
               ([i for i in trade_items.HOLD_IDS if i // 10000 == 207], _server == set(trade_items.HOLD_IDS)), ([], True)))
got, notes = prices(lows, "on")
checks.append(("the plan lists Steely, with no hold note",
               (STEELY in got, [n for n in notes if "Steely" in n]), (True, [])))

checks.append(("on, every lowest offer above fair: every price at fair, Steely too (no item has a rule of its own)",
               prices(lows, "on")[0], {STEELY: (14_999_999, 14_999_999), SCROLL: (499_999, 499_999), CHEAP: (49_999, 49_999)}))
under = {str(STEELY): {"30": [14_000_000.0, 1]}, str(SCROLL): {"30": [450_000.0, 1]}, str(CHEAP): {"30": [50_000.0, 3]}}
checks.append(("on, offers 5%+ under fair: 0.95 x fair; one level with fair: fair",
               prices(under, "on")[0], {STEELY: (14_199_999, 14_199_999), SCROLL: (474_999, 474_999), CHEAP: (49_999, 49_999)}))
checks.append(("log: every price at fair, the rule's price kept beside it",
               prices(under, "log")[0], {STEELY: (14_999_999, 14_199_999), SCROLL: (499_999, 474_999), CHEAP: (49_999, 49_999)}))
checks.append(("on, the server gave no answer (no lows): every price at fair, nothing worked out",
               prices(None, "on")[0], {STEELY: (14_999_999, None), SCROLL: (499_999, None), CHEAP: (49_999, None)}))
checks.append(("on, an answer without this key's offer: at fair",
               prices({}, "on")[0], {STEELY: (14_999_999, 14_999_999), SCROLL: (499_999, 499_999), CHEAP: (49_999, 49_999)}))
checks.append(("off: at fair, nothing worked out even with numbers", prices(under, "off")[0],
               {STEELY: (14_999_999, None), SCROLL: (499_999, None), CHEAP: (49_999, None)}))
got, notes = prices({str(STEELY): "junk", str(SCROLL): {"30": ["x", 1]}, str(CHEAP): {"30": [40_000.0, 4]}}, "on")
checks.append(("on, numbers that are no numbers: those listings at fair with a note, the others by the rule, the plan whole",
               (got, sorted(n for n in notes if "list rule" in n)),
               ({STEELY: (14_999_999, None), SCROLL: (499_999, None), CHEAP: (47_499, 47_499)},
                ["Dear Scroll: the list rule gave no price (TypeError): listed at fair",
                 "Steely Throwing Knives: the list rule gave no price (AttributeError): listed at fair"])))
real, list_rule.MODE = list_rule.MODE, "on"
chosen, _ = store.plan(inv, feed, buys, lows=under)
list_rule.MODE = real
e = next(x for x in chosen if x["item_id"] == SCROLL)
checks.append(("on: mesos back and profit are counted on the price listed", (e["proceeds"], e["profit"]),
               (round(2 * 474_999 * 0.97), round(2 * (474_999 * 0.97 - 100_000)))))

# ---- NX always at fair, whatever another seller offers (owner, 2026-12-11: "ok for nx lets remove that 2.5% discount
#      thing if there is a lower offer"; OWNER_DECISIONS 195); stars (Steely, above) keep the rule
checks.append(("NX: at fair with an offer 2.5% under, 4% under or 24% under fair (the step says why)",
               [list_rule.quote(85_524, {"30": [lo, 9]}, r3, nx=True)["rule"] for lo in (84_999.0, 82_000.0, 65_000.0)]
               + [list_rule.target(85_524, 65_000.0, nx=True)[1]],
               [85_499, 85_499, 85_499, "fair: NX lists at fair, whatever another seller offers"]))
JACKET, COUPON = 1047138, 2430045
store.traded_names = lambda: {"Steely Throwing Knives": STEELY, "Dear Scroll": SCROLL, "Cheap Scroll": CHEAP,
                              "Pink Wool Jacket": JACKET, "Mystery Palette Exchange Coupon": COUPON}
nxfeed = {**feed, JACKET: {"item_id": JACKET, "fair": 85_524}, COUPON: {"item_id": COUPON, "fair": 428_570}}
nxinv = dict(inv, deco=[{"slot": 0, "name": "Pink Wool Jacket", "count": 1, "why": "ok", "item_id": JACKET}])
nxinv["use"] = inv["use"] + [{"slot": 3, "name": "Mystery Palette Exchange Coupon", "count": 1, "why": "ok", "item_id": COUPON}]
nxunder = {**under, str(JACKET): {"30": [65_000.0, 14]}, str(COUPON): {"30": [400_000.0, 3]}}
real, list_rule.MODE = list_rule.MODE, "on"
chosen, _ = store.plan(nxinv, nxfeed, buys, lows=nxunder)
list_rule.MODE = real
got = {e["item_id"]: e["price"] for e in chosen}
checks.append(("the plan, on, offers 5%+ under fair: the NX piece and the palette coupon at fair, Steely and the scroll 0.95 x fair",
               {i: got.get(i) for i in (JACKET, COUPON, STEELY, SCROLL)},
               {JACKET: 85_499, COUPON: 427_999, STEELY: 14_199_999, SCROLL: 474_999}))
store.traded_names = lambda: {"Steely Throwing Knives": STEELY, "Dear Scroll": SCROLL, "Cheap Scroll": CHEAP}

# ---- equipment: the copy's own price as fair, identical copies only
_real_equip = (store.equip_fair, store._copy_key)   # (the real ones: checked on a real table below)
store.equip_fair = lambda item_id, copy, *_: {"a": 1_000_000.0, "b": 400_000.0}.get((copy or {}).get("is"))
store._copy_key = lambda copy: (copy or {}).get("is")
einv = {"equip": [{"slot": i, "name": f"Hat {k}", "count": 1, "item_id": HAT + i, "why": "ok", "copy": {"is": k}} for i, k in enumerate("ab")]}
elows = {f"{HAT}|a": {"30": [900_000.0, 1]}, f"{HAT + 1}|b": {"30": [500_000.0, 1]}, str(HAT): {"30": [1.0, 1]}, str(HAT + 1): {"30": [1.0, 1]}}
real, list_rule.MODE = list_rule.MODE, "on"
chosen, _ = store.plan(einv, {}, [], lows=elows)
list_rule.MODE = real
checks.append(("an equipment copy's key is its item and copy key: another copy's or the bare item's offer is not its own",
               sorted(e["low_key"] for e in chosen), sorted(k for k in elows if "|" in k)))
checks.append(("on, equipment: an identical copy 10% under its price: 0.95 x it; one above: its price",
               {e["name"]: e["price"] for e in chosen}, {"Hat a": 949_999, "Hat b": 399_999}))
chosen, _ = store.plan(einv, {}, [])
checks.append(("equipment without lows: at its price", {e["name"]: e["price"] for e in chosen}, {"Hat a": 999_999, "Hat b": 399_999}))

# ---- what the store asks, answered by the server's own store (low_offers.Store) in POST /api/lows' shape
import sync_client  # noqa: E402
asked = []
S, NOW = low_offers.Store(), 1_800_000_000_000
S.add_scan(NOW - 20 * 60_000, 7, "Rival", [{"item_id": STEELY, "price": 15_555_555, "bundle_size": 1, "sold": 0},
                                           {"item_id": SCROLL, "price": 1_120_000, "bundle_size": 2, "sold": 0},
                                           {"item_id": HAT, "price": 1_200_000, "bundle_size": 1, "sold": 0,
                                            "stats": {"Remaining Enhancements": {"value": 7}}}], equip={HAT})
S.add_scan(NOW - 5 * 60_000, 8, "Brahma", [{"item_id": STEELY, "price": 1, "bundle_size": 1, "sold": 0}])   # (our own store: never an offer)
S.add_scan(NOW - 45 * 60_000, 9, "Old", [{"item_id": STEELY, "price": 15_100_000, "bundle_size": 1, "sold": 0}])   # (out of the 30 minutes)


def fake_post(cfg, path, data, **kw):
    asked.append((path, data))
    return {"at": NOW, "scans_30": S.scans_30(NOW), "lows": {k: S.lows(k, NOW) for k in data["keys"]}}


sync_client.post, sync_client.load_config = fake_post, lambda: {}
import equip_feed  # noqa: E402
hat_key = equip_feed.copy_key({"Remaining Enhancements": {"value": 7}})
store._copy_key = lambda copy: hat_key if copy else None
ans = store.list_lows({**inv, "equip": [{"slot": 0, "name": "Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": {"x": 1}},
                                        {"slot": 1, "name": "Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": None}]})
checks.append(("one request per set-up, with every key the stock could list (an item's id, a copy's item|copy key; a copy "
               "without a key asks nothing)", list(asked), [("/api/lows", {"keys": sorted([str(CHEAP), str(SCROLL), str(STEELY), f"{HAT}|{hat_key}"])})]))
checks.append(("the answer: our own store's offer and the one read 45 minutes ago are not the 30-minute lowest; a bundle's price each",
               (ans["lows"][str(STEELY)]["30"], ans["lows"][str(STEELY)]["60"], ans["lows"][str(SCROLL)]["30"],
                ans["lows"][f"{HAT}|{hat_key}"]["30"], ans["lows"][str(CHEAP)]["30"], ans["scans_30"]),
               ([15_555_555.0, 1], [15_100_000.0, 2], [560_000.0, 1], [1_200_000.0, 1], None, 1)))
checks.append(("the server's answer priced: every lowest offer above fair, so every price at fair", prices(ans["lows"], "on")[0],
               {STEELY: (14_999_999, 14_999_999), SCROLL: (499_999, 499_999), CHEAP: (49_999, 49_999)}))
sync_client.post = lambda *a, **k: (_ for _ in ()).throw(OSError("no server"))
checks.append(("the server does not answer: None, and the plan lists at fair", store.list_lows(inv), None))
sync_client.post = lambda *a, **k: {"error": "no such path"}
checks.append(("an older server without the endpoint (an answer without lows): None", store.list_lows(inv), None))
checks.append(("stock that can't be read as stock: None, no error (never in the way of a set-up)", store.list_lows({"use": [None]}), None))
_cfg, sync_client.load_config = sync_client.load_config, lambda: (_ for _ in ()).throw(SystemExit("config.json: missing 'token'"))
checks.append(("no config (sync_client ends with SystemExit): None, the set-up goes on", store.list_lows(inv), None))
sync_client.load_config = _cfg
sync_client.post = fake_post
del asked[:]
real, list_rule.MODE = list_rule.MODE, "off"
checks.append(("off: nothing is asked", (store.list_lows(inv), asked), (None, [])))
list_rule.MODE = real

# ---- the set-up's record
store.LIST_RULE_LOG = os.path.join(tempfile.mkdtemp(), "logs", "list_rule.jsonl")
chosen, _ = store.plan(inv, feed, buys, lows=ans["lows"])
store.note_list_rule(chosen, ans, now=1_800_000_000.5)
store.note_list_rule(chosen, None, now=1_800_000_600)
lines = [json.loads(x) for x in open(store.LIST_RULE_LOG, encoding="utf-8")]
row = next(r for r in lines[0]["rows"] if r["item_id"] == SCROLL)
checks.append(("the record: when, the mode, the server's time and coverage, and per listing fair, the server's numbers, the price "
               "as before, the rule's price and step, the price listed",
               ({k: lines[0][k] for k in ("at", "mode", "window", "server_at", "scans_30", "answered")}, row),
               ({"at": 1_800_000_000.5, "mode": "on", "window": "30", "server_at": NOW, "scans_30": 1, "answered": True},
                {"item_id": SCROLL, "name": "Dear Scroll", "kind": "scroll", "key": str(SCROLL), "count": 2, "fair": 500_000, "price": 499_999,
                 "at_fair": 499_999, "rule": 499_999, "step": "fair: no other offer under it",
                 "lows": {"30": [560_000.0, 1], "60": [560_000.0, 1]}})))
checks.append(("a set-up the server did not answer is recorded as such", (lines[1]["answered"], lines[1]["server_at"]), (False, None)))

# ---- a store row told apart by its price (cut-short names): a price the rule can have given is the item's own
checks.append(("could_be, on: the price at fair, or 0.95 to 0.975 x fair; nothing else",
               (list_rule.could_be(500_000, 499_999, r3), list_rule.could_be(500_000, 486_999, r3), list_rule.could_be(500_000, 529_999, r3),
                list_rule.could_be(500_000, 489_999, r3), list_rule.could_be(500_000, 479_999, r3), list_rule.could_be(500_000, 474_999, r3),
                list_rule.could_be(500_000, 473_999, r3)), (True, True, False, False, True, True, False)))
real, list_rule.MODE = list_rule.MODE, "log"
checks.append(("could_be, log: only the price at fair", (list_rule.could_be(500_000, 499_999, r3), list_rule.could_be(500_000, 486_999, r3)), (True, False)))
list_rule.MODE = real

# ---- equipment on a real equipment table (equip_feed.price): the copy's price, then the rule on its identical copies
import buyer  # noqa: E402
import packet_shop  # noqa: E402
store.equip_fair, store._copy_key = _real_equip
EK = equip_feed.key_of({"WATK": 7}, 0)
grp = {"s": [[900_000, "a", "01"], [1_000_000, "b", "02"], [1_100_000, "c", "03"]], "a": []}
buyer.equip_table = lambda: {"items": {str(HAT): {EK: grp}}}
packet_shop.copy_stats = lambda it: {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
COPY = {"serial": "aaaaaaaaaa000000", "stats": {}}
eq_inv = {"equip": [{"slot": 0, "name": "Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": COPY}]}
key = f"{HAT}|{store._copy_key(COPY)}"
checks.append(("the store's key for the copy is the server's (low_offers.key_of on the same stats)",
               key, low_offers.key_of(HAT, packet_shop.copy_stats(COPY), True)))
checks.append(("the made-up copy: fair 1,000,000 by its 3 sales", round(store._equip_price(HAT, COPY)["fair"]), 1_000_000))
# 3 identical sales are the buy trigger's, never a reason not to sell (owner, 2026-12-10): a copy we hold whose group has
# 3 sales, one of them its own (our purchase), is priced by the other 2; the buyer wants equip_feed.IDENT_MIN by other
# sellers: 2 since 2026-12-13 (owner: "lets reduce equipment to atleast 2 identical sales from 3"; OWNER_DECISIONS 201)
_own = {"serial": "0300000000000000", "stats": {}}
grp3 = {"s": [[900_000, "a", "0100000000000000"], [1_100_000, "b", "0200000000000000"], [400_000, "c", "0300000000000000"]], "a": []}
_et = buyer.equip_table
buyer.equip_table = lambda: {"items": {str(HAT): {EK: grp3}}}
_p = store._equip_price(HAT, _own)
checks.append(("a held copy whose own purchase is one of its group's 3 sales: priced by the other 2 (n 2); the buyer: by the "
               "same 2 (IDENT_MIN 2)",
               (_p and _p["n"], _p is not None and _p["fair"] >= 900_000,
                (equip_feed.price(grp3, None, "0300000000000000") or {}).get("n")),
               (2, True, 2)))
buyer.equip_table = lambda: {"items": {str(HAT): {EK: {"s": [[700_000, "a", "0100000000000000"]], "a": []}}}}
checks.append(("... one identical sale by another seller: priced by it; none: no price",
               (round(store._equip_price(HAT, _own)["fair_formula"]),
                store._equip_price(HAT, {"serial": "0100000000000000", "stats": {}})), (700_000, None)))
buyer.equip_table = _et


def eq_case(low):
    real, list_rule.MODE = list_rule.MODE, "on"
    try:
        chosen, _ = store.plan(eq_inv, {}, [], lows={key: {"30": [low, 1], "60": [low, 1]}})
    finally:
        list_rule.MODE = real
    return chosen[0]["price"], chosen[0]["rule"]["step"]


checks.append(("an identical copy read at 950,000 in the 30 minutes (5% under): 0.95 x fair", eq_case(950_000.0), (949_999, U5)))
checks.append(("one at 960,000 (4% under): at it", eq_case(960_000.0),
               (959_999, "4.0% under fair: at another seller's offer in the 30 minutes")))
checks.append(("one at 990,000 (1% under): 0.975 x fair", eq_case(990_000.0), (974_999, U)))
checks.append(("one at 1,200,000: fair", eq_case(1_200_000.0), (999_999, "fair: no other offer under it")))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
