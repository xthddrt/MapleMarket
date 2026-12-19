"""pricing.py's step 3 (pricing.cut, list_rule.py until 2026-12-14; owner, 2026-12-09, late: "you list at fair. so no more
list above fair to the lowest offer thing. just sell at fair. OR if there is offer in the last 30min less than fair, sell at
fair * .975"; OWNER_DECISIONS 118; the last 60 minutes since 2026-12-14: "lets do 60min for everything", OWNER_DECISIONS
219): the cut and its edges, by kind (NX never). It is the price a buy is judged on; our store's own price reads no other
seller's offer since OWNER_DECISIONS 227 (tests/test_store_price.py), checked here on store.plan. An equipment copy we
hold: its table's blend, its key the server's.
Steely is sold again with no rule of its own (owner, 2026-12-09: "ok lets remove steelies from our no trade list";
OWNER_DECISIONS 114, 115).
Made-up stock and offers. Prints each case and ends with "FAILURES: n"."""
import inspect
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import low_offers  # noqa: E402
import pricing  # noqa: E402
import store  # noqa: E402
import trade_items  # noqa: E402

checks = []
T = lambda f, low: pricing.cut("Scroll", f, low)   # noqa: E731  (a kind with the cut; no rounding: the steps alone)

# ---- the steps
U = "2.5% under fair: another seller's offer under fair in the 60 minutes"
U5 = "5% under fair: another seller's offer 5% or more under fair in the 60 minutes"
checks.append(("an offer under fair but not 2.5% under in the 60 minutes: 0.975 x fair, at any price (no 300k step any more)",
               (T(1_000_000, 999_999), T(40_000, 39_500), T(1_000_000, 975_000)), ((975_000.0, U), (39_000.0, U), (975_000.0, U))))
checks.append(("an offer 5% or more under fair: 0.95 x fair, never lower (owner, 2026-12-10: \"up to 5% discount\")",
               (T(1_000_000, 950_000), T(40_000, 1), T(15_000_000, 14_000_000)[0]), ((950_000.0, U5), (38_000.0, U5), 14_250_000.0)))
checks.append(("an offer 2.5% to 5% under fair: at that offer",
               T(1_000_000, 960_000), (960_000, "4.0% under fair: at another seller's offer in the 60 minutes")))
checks.append(("an offer at fair or above it: fair, never above (no more listing toward a higher offer)",
               (T(1_000_000, 1_000_000), T(1_000_000, 5_000_000)[0], T(300_000, 360_000)[0]),
               ((1_000_000, "fair: no other offer under it"), 1_000_000, 300_000)))
checks.append(("no offer read: fair", (T(500_000, None), T(2_000_000, 0)[0]), ((500_000, "fair: no other offer read in the 60 minutes"), 2_000_000)))
checks.append(("no fair: nothing", T(0, 500_000)[0], 0))
checks.append(("the same steps for every kind with the cut (scrolls, Use, Etc, stars and bullets, equipment); NX: never",
               ([pricing.cut(k, 1_000_000, 960_000)[0] for k in ("Scroll", "Use", "Etc", "Stars", "Equipment")],
                pricing.cut("NX", 1_000_000, 960_000)[0]), ([960_000] * 5, 1_000_000)))

checks.append(("pricing.low_of: the 60-minute number, None without one (the 30-minute number is not read)",
               (pricing.low_of({"30": [14_000_000.0, 2], "60": [13_000_000.0, 5]}), pricing.low_of({"30": [1e6, 1], "60": None}),
                pricing.low_of({"30": None, "60": [1e6, 1]}), pricing.low_of({}), pricing.low_of(None)),
               (13_000_000.0, None, 1e6, None, None)))
checks.append(("NX: at fair with an offer 24% under it, the step says why (owner, 2026-12-11: \"ok for nx lets remove that 2.5% "
               "discount thing if there is a lower offer\"; OWNER_DECISIONS 195)",
               pricing.cut("NX", 85_524, 65_000.0), (85_524, "fair: NX lists at fair, whatever another seller offers")))
checks.append(("the kind is the feed row's group: Scroll, Use, Etc, Setup, stars and bullets cut; NX, Pet, Unknown and a row "
               "without a group never",
               [pricing.cut(pricing.kind_of({"group": g} if g else {}), 500_000, 450_000)[0]
                for g in ("Scroll", "Use", "Etc", "Setup", "Throwing Stars", "Bullets", "NX", "Pet", "Unknown", None)],
               [475_000] * 6 + [500_000] * 4))

# ---- our store's price: the blend, the same for every kind; no other seller's offer is asked for or taken
STEELY, SCROLL, JACKET, COUPON = 2070005, 2040804, 1047138, 2430045
store.STORE_LOCATION = os.path.join(tempfile.mkdtemp(), "store_location.json")
store.listed_spans = lambda: {}
store.traded_names = lambda: {"Steely Throwing Knives": STEELY, "Dear Scroll": SCROLL, "Pink Wool Jacket": JACKET,
                              "Mystery Palette Exchange Coupon": COUPON}   # (the coupon: traded as NX, trade_items.NX_LIKE)
row = lambda i, fair, blend, group, **k: {"item_id": i, "fair": fair, "blend": blend, "group": group, **k}   # noqa: E731
feed = {STEELY: row(STEELY, 14_000_000, 15_000_000, "Throwing Stars", list_fair=13_000_000),
        SCROLL: row(SCROLL, 400_000, 500_000, "Scroll", list_fair=380_000),
        JACKET: row(JACKET, 85_524, 85_524, "NX", floor=73_000), COUPON: row(COUPON, 428_570, 428_570, "NX", floor=None)}
slot = lambda k, name, n, i: {"slot": k, "name": name, "count": n, "why": "ok", "item_id": i}   # noqa: E731
inv = {"use": [slot(0, "Steely Throwing Knives", 1, STEELY), slot(1, "Dear Scroll", 2, SCROLL),
               slot(3, "Mystery Palette Exchange Coupon", 1, COUPON)],
       "deco": [slot(0, "Pink Wool Jacket", 1, JACKET)]}
buys = [{"outcome": "bought", "item_id": i, "units": 3, "cost": 300_000} for i in (STEELY, SCROLL)]
chosen, notes = store.plan(inv, feed, buys)
checks.append(("the plan: every kind at its blend, over the buy side's fair and list fair",
               {e["item_id"]: e["price"] for e in chosen}, {STEELY: 14_999_999, SCROLL: 499_999, JACKET: 85_499, COUPON: 427_999}))
checks.append(("it takes no other seller's offers, and asks the server for none",
               ("lows" in inspect.signature(store.plan).parameters, hasattr(store, "list_lows"), hasattr(store, "plan_now"),
                "/api/lows" in open(os.path.join(ROOT, "store.py"), encoding="utf-8").read()), (False,) * 4))
e = next(x for x in chosen if x["item_id"] == SCROLL)
checks.append(("mesos back and profit are counted on the price listed", (e["proceeds"], e["profit"]),
               (round(2 * 499_999 * 0.97), round(2 * (499_999 * 0.97 - 100_000)))))

# Steely sold again (owner, 2026-12-09: "ok lets remove steelies from our no trade list"; OWNER_DECISIONS 114): no star
# on the hold list; the server's copy has the same ids; the plan lists it, by this rule
_src = open(os.path.join(ROOT, "central_server.py"), encoding="utf-8").read()
_server = {int(n) for n in re.findall(r"\d+", re.search(r"^HOLD_IDS = \{([^}]*)\}", _src, re.M).group(1))}
checks.append(("Steely sold again (OWNER_DECISIONS 114): no star on the hold list; central_server.HOLD_IDS has the same ids",
               ([i for i in trade_items.HOLD_IDS if i // 10000 == 207], _server == set(trade_items.HOLD_IDS)), ([], True)))
checks.append(("the plan lists Steely, with no hold note", [n for n in notes if "Steely" in n], []))

# ---- equipment on a real equipment table (equip_feed.price)
import buyer  # noqa: E402
import equip_feed  # noqa: E402
import packet_shop  # noqa: E402
HAT = 1002000
EK = equip_feed.key_of({"WATK": 7}, 0)
grp = {"s": [[900_000, "a", "01"], [1_000_000, "b", "02"], [1_100_000, "c", "03"]], "a": [[700_000, "z", "09"]]}
buyer.equip_table = lambda: {"items": {str(HAT): {EK: grp}}}
packet_shop.copy_stats = lambda it: {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
COPY = {"serial": "aaaaaaaaaa000000", "stats": {}}
eq_inv = {"equip": [{"slot": 0, "name": "Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": COPY}]}
checks.append(("the store's key for the copy is the server's (low_offers.key_of on the same stats)",
               store.listing_key("equip", HAT, {"copy": COPY}), low_offers.key_of(HAT, packet_shop.copy_stats(COPY), True)))
p = store._equip_price(HAT, COPY)
checks.append(("the made-up copy: listed at its table's blend, an identical copy 30% cheaper no matter",
               (round(p["blend"]), store.equip_fair(HAT, COPY) == p["blend"], store.plan(eq_inv, {}, [])[0][0]["price"]), (1_000_000, True, 999_999)))
# 3 identical sales are the buy trigger's, never a reason not to sell (owner, 2026-12-10): a copy we hold whose group has
# 3 sales, one of them its own (our purchase), is priced by the other 2; the buyer wants equip_feed.IDENT_MIN by other
# sellers: 3 again since 2026-12-14 (owner: "lets bring equipments back up to 3 identical sales minimum"; OWNER_DECISIONS
# 208; 2 from 2026-12-13, decision 201)
_own = {"serial": "0300000000000000", "stats": {}}
grp3 = {"s": [[900_000, "a", "0100000000000000"], [1_100_000, "b", "0200000000000000"], [400_000, "c", "0300000000000000"]], "a": []}
_et = buyer.equip_table
buyer.equip_table = lambda: {"items": {str(HAT): {EK: grp3}}}
_p = store._equip_price(HAT, _own)
_b = equip_feed.price(grp3, None, "0300000000000000")
checks.append(("a held copy whose own purchase is one of its group's 3 sales: priced by the other 2 (n 2); the buyer: the "
               "same 2 (2/3 of the bid since OWNER_DECISIONS 302; the whole from IDENT_MIN 3)",
               (_p and _p["n"], _p is not None and _p["fair"] >= 900_000, _b and _b["n"], equip_feed.price(grp3, None, "0300000000000000", min_n=3)),
               (2, True, 2, None)))
buyer.equip_table = lambda: {"items": {str(HAT): {EK: {"s": [[700_000, "a", "0100000000000000"]], "a": []}}}}
checks.append(("... one identical sale by another seller: priced by it; none: no price",
               (round(store._equip_price(HAT, _own)["fair_formula"]),
                store._equip_price(HAT, {"serial": "0100000000000000", "stats": {}})), (700_000, None)))
buyer.equip_table = _et

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
