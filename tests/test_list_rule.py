"""The stores' list price toward the lowest other offer of the last 30 minutes (list_rule.py; owner, 2026-12-09: "lets
use plain 30min, and i want this to be built for all items including equipments", "ok i like the 25% cap"; under 300k
"Stay at fair", 1M or more "At the lowest offer", then "Yes, 2% under", Steely "One rule for all"): the steps and their edges, store.plan's
price in each mode ("log": as before, the rule's price only recorded; "on": the rule's), equipment on top of its own
price-down rules, what the store asks the server (store.list_lows) through the server's real store (low_offers.Store),
and the set-up's record. Steely: its own list (trade_items.LIST_AT_LOWEST, the feed's "low_ask") is gone, and it is
sold again (owner, 2026-12-09: "ok lets remove steelies from our no trade list"; OWNER_DECISIONS 114).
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
checks.append(("fair 299,999, an offer far above: fair (under 300k nothing changes)", T(299_999, 500_000), (299_999, "fair: under 300k")))
checks.append(("fair 300,000, lowest offer 360,000: halfway", T(300_000, 360_000), (330_000.0, "halfway to the lowest other offer")))
checks.append(("fair 999,999: still halfway", T(999_999, 1_199_999)[0], 999_999 + 0.5 * 200_000))
checks.append(("fair 1,000,000: 2% under the lowest offer (owner, 2026-12-09: \"Yes, 2% under\")", T(1_000_000, 1_200_000),
               (0.98 * 1_200_000, "2% under the lowest other offer")))
checks.append(("1M or more, an offer under 2% above fair: fair (2% under it is no raise)",
               (T(1_000_000, 1_020_000), T(1_000_000, 1_020_500)[0] > 1_000_000),
               ((1_000_000, "fair: the lowest other offer is under 2% above it"), True)))
checks.append(("the lowest offer under fair, or level with it: fair", (T(500_000, 400_000)[0], T(2_000_000, 2_000_000)[0], T(2_000_000, 1)[0]),
               (500_000, 2_000_000, 2_000_000)))
checks.append(("no offer read: fair", (T(500_000, None), T(2_000_000, 0)[0]), ((500_000, "fair: no other offer read in the 30 minutes"), 2_000_000)))
checks.append(("1M or more, the offer at fair +25%: 2% under it, no cap; 2% under an offer at +30%: the cap",
               (T(1_000_000, 1_250_000), T(1_000_000, 1_300_000)),
               ((0.98 * 1_250_000, "2% under the lowest other offer"), (1_250_000.0, "2% under the lowest other offer, capped at fair +25%"))))
checks.append(("halfway meets the cap only when the offer is over fair +50%", (T(400_000, 600_000)[0], T(400_000, 1_000_000)),
               (500_000.0, (500_000.0, "halfway to the lowest other offer, capped at fair +25%"))))
checks.append(("a stray offer (the only other one at +118%): the cap, not the offer", T(306_000, 667_000)[0], 382_500.0))
checks.append(("no fair: nothing", T(0, 500_000)[0], 0))
checks.append(("an equipment copy's ceiling, 1M or more: no raise passes 2% under the cheapest identical copy listed (owner, 2026-12-09: "
               "\"yes everything 1mil + if being sold at lowest offer in 30min which is higher than fair gets 2% discount\")",
               T(1_000_000, 1_200_000, ceiling=1_100_000), (0.98 * 1_100_000, "2% under the lowest other offer, held to 2% under the cheapest identical copy listed")))
checks.append(("... a price already 2% or more under that copy is not touched; one within 2% of it is",
               (T(1_000_000, 1_100_000, ceiling=1_100_000), T(1_000_000, 1_110_000, ceiling=1_100_000)[0]),
               ((0.98 * 1_100_000, "2% under the lowest other offer"), 0.98 * 1_100_000)))
checks.append(("... that copy under 2% above fair: fair", T(1_000_000, 1_200_000, ceiling=1_015_000),
               (1_000_000, "fair: an identical copy is listed under 2% above it")))
checks.append(("under 1M the ceiling is the copy's price itself, as before",
               T(600_000, 800_000, ceiling=650_000), (650_000, "halfway to the lowest other offer, held to the cheapest identical copy listed")))
checks.append(("a ceiling at or under fair: fair", T(1_000_000, 1_200_000, ceiling=900_000),
               (1_000_000, "fair: an identical copy is listed at or under it")))
checks.append(("a ceiling above the rule's price changes nothing", T(600_000, 700_000, ceiling=690_000)[0], 650_000.0))

# ---- a listing's quote: the server's three numbers, the rounding, never under fair
r3 = store.sell_price
q = list_rule.quote(15_000_000, {"30": [15_555_555.0, 2], "60": [14_000_000.0, 5]}, r3)
checks.append(("the 30-minute number is the one used (not the lower 60-minute one): 2% under it, rounded down to 3 digits then 9s",
               (q["at_fair"], q["rule"], q["low"], q["step"]), (14_999_999, 15_199_999, 15_555_555.0, "2% under the lowest other offer")))
checks.append(("an offer a hair above fair rounds to the price at fair: never under it",
               list_rule.quote(15_000_000, {"30": [15_010_000.0, 1]}, r3)["rule"], 14_999_999))
checks.append(("no answer from the server (None), or no 30-minute offer: the price at fair",
               (list_rule.quote(15_000_000, None, r3)["rule"], list_rule.quote(15_000_000, {"30": None, "60": [16e6, 1]}, r3)["rule"]),
               (14_999_999, 14_999_999)))
q = list_rule.quote(800_000, {"30": [900_000.0, 1]}, r3, hold="listed 6 hours unsold: at the lowest of its fair and the identical copies' offers")
checks.append(("a held listing is not raised, and says why", (q["rule"], q["step"]),
               (799_999, "fair: listed 6 hours unsold: at the lowest of its fair and the identical copies' offers")))

# ---- store.plan in each mode
STEELY, SCROLL, CHEAP, HAT = 2070005, 2040804, 2040805, 1002000
store.STORE_LOCATION = os.path.join(tempfile.mkdtemp(), "store_location.json")
store._live_factors = lambda: None
store.traded_names = lambda: {"Steely Throwing Knives": STEELY, "Dear Scroll": SCROLL, "Cheap Scroll": CHEAP}
store.SELL_NX = True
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
_code = lambda *p: "\n".join(ln.split("#")[0] for ln in open(os.path.join(ROOT, *p), encoding="utf-8"))   # noqa: E731  (comments off)
checks.append(("Steely's own list and the feed's low_ask are gone from the code: one rule for all",
               (hasattr(trade_items, "LIST_AT_LOWEST"), "low_ask" in _code("store.py"), "low_ask" in _code("research", "lean", "feed.py")),
               (False, False, False)))

checks.append(("built in log-only", list_rule.MODE, "log"))
checks.append(("log: every price as before (at fair, rounded down), the rule's price kept beside it; Steely too, no "
               "exception of its own (owner, 2026-12-09: \"Yes, remove it\"; OWNER_DECISIONS 115)",
               prices(lows, "log")[0], {STEELY: (14_999_999, 15_199_999), SCROLL: (499_999, 529_999), CHEAP: (49_999, 49_999)}))
checks.append(("log, no answer from the server or no offer above fair: Steely at fair like anything else",
               (prices(None, "log")[0][STEELY], prices({str(STEELY): {"30": [14_000_000.0, 1]}}, "log")[0][STEELY]),
               ((14_999_999, None), (14_999_999, 14_999_999))))
checks.append(("no item has a list price of its own in the code: Steely's log-mode exception is gone",
               (hasattr(list_rule, "ON_ALREADY"), "2070005" in _code("list_rule.py"), "item_id" in _code("list_rule.py").split("def listed")[1].split("def ")[0]),
               (False, False, False)))
checks.append(("on: 1M or more 2% under the lowest other offer, 300k-1M halfway, under 300k at fair",
               prices(lows, "on")[0], {STEELY: (15_199_999, 15_199_999), SCROLL: (529_999, 529_999), CHEAP: (49_999, 49_999)}))
checks.append(("on, the server gave no answer (no lows): every price at fair, nothing worked out",
               prices(None, "on")[0], {STEELY: (14_999_999, None), SCROLL: (499_999, None), CHEAP: (49_999, None)}))
checks.append(("on, an answer without this key's offer: at fair",
               prices({}, "on")[0], {STEELY: (14_999_999, 14_999_999), SCROLL: (499_999, 499_999), CHEAP: (49_999, 49_999)}))
checks.append(("off: as before, nothing worked out even with numbers", prices(lows, "off")[0],
               {STEELY: (14_999_999, None), SCROLL: (499_999, None), CHEAP: (49_999, None)}))
got, notes = prices({str(STEELY): "junk", str(SCROLL): {"30": ["x", 1]}, str(CHEAP): {"30": [80_000.0, 4]}}, "on")
checks.append(("on, numbers that are no numbers: those listings at fair with a note, the others by the rule, the plan whole",
               (got, sorted(n for n in notes if "list rule" in n)),
               ({STEELY: (14_999_999, None), SCROLL: (499_999, None), CHEAP: (49_999, 49_999)},
                ["Dear Scroll: the list rule gave no price (TypeError): listed at fair",
                 "Steely Throwing Knives: the list rule gave no price (AttributeError): listed at fair"])))
checks.append(("on, the lowest other offer under fair: at fair",
               prices({str(STEELY): {"30": [14_000_000.0, 1]}, str(SCROLL): {"30": [450_000.0, 1]}}, "on")[0][STEELY], (14_999_999, 14_999_999)))
real, list_rule.MODE = list_rule.MODE, "on"
chosen, _ = store.plan(inv, feed, buys, lows=lows)
list_rule.MODE = real
e = next(x for x in chosen if x["item_id"] == SCROLL)
checks.append(("on: mesos back and profit are counted on the price listed", (e["proceeds"], e["profit"]),
               (round(2 * 529_999 * 0.97), round(2 * (529_999 * 0.97 - 100_000)))))

# ---- equipment: the copy's own price as fair, identical copies only, its price-down rules never undone
_real_equip = (store.equip_fair, store._copy_key, store.equip_limits)   # (the real ones: checked on a real table below)
store.equip_fair = lambda item_id, copy, *_: {"a": 1_000_000.0, "b": 400_000.0, "c": 1_000_000.0, "d": 1_000_000.0}.get((copy or {}).get("is"))
store._copy_key = lambda copy: (copy or {}).get("is")
LIM = {"a": (None, None), "b": (None, None), "c": (None, "listed 6 hours unsold: at the lowest of its fair and the identical copies' offers"),
       "d": (1_100_000, None)}
store.equip_limits = lambda item_id, copy, *_: LIM[(copy or {}).get("is")]
einv = {"equip": [{"slot": i, "name": f"Hat {k}", "count": 1, "item_id": HAT + i, "why": "ok", "copy": {"is": k}} for i, k in enumerate("abcd")]}
elows = {f"{HAT}|a": {"30": [1_200_000.0, 1]}, f"{HAT + 1}|b": {"30": [500_000.0, 1]}, f"{HAT + 2}|c": {"30": [1_200_000.0, 1]},
         f"{HAT + 3}|d": {"30": [1_200_000.0, 1]}, str(HAT): {"30": [9_000_000.0, 1]}}
real, list_rule.MODE = list_rule.MODE, "on"
chosen, _ = store.plan(einv, {}, [], lows=elows)
list_rule.MODE = real
checks.append(("an equipment copy's key is its item and copy key: another copy's or the bare item's offer is not its own",
               sorted(e["low_key"] for e in chosen), sorted(k for k in elows if "|" in k)))
checks.append(("on, equipment: 1M+ 2% under the identical copy's offer; 300k-1M halfway; stood 6 h unsold: not raised; a cheaper "
               "identical copy in the equipment table (1,100,000): held to 2% under it",
               {e["name"]: e["price"] for e in chosen}, {"Hat a": 1_169_999, "Hat b": 449_999, "Hat c": 999_999, "Hat d": 1_069_999}))
chosen, _ = store.plan(einv, {}, [])
checks.append(("equipment without lows: as before", {e["name"]: e["price"] for e in chosen},
               {"Hat a": 999_999, "Hat b": 399_999, "Hat c": 999_999, "Hat d": 999_999}))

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
checks.append(("the server's answer priced: the same prices as the made-up numbers above", prices(ans["lows"], "on")[0],
               {STEELY: (15_199_999, 15_199_999), SCROLL: (529_999, 529_999), CHEAP: (49_999, 49_999)}))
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
               ({"at": 1_800_000_000.5, "mode": "log", "window": "30", "server_at": NOW, "scans_30": 1, "answered": True},
                {"item_id": SCROLL, "name": "Dear Scroll", "kind": "scroll", "key": str(SCROLL), "count": 2, "fair": 500_000, "price": 499_999,
                 "at_fair": 499_999, "rule": 529_999, "step": "halfway to the lowest other offer",
                 "lows": {"30": [560_000.0, 1], "60": [560_000.0, 1]}, "ceiling": None})))
checks.append(("a set-up the server did not answer is recorded as such", (lines[1]["answered"], lines[1]["server_at"]), (False, None)))

# ---- a store row told apart by its price (cut-short names): a price the rule can have given is the item's own, only when on
checks.append(("could_be: the price at fair always; a price up to the cap only when the rule is on and fair is 300k or more",
               (list_rule.could_be(500_000, 499_999, r3), list_rule.could_be(500_000, 529_999, r3)), (True, False)))
real, list_rule.MODE = list_rule.MODE, "on"
checks.append(("could_be, on", (list_rule.could_be(500_000, 529_999, r3), list_rule.could_be(500_000, 624_999, r3),
                                list_rule.could_be(500_000, 625_999, r3), list_rule.could_be(50_000, 52_999, r3),
                                list_rule.could_be(500_000, 489_999, r3)), (True, True, False, False, False)))
list_rule.MODE = real

# ---- equipment on a real equipment table (equip_feed.price): the hold rules and the ceiling as the store works them out
import buyer  # noqa: E402
import packet_shop  # noqa: E402
store.equip_fair, store._copy_key, store.equip_limits = _real_equip
EK = equip_feed.key_of({"WATK": 7}, 0)
grp = {"s": [[900_000, "a", "01"], [1_000_000, "b", "02"], [1_100_000, "c", "03"]], "a": []}
buyer.equip_table = lambda: {"items": {str(HAT): {EK: grp}}}
packet_shop.copy_stats = lambda it: {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
COPY = {"serial": "aaaaaaaaaa000000", "stats": {}}
p0 = store._equip_price(HAT, COPY)
bid = equip_feed.share(p0["fair"] * p0["chance"]) * p0["fair"] * p0["chance"]   # (our bid on its fair: at or under it, a bargain)
BARGAIN, UNDER_FAIR = round(bid * 0.9), round((bid + p0["fair"]) / 2)
checks.append(("the made-up copy: fair 1,000,000 by its 3 sales; a bargain is under our bid, which is under fair",
               (round(p0["fair"]), BARGAIN < bid < UNDER_FAIR < p0["fair"]), (1_000_000, True)))
eq_inv = {"equip": [{"slot": 0, "name": "Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": COPY}]}
eq_lows = {f"{HAT}|{store._copy_key(COPY)}": {"30": [1_200_000.0, 1], "60": [1_200_000.0, 1]}}


def eq_case(asks, sales=None, hours=0.0):
    grp["a"] = [[p, f"s{i}", f"0{i + 5}"] for i, p in enumerate(asks)]
    grp["s"] = sales or [[900_000, "a", "01"], [1_000_000, "b", "02"], [1_100_000, "c", "03"]]
    lim = store.equip_limits(HAT, COPY, hours)
    real, list_rule.MODE = list_rule.MODE, "on"
    _h, store.listed_hours = store.listed_hours, lambda since: {HAT: hours}
    try:
        chosen, _ = store.plan(eq_inv, {}, [], lows=eq_lows)
    finally:
        list_rule.MODE, store.listed_hours = real, _h
    return lim, chosen[0]["price"], chosen[0]["rule"]["step"]


checks.append(("the store's key for the copy is the server's (low_offers.key_of on the same stats)",
               next(iter(eq_lows)), low_offers.key_of(HAT, packet_shop.copy_stats(COPY), True)))
checks.append(("no identical copy in the table: no ceiling, 1M+ 2% under the lowest other offer of the 30 minutes (1,200,000)",
               eq_case([]), ((None, None), 1_169_999, "2% under the lowest other offer")))
checks.append(("an identical copy at 1,150,000 in the table (not in the server's 30 minutes): the ceiling, 2% under it for 1M or more",
               eq_case([1_150_000]), ((1_150_000, None), 1_119_999, "2% under the lowest other offer, held to 2% under the cheapest identical copy listed")))
checks.append(("a bargain copy (one we would buy ourselves) beside it does not count: the same ceiling (owner, 2026-12-09: "
               "\"if we would have bought it then it doesn't count\")",
               eq_case([1_150_000, BARGAIN]), ((1_150_000, None), 1_119_999, "2% under the lowest other offer, held to 2% under the cheapest identical copy listed")))
checks.append(("only a bargain copy in the table: no ceiling at all", eq_case([BARGAIN]), ((None, None), 1_169_999, "2% under the lowest other offer")))
lim, price, step = eq_case([1_150_000, UNDER_FAIR])
checks.append(("a copy under fair but above our bid does count (\"a below fair but not at our buy trigger that does count\"): under 10 "
               "sales our price is already down at it, and it is not raised",
               (lim, price, step), ((None, "priced down to an identical copy another seller lists"), store.sell_price(UNDER_FAIR),
                                    "fair: priced down to an identical copy another seller lists")))
ten = [[1_000_000, f"b{i}", f"2{i}"] for i in range(10)]
lim, price, step = eq_case([1_150_000, UNDER_FAIR], sales=ten)
checks.append(("the same with 10 sales (our price stays at fair): that copy is the ceiling, so no raise",
               (lim, price, step), ((UNDER_FAIR, None), 999_999, "fair: an identical copy is listed at or under it")))
lim, price, step = eq_case([1_150_000], hours=store.UNSOLD_H)
checks.append(("listed 6 hours unsold: not raised, whatever the offers",
               (lim[0], lim[1].startswith("listed 6 hours unsold"), price, step.startswith("fair: listed 6 hours unsold")), (None, True, 999_999, True)))
checks.append(("5 hours listed: still raised", eq_case([1_150_000], hours=store.UNSOLD_H - 1)[1], 1_119_999))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
