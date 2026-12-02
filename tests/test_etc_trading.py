"""The owner's Etc items (owner, 2026-11-30: "add into the entire buy order trigger and sender logic to include a set of
etc items i approve ... The S-curve parameters to use is the one we just fitted for ETC items 2% one"; "the items are:
Mushmom Spore, Ancient Scroll, Scroll Crafting Catalyst, Armor Crafting Catalyst, Flaming Feather, Two-Handed Weapon
Crafting Catalyst, One-Handed Weapon Crafting Catalyst. So only those items are traded and included, everything else
isn't"), end to end and offline: the buy list (trade_items.ETC_IDS, buy_ids), their S-curve (buy_rule.S_CURVE_ETC), the
scraper's buy order (buyer.on_page), the money account's check of it (buyer.order_units), our store listing what it
bought (store.plan, never the NPC), and the Deviation tab (export_deviation's kind "E", its live curve, the page).
Reads this PC's market.db (the game's item table). No game, no network.

    .venv/bin/python tests/test_etc_trading.py      ends with FAILURES: n
"""
import json
import os
import re
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research", "optimize"))
import buy_rule as BR  # noqa: E402
import trade_items as TI  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


NAMES = ["Mushmom Spore", "Ancient Scroll", "Scroll Crafting Catalyst", "Armor Crafting Catalyst", "Flaming Feather",
         "Two-Handed Weapon Crafting Catalyst", "One-Handed Weapon Crafting Catalyst"]
SPORE, ONE_H, ORE, SCROLL = 4000048, 4130000, 4010001, 2040001   # (Iron Ore: an Etc item not on the list)
DB = os.path.join(ROOT, "market.db")
if not os.path.exists(DB) or not os.path.getsize(DB):   # (a fresh worktree: this PC's main checkout's)
    DB = os.path.join(os.path.expanduser("~"), "MapleMarket", "market.db")
db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

# ---- the list: exactly the seven, by the game's own names; on the buy list, not in the fair model's groups
game = {i: (n, c) for i, n, c in db.execute("SELECT item_id, name, category FROM game_items")}
check("ETC_IDS: the owner's seven, each the game's Etc item of that name",
      sorted((game[i][0], game[i][1]) for i in TI.ETC_IDS), sorted((n, "Etc") for n in NAMES))
check("... and its names are the game's", all(TI.ETC_IDS[i] == game[i][0] for i in TI.ETC_IDS), True)
buy = TI.buy_ids(db)
check("buy_ids: the seven, as 'etc'", {i: buy.get(i) for i in TI.ETC_IDS}, {i: "etc" for i in TI.ETC_IDS})
check("... and no other Etc item", sorted(i for i in buy if game.get(i, (None, None))[1] == "Etc"), sorted(TI.ETC_IDS))
check("tradeable_ids() (the fair model's groups, the scroll / NX refit): without them, as before",
      [i for i in TI.ETC_IDS if i in TI.tradeable_ids(db)], [])
check("tradeable_ids(etc=True): with them (the store's names, its buy tally)",
      sorted(i for i, k in TI.tradeable_ids(db, etc=True).items() if k == "etc"), sorted(TI.ETC_IDS))
check("is_etc: an id or its text yes; Iron Ore, a scroll, None no",
      (TI.is_etc(SPORE), TI.is_etc(str(SPORE)), TI.is_etc(ORE), TI.is_etc(SCROLL), TI.is_etc(None)),
      (True, True, False, False, False))

# ---- the curve: the 2% fit on the Etc items, under the 0.80 cap
def etc_share(F):   # (written out again, as review/deviation.html's BUILTIN.E has it)
    return min(0.80, 0.6812 + (0.8061 - 0.6812) / (1 + (28698 / F) ** 2.992))


def scroll_share(F):
    return min(0.80, 0.28 + (0.81 - 0.28) / (1 + (10900 / F) ** 1.62))


check("S_CURVE_ETC, S_TOP_ETC: the fit of 2026-11-30", (BR.S_CURVE_ETC, BR.S_TOP_ETC), ((0.6812, 28_698, 2.992), 0.8061))
check("s_curve: an Etc item's; any other the kind's as before",
      (BR.s_curve(True, SPORE), BR.s_curve(True, SCROLL), BR.s_curve(True, ORE), BR.s_curve(False, None)),
      ((0.6812, 0.8061, 28_698, 2.992), (0.28, 0.81, 10_900, 1.62), (0.28, 0.81, 10_900, 1.62), (0.74, 0.88, 587_300, 2.44)))
FAIRS = (10_000, 15_000, 23_929, 38_809, 78_062, 91_102, 134_572, 356_789, 427_207)
check("s_share of an Etc item = the formula, 10k .. 427k",
      all(abs(BR.s_share(True, F, ONE_H) - etc_share(F)) < 1e-12 for F in FAIRS), True)
check("... without the item (every caller before): the scroll curve, unchanged",
      all(abs(BR.s_share(True, F) - scroll_share(F)) < 1e-12 for F in FAIRS), True)
check("bid / fair at 15k, 29k, 100k: Etc 0.70, 0.74, 0.80; scrolls 0.61, 0.72, 0.80",
      ([round(BR.s_share(True, F, ONE_H), 2) for F in (15_000, 28_698, 100_000)],
       [round(BR.s_share(True, F), 2) for F in (15_000, 28_698, 100_000)]), ([0.70, 0.74, 0.80], [0.61, 0.72, 0.80]))
MF = dict(BR.SAVED)
F1 = 23_929   # (One-Handed Weapon Crafting Catalyst's fair, 2026-11-30)
# since 2026-12-01 the N / (N + A) - C rule (buy_rule.USE_NAC): an Etc lot of u at p is a buy when
# u x (0.80 x fair x N / (N + A) - p) >= C, the Etc items' A 0 (N / (N + 0) = 1) and C (one account) 4,000
A_E, C_E = BR.RULE_A["etc"], BR.RULE_C[BR.ACCOUNTS]["etc"]
lim_e = BR.limit_price(MF, True, F1, 4e6, item_id=ONE_H, n=300, units=37)
check("limit_price: the Etc bid for a lot of 37 is 0.80 x 23,929 - C / 37 (A 0); a scroll's own A and C give another",
      (round(lim_e, 1), round(BR.limit_price(MF, True, F1, 4e6, n=300, units=37), 1)),
      (round(0.8 * F1 - C_E / 37, 1), round(0.8 * F1 * 300 / (300 + BR.RULE_A["scroll"]) - BR.RULE_C[BR.ACCOUNTS]["scroll"] / 37, 1)))
P = 17_000
check("is_buy: 37 at 17,000 yes; one unit at 19,000 no (clears 143, under C); 37 at a mesos over the lot's bid no",
      (BR.is_buy(MF, True, F1, P, 4e6, item_id=ONE_H, n=300, units=37), BR.is_buy(MF, True, F1, 19_000, 4e6, item_id=ONE_H, n=300),
       BR.is_buy(MF, True, F1, int(lim_e) + 1, 4e6, item_id=ONE_H, n=300, units=37)), (True, False, False))
check("units_trigger: the whole stack (37) at 17,000; none at 19,500 (over 0.80 x fair)",
      (BR.units_trigger(MF, True, 37, F1, P, 4e6, item_id=ONE_H, n=300), BR.units_trigger(MF, True, 37, F1, 19_500, 4e6, item_id=ONE_H, n=300)),
      (37, 0))
check("no least fair: an Etc lot of 100 at 1 on a fair of 9,999 is a buy (it clears C)",
      BR.is_buy(MF, True, 9_999, 1, 4e6, item_id=ONE_H, n=300, units=100), True)
check("rule_describe says the Etc A and C", f"etc A {A_E:g}, C {C_E:,}" in BR.rule_describe(), True)

# ---- the scraper: an Etc offer under its bid is a buy order with the Etc limit; Iron Ore isn't (not on the list)
import buyer  # noqa: E402
import orders  # noqa: E402
import shop_reader as sr  # noqa: E402
sr.DB_PATH = DB   # (the game's item table the buyer's list and the store's names read)

sent = []
_saved = (orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref, buyer.feed, buyer.settings, buyer.DRY_LOG,
          buyer.sync_client.load_config)
orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref = sent.append, (lambda: True), (10, 20), (lambda *a: None)
buyer.sync_client.load_config = lambda: {"machine": "test-etc"}
FEED = {ONE_H: {"item_id": ONE_H, "kind": "stackable", "fair": float(F1), "buy_limit": 0.75 * F1, "sell_at": float(F1),
                "sigma_log10": 0.058, "stock_cap": None, "net_24h": None, "roi_24h": None, "slot_units": 100, "n_sales": 1739,
                "group": "Etc", "n4": 300.0},
        SPORE: {"item_id": SPORE, "kind": "stackable", "fair": 356_789.0, "buy_limit": 267_592.0, "sell_at": 356_789.0,
                "sigma_log10": 0.025, "stock_cap": None, "net_24h": None, "roi_24h": None, "slot_units": 200, "n_sales": 870,
                "group": "Etc", "n4": 200.0},
        ORE: {"item_id": ORE, "kind": "stackable", "fair": 30_000.0, "buy_limit": 20_000.0, "sell_at": 30_000.0,
              "sigma_log10": 0.05, "stock_cap": None, "net_24h": None, "roi_24h": None, "slot_units": 100, "n_sales": 900,
              "group": "Etc", "n4": 300.0}}


def offer(iid, name, price, qty, pos):
    return {"item_name": name, "item_id": iid, "price": price, "bundle_size": 1, "quantity": qty, "sold": 0, "position": pos,
            "name_checked": True, "price_checked": True, "item_id_checked": True}


def decide(page):
    log = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
    buyer.DRY_LOG, buyer._held = log, {}
    buyer.feed = lambda: FEED
    buyer._feed["meta"] = {"snapshot_ms": 0}
    buyer.settings = lambda: (False, False)
    buyer.on_page(page, 0, None, (0, 0), "Seller", 4)
    out = [json.loads(line) for line in open(log, encoding="utf-8")]
    os.remove(log)
    return out


try:
    recs = decide([offer(ONE_H, "One-Handed Weapon Crafting Catalyst", P, 37, 0),
                   offer(ONE_H, "One-Handed Weapon Crafting Catalyst", 19_500, 50, 1),
                   offer(SPORE, "Mushmom Spore", 280_000, 3, 2),
                   offer(ORE, "Iron Ore", 2_000, 100, 3)])
finally:
    pass
check("on_page: the catalyst at 17,000: all 37, no skip; at 19,500 (over 0.80 x fair): nothing; "
      "Mushmom Spore at 280,000 (0.80 x fair 285,431): all 3; Iron Ore at 2,000 (fair 30,000): not ours, no trigger",
      [(r["slot"], r["units"], r["skipped"]) for r in recs], [(1, 37, None), (3, 3, None)])
check("... each logged with the Etc limit and the profit at our list",
      [(r["rule_limit"], r["expected_profit"]) for r in recs],
      [(round(BR.rule_bid("etc", F1, 300, 37), 1), round(BR.list_profit(F1, P, 37))),
       (round(BR.rule_bid("etc", 356_789, 200, 3), 1), round(BR.list_profit(356_789, 280_000, 3)))])
check("... and sent as buy orders: item, slot, price, units, limit (the Etc bid), no NPC purpose",
      [(o["item_id"], o["slot"], o["price"], o["units"], round(o["buy_limit"]), o.get("purpose")) for o in sent],
      [(ONE_H, 1, P, 37, round(BR.rule_bid("etc", F1, 300, 37)), None), (SPORE, 3, 280_000, 3, round(BR.rule_bid("etc", 356_789, 200, 3)), None)])

# ---- the money account: takes the order with its own check, the same Etc curve
buyer.feed = lambda: FEED
try:
    check("order_units: the catalyst order at 17,000: all 37 units (the rule buys it)",
          buyer.order_units({"item_id": ONE_H, "item_name": "One-Handed Weapon Crafting Catalyst", "price": P,
                             "bundle_size": 1, "units": 37}), (37, "the rule buys it"))
    check("... at 19,500 (fair moved since?): declined",
          buyer.order_units({"item_id": ONE_H, "item_name": "One-Handed Weapon Crafting Catalyst", "price": 19_500,
                             "bundle_size": 1, "units": 37})[0], 0)
    check("... an Iron Ore order (an older PC's): not ours, never by the S-curve",
          "the rule buys it" in buyer.order_units({"item_id": ORE, "item_name": "Iron Ore", "price": 2_000,
                                                   "bundle_size": 1, "units": 100})[1], False)
finally:
    (orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref, buyer.feed, buyer.settings, buyer.DRY_LOG,
     buyer.sync_client.load_config) = _saved

# ---- our store: lists what it bought (Etc tab), at our list price, never to the NPC
import store  # noqa: E402
import store_policy  # noqa: E402
_sp = (store_policy._buys, store.partner_held_ids)
buys = [{"outcome": "bought", "item_id": SPORE, "units": 3, "cost": 840_000, "price_each": 280_000.0,
         "at": "2026-11-30T20:00:00-06:00", "order_id": 9001, "fair": 356_789.0, "purpose": None}]
store_policy._buys = lambda: buys
store.partner_held_ids = lambda: set()
store._BOUGHT_FOR["mtime"] = -1   # (read again)
try:
    got, notes = store.plan({"etc": [{"slot": 0, "name": "Mushmom Spore", "count": 3, "item_id": SPORE}]},
                            {SPORE: {"fair": 356_789.0}}, buys)
    check("store.plan: the Mushmom Spore bought by order is listed (3 at our list price, 2% under fair), not for the NPC",
          [(e["item_id"], e["count"], e["price"], e["npc"]) for e in got],
          [(SPORE, 3, BR.store_price(356_789.0, BR.LIST_AT), False)])
    check("... npc_sell: no", store.npc_sell("etc", SPORE), False)
    check("... the store's names know it (a listed row read back by name)", store.traded_name_ids().get("Mushmom Spore"),
          [SPORE])
    # the slots' tiers (owner, 2026-11-30: "nx and scrolls first if there nx and scrolls to sell, then equipments,
    # stars/bullets and etc are the second group. and of course third group is items originally bought to sell to npc but
    # if fair is higher than npc price and you have a space then list it")
    ORE2, STARS = 4020008, 2070000   # (Black Crystal Ore: bought to sell to an NPC; Subi Throwing Stars, a set)
    npc_buy = {"outcome": "bought", "item_id": ORE2, "units": 45, "cost": 9_000, "price_each": 200.0, "purpose": "npc",
               "at": "2026-11-30T19:00:00-06:00", "order_id": 9002, "fair": 500.0}
    store_policy._buys = lambda: buys + [npc_buy]
    _np = buyer.npc_price
    NPCP = {ORE2: 2_000}
    buyer.npc_price = lambda iid: NPCP.get(iid, 0)
    scrolls = [{"slot": i + 1, "name": f"Scroll {i}", "count": 1, "item_id": 2040000 + i} for i in range(18)]
    feed2 = {SPORE: {"fair": 356_789.0}, STARS: {"fair": 45_000.0}, ORE2: {"fair": 3_119.0},
             **{2040000 + i: {"fair": 50_000.0 + i} for i in range(18)}}
    inv = lambda n: {"use": scrolls[:n] + [{"slot": 30, "name": "Subi Throwing Stars", "count": 1, "item_id": STARS}],
                     "etc": [{"slot": 0, "name": "Mushmom Spore", "count": 3, "item_id": SPORE},
                             {"slot": 1, "name": "Black Crystal Ore", "count": 45, "item_id": ORE2}]}
    try:
        store._BOUGHT_FOR["mtime"] = -1
        got, notes = store.plan(inv(18), feed2, buys + [npc_buy])
        # (since 2026-12-01 the slots go by profit an hour on the shelf (buy_rule.sale_hours): the stars sell in hours, a
        #  scroll in a day, the Spore (Etc) in about a week at N 1, so the stars and 17 scrolls; the Spore, the last
        #  scroll and the NPC ore none)
        check("18 scrolls, the stars, the Spore and the NPC ore: by profit an hour, the stars and 17 scrolls (the same list price "
              "all: the first 17)",
              (sorted(e["item_id"] for e in got) == sorted([STARS] + list(range(2040000, 2040017))),
               sorted(n.split(":")[0] for n in notes if "most profit an hour on the shelf" in n)),
              (True, ["Mushmom Spore", "Scroll 17"]))
        got, notes = store.plan(inv(15), feed2, buys + [npc_buy])
        check("15 scrolls: the 3 slots left go to the Mushmom Spore and the stars (second tier), then the NPC buy, its "
              "45 nets 2,987 each in our store against 2,000 at the NPC (third tier)",
              sorted(e["item_id"] for e in got if e["item_id"] < 2040000 or e["item_id"] > 2049999), sorted([SPORE, STARS, ORE2]))
        got, notes = store.plan(inv(16), feed2, buys + [npc_buy])
        check("16 scrolls: the Mushmom Spore and the stars, the NPC buy none (sold to the NPC)",
              (sorted(e["item_id"] for e in got if not 2040000 <= e["item_id"] <= 2049999),
               any(n.startswith("Black Crystal Ore: not listed (bought to sell to an NPC") for n in notes)),
              (sorted([SPORE, STARS]), True))
        NPCP[ORE2] = 3_000   # (now the NPC pays more than our store nets: 2,987)
        got, notes = store.plan(inv(15), feed2, buys + [npc_buy])
        check("... an NPC buy that nets less in our store than at the NPC (3,000): never listed, even with a slot free",
              (ORE2 in [e["item_id"] for e in got], [n for n in notes if n.startswith("Black Crystal Ore")]),
              (False, ["Black Crystal Ore: sold to an NPC, bought to sell there (3,000 each there, 2,987 in our store)"]))
    finally:
        buyer.npc_price = _np
finally:
    store_policy._buys, store.partner_held_ids = _sp

# ---- the Deviation tab: kind "E", the live Etc curve in its meta, the page drawing it
import export_deviation as XD  # noqa: E402
lr = XD.live_rule()   # (since 2026-12-01 the live rule is N / (N + A) - C: no S-curve, no least fair)
check("export_deviation.live_rule: the cap, E the Etc items' A and C (the one-account C set), the S-curve none",
      (XD.live_curve(), lr["cap"], lr["A"]["E"], lr["C"]["E"], lr["A"]["S"], lr["C"]["S"]),
      (None, 0.80, BR.RULE_A["etc"], BR.RULE_C[BR.ACCOUNTS]["etc"], BR.RULE_A["scroll"], BR.RULE_C[BR.ACCOUNTS]["scroll"]))
check("... no least fair", XD.LIVE_MIN, {"S": 0, "N": 0, "E": 0})
_tmp = tempfile.mkdtemp()
with open(os.path.join(_tmp, "items.json"), "w", encoding="utf-8") as fh:
    json.dump({"meta": {}, "items": [{"key": str(i), "fair": 50_000, "sigma_pct": 10} for i in (SPORE, ONE_H, ORE, SCROLL)]}, fh)
_fair = XD.FAIR
XD.FAIR = _tmp
try:
    fi = XD.items(db, {int(i) for i in buy})
finally:
    XD.FAIR = _fair
check("export_deviation.items: the Etc items kind E, a scroll S, Iron Ore left out",
      {i: (fi.get(i) or {}).get("kind") for i in (SPORE, ONE_H, ORE, SCROLL)}, {SPORE: "E", ONE_H: "E", ORE: None, SCROLL: "S"})
lean = open(os.path.join(ROOT, "research", "lean", "deviation.py"), encoding="utf-8").read()
check("the lean refresh's Deviation tab: the same live rule", '"live_rule": XD.live_rule()' in lean, True)
page = open(os.path.join(ROOT, "review", "deviation.html"), encoding="utf-8").read()
m = re.search(r"E: \{lo: ([\d.]+), top: ([\d.]+), mid: (\d+), g: ([\d.]+)\}", page)
check("the page's built-in Etc curve is buy_rule's", m and tuple(float(x) for x in m.groups()),
      (BR.S_CURVE_ETC[0], BR.S_TOP_ETC, float(BR.S_CURVE_ETC[1]), BR.S_CURVE_ETC[2]))
check("... an Etc kind to filter by, its own curve boxes, its bid from its own curve",
      ('<option value="E">Etc</option>' in page, all(f'id="{b}E"' in page for b in ("cfl", "ctop", "cmid", "cgam")),
       'r.kind === "E" ? etcOf(C)' in page), (True, True, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
