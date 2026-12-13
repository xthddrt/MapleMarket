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
         "Two-Handed Weapon Crafting Catalyst", "One-Handed Weapon Crafting Catalyst", "Piece of Ice", "Arwen's Glass Shoe"]
USE_NAMES = ["Black Sack: Mano", "Black Sack: Stumpy"]   # (owner, 2026-12-05: two Use items)
SPORE, ONE_H, ORE, SCROLL = 4000048, 4130000, 4010001, 2040001   # (Iron Ore: an Etc item on the not-traded list)
DB = os.path.join(ROOT, "market.db")
if not os.path.exists(DB) or not os.path.getsize(DB):   # (a fresh worktree: this PC's main checkout's)
    DB = os.path.join(os.path.expanduser("~"), "MapleMarket", "market.db")
db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

# ---- the list (owner, 2026-12-06): every Etc and Use item but the not-traded list's; on the buy list, not in the fair
# model's groups
game = {i: (n, c) for i, n, c in db.execute("SELECT item_id, name, category FROM game_items")}
ids = {n: i for i, (n, c) in game.items() if n in NAMES + USE_NAMES}
buy = TI.buy_ids(db)
check("buy_ids: the owner's earlier Etc and Use items still bought, as 'etc' (each over its fair minimum)",
      sorted((game[i][0], buy.get(i)) for i in ids.values()), sorted((n, "etc") for n in NAMES + USE_NAMES))
check("... no Etc or Use item on the not-traded list", [i for i in buy if TI.not_traded(i)], [])
check("... every other Etc item not untradeable or time-limited: those count",
      len([i for i in buy if game.get(i, (None, None))[1] == "Etc"]) > 200, True)
check("tradeable_ids() (the fair model's groups, the scroll / NX refit): no Etc item, as before",
      [i for i in ids.values() if i in TI.tradeable_ids(db)], [])
check("is_etc: an id or its text yes, Iron Ore too (on the not-traded list: not_traded); a scroll, None no",
      (TI.is_etc(SPORE), TI.is_etc(str(SPORE)), TI.is_etc(ORE), TI.not_traded(ORE), TI.is_etc(SCROLL), TI.is_etc(None)),
      (True, True, True, True, False, False))

# ---- the curve: the 3.5% fit on the new fair (2026-12-08; was the 2% fit on the Etc items), under the cap (0.80 x our list price: 0.80 x fair since 2026-12-07)
def etc_share(F):   # (written out again, as review/deviation.html's BUILTIN.E has it)
    return min(BR.S_CEILING, 0.1478 + (1.2 - 0.1478) / (1 + (2461 / F) ** 8.0))


def scroll_share(F):
    return min(BR.S_CEILING, 0.4656 + (0.9472 - 0.4656) / (1 + (14423 / F) ** 1.1202))


check("s_curve: an Etc or Use item's (Iron Ore too since 2026-12-06); any other the kind's as before",
      (BR.s_curve(True, SPORE), BR.s_curve(True, SCROLL), BR.s_curve(True, ORE), BR.s_curve(False, None)),
      ((0.1478, 1.2, 2_461, 8.0), (0.4656, 0.9472, 14_423, 1.1202), (0.1478, 1.2, 2_461, 8.0), (0.7869, 1.2, 337_403, 8.0)))
FAIRS = (10_000, 15_000, 23_929, 38_809, 78_062, 91_102, 134_572, 356_789, 427_207)
check("s_share of an Etc item = the formula, 10k .. 427k",
      all(abs(BR.s_share(True, F, ONE_H) - etc_share(F)) < 1e-12 for F in FAIRS), True)
check("... without the item (every caller before): the scroll curve, unchanged",
      all(abs(BR.s_share(True, F) - scroll_share(F)) < 1e-12 for F in FAIRS), True)
check("bid / fair at 15k, 29k, 100k: Etc the cap, 0.80, at each; scrolls 0.71, 0.79, 0.80",
      ([round(BR.s_share(True, F, ONE_H), 2) for F in (15_000, 28_698, 100_000)],
       [round(BR.s_share(True, F), 2) for F in (15_000, 28_698, 100_000)]), ([0.8, 0.8, 0.8], [0.71, 0.79, 0.8]))
MF = dict(BR.SAVED)
F1 = 23_929   # (One-Handed Weapon Crafting Catalyst's fair, 2026-11-30)
lim_e, lim_s = BR.limit_price(MF, True, F1, 4e6, item_id=ONE_H), BR.limit_price(MF, True, F1, 4e6)
check("limit_price: the Etc bid (0.80 x 23,929 = 19,143) over the scroll curve's (18,495)",
      (round(lim_e), round(lim_s)), (round(etc_share(F1) * F1), round(scroll_share(F1) * F1)))
P = 18_800   # (between the two bids)
check("is_buy at 18,800: the Etc item yes; the same numbers on the scroll curve no; a mesos over the Etc bid no",
      (BR.is_buy(MF, True, F1, P, 4e6, item_id=ONE_H), BR.is_buy(MF, True, F1, P, 4e6),
       BR.is_buy(MF, True, F1, int(lim_e) + 1, 4e6, item_id=ONE_H)), (True, False, False))
check("units_trigger: the catalyst at 18,800 under its bid, but one unit brings ~4,400, under MIN_PROFIT a unit (per unit "
      "since 2026-12-10): none; none over the bid; the Mushmom Spore (one unit ~70k): the whole stack",
      (BR.units_trigger(MF, True, 37, F1, P, 4e6, item_id=ONE_H), BR.units_trigger(MF, True, 37, F1, 19_500, 4e6, item_id=ONE_H),
       BR.units_trigger(MF, True, 3, 356_789, 275_000, 4e6, item_id=SPORE)),
      (0, 0, 3))
check("no minimum fair since 2026-12-13 (OWNER_DECISIONS 201): an Etc item at fair 9,999 has its bid, 0.80 x",
      (BR.is_buy(MF, True, 9_999, 1, 4e6, item_id=ONE_H), round(BR.limit_price(MF, True, 9_999, 4e6, item_id=ONE_H))),
      (True, 7_999))
check("s_describe says the Etc curve", "Etc items floor 0.1478, top 1.2, half-way 2,461, steepness 8" in BR.s_describe(),
      True)

# ---- the scraper: an Etc offer under its bid is a buy order with the Etc limit; Iron Ore isn't (not on the list)
import buyer  # noqa: E402
import orders  # noqa: E402
import shop_reader as sr  # noqa: E402
sr.DB_PATH = DB   # (the game's item table the buyer's list and the store's names read)

sent = []
_saved = (orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref, buyer.feed, buyer.settings, buyer.DRY_LOG,
          buyer.sync_client.load_config)
orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref = sent.append, (lambda: True), (10, 20), (lambda *a: None)
sr.CURRENT_SELLER_ID = 4242   # (the shop's owner's account number, from its header packet: packet_shop)
buyer.sync_client.load_config = lambda: {"machine": "test-etc"}
FEED = {ONE_H: {"item_id": ONE_H, "kind": "stackable", "fair": float(F1), "buy_limit": 0.75 * F1, "sell_at": float(F1),
                "sigma_log10": 0.058, "stock_cap": None, "net_24h": None, "roi_24h": None, "slot_units": 100, "n_sales": 1739,
                "group": "Etc"},
        SPORE: {"item_id": SPORE, "kind": "stackable", "fair": 356_789.0, "buy_limit": 267_592.0, "sell_at": 356_789.0,
                "sigma_log10": 0.025, "stock_cap": None, "net_24h": None, "roi_24h": None, "slot_units": 200, "n_sales": 870,
                "group": "Etc"},
        ORE: {"item_id": ORE, "kind": "stackable", "fair": 30_000.0, "buy_limit": 20_000.0, "sell_at": 30_000.0,
              "sigma_log10": 0.05, "stock_cap": None, "net_24h": None, "roi_24h": None, "slot_units": 100, "n_sales": 900,
              "group": "Etc"}}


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
                   offer(SPORE, "Mushmom Spore", 275_000, 3, 2),
                   offer(ORE, "Iron Ore", 2_000, 100, 3)])
finally:
    pass
check("on_page: the catalyst at 18,800 (under the Etc bid, but ~4,400 a unit, under MIN_PROFIT): nothing; at 19,500: "
      "nothing; Mushmom Spore at 275,000 (bid 285,431): all 3; Iron Ore at 2,000 (fair 30,000): not ours, no trigger",
      [(r["slot"], r["units"], r["skipped"]) for r in recs], [(3, 3, None)])
check("... logged with the Etc limit and the profit at our list",
      [(r["rule_limit"], r["expected_profit"]) for r in recs],
      [(round(etc_share(356_789) * 356_789, 1), round(BR.list_profit(356_789, 275_000, 3)))])
check("... and sent as a buy order: item, slot, price, units, limit (the Etc bid), no NPC purpose",
      [(o["item_id"], o["slot"], o["price"], o["units"], round(o["buy_limit"]), o.get("purpose")) for o in sent],
      [(SPORE, 3, 275_000, 3, round(etc_share(356_789) * 356_789), None)])
check("... with its shop owner's account number (the packets' key for the shop: room_crawler.order_click)",
      [o.get("seller_id") for o in sent], [4242])

# ---- the money account: takes the order with its own check, the same Etc curve
buyer.feed = lambda: FEED
try:
    check("order_units: the catalyst order at 18,800: declined for its unit's profit; the Mushmom Spore's at 275,000: all 3",
          (buyer.order_units({"item_id": ONE_H, "item_name": "One-Handed Weapon Crafting Catalyst", "price": P,
                              "bundle_size": 1, "units": 37})[0],
           buyer.order_units({"item_id": SPORE, "item_name": "Mushmom Spore", "price": 275_000,
                              "bundle_size": 1, "units": 3})), (0, (3, "the rule buys it")))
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
    ORE2, STARS = 4003004, 2070006   # (an NPC buy of an item traded later (Piece of Ice, named Black Crystal Ore here: that
    #  one is on the not-traded list since 2026-12-06, always to the NPC); Ilbi Throwing Stars, a set)
    npc_buy = {"outcome": "bought", "item_id": ORE2, "units": 45, "cost": 9_000, "price_each": 200.0, "purpose": "npc",
               "at": "2026-11-30T19:00:00-06:00", "order_id": 9002, "fair": 500.0}
    store_policy._buys = lambda: buys + [npc_buy]
    _np = buyer.npc_price
    NPCP = {ORE2: 2_000}
    buyer.npc_price = lambda iid: NPCP.get(iid, 0)
    B = [i for i in range(2040000, 2050000) if not TI.not_traded(i)][:18]   # (scrolls we buy: a cut one goes to an NPC)
    scrolls = [{"slot": i + 1, "name": f"Scroll {i}", "count": 1, "item_id": B[i]} for i in range(18)]
    feed2 = {SPORE: {"fair": 356_789.0}, STARS: {"fair": 45_000.0}, ORE2: {"fair": 3_119.0},
             **{B[i]: {"fair": 50_000.0 + i} for i in range(18)}}
    inv = lambda n: {"use": scrolls[:n] + [{"slot": 30, "name": "Subi Throwing Stars", "count": 1, "item_id": STARS}],
                     "etc": [{"slot": 0, "name": "Mushmom Spore", "count": 3, "item_id": SPORE},
                             {"slot": 1, "name": "Black Crystal Ore", "count": 45, "item_id": ORE2}]}
    try:
        store._BOUGHT_FOR["mtime"] = -1
        # (now: by kind, each the cheapest by fair first; owner, 2026-12-09 22:20: "1. all the equipments ... AND any
        #  non-stackable use tab. so like stars 2. then scrolls, etc 3. then NX"; "we try to list the cheapest items first")
        got, notes = store.plan(inv(18), feed2, buys + [npc_buy])
        ids_ = [e["item_id"] for e in got]
        out_ = sorted(n.split(":")[0] for n in notes if "(by kind: equipment and stars, Use, Etc, NX; the cheapest first)" in n)
        check("equipment and stars first, then scrolls, then Etc, each the cheapest first (owner, 2026-12-09 22:20): the stars "
              "and the 17 cheapest scrolls take the 18 slots; the dearest scroll and the Mushmom Spore (Etc, though more back "
              "than any) left out, saying why; the NPC buy none",
              (store.KIND_TIERS, STARS in ids_, sorted(i for i in ids_ if i in B) == B[:17], SPORE in ids_, ORE2 in ids_,
               len(got), out_),
              (False, True, True, False, False, 18, ["Mushmom Spore", "Scroll 17"]))
        got, notes = store.plan(inv(15), feed2, buys + [npc_buy])
        check("... 15 scrolls: the Spore, the 15, the stars, and the NPC buy in the slot left",
              sorted(e["item_id"] for e in got if not 2040000 <= e["item_id"] <= 2049999), sorted([SPORE, STARS, ORE2]))
        store.KIND_TIERS = True   # (the tiers before 2026-12-02: these checks below)
        got, notes = store.plan(inv(18), feed2, buys + [npc_buy])
        check("18 scrolls: they take every slot, though the Mushmom Spore (3 x 346,999) brings more back than any; "
              "the stars and the ore get none",
              (sorted(e["item_id"] for e in got) == B,
               [n.split(":")[0] for n in notes if "only in the slots the NX and scrolls leave" in n]),
              (True, ["Mushmom Spore", "Subi Throwing Stars"]))
        got, notes = store.plan(inv(15), feed2, buys + [npc_buy])
        check("15 scrolls: the 3 slots left go to the Mushmom Spore and the stars (second tier), then the NPC buy, its "
              "45 nets 3,025 each in our store against 2,000 at the NPC (third tier)",
              sorted(e["item_id"] for e in got if e["item_id"] < 2040000 or e["item_id"] > 2049999), sorted([SPORE, STARS, ORE2]))
        got, notes = store.plan(inv(16), feed2, buys + [npc_buy])
        check("16 scrolls: the Mushmom Spore and the stars, the NPC buy none (sold to the NPC)",
              (sorted(e["item_id"] for e in got if not 2040000 <= e["item_id"] <= 2049999),
               any(n.startswith("Black Crystal Ore: not listed (bought to sell to an NPC") for n in notes)),
              (sorted([SPORE, STARS]), True))
        NPCP[ORE2] = 3_100   # (now the NPC pays more than our store nets: 3,025)
        got, notes = store.plan(inv(15), feed2, buys + [npc_buy])
        check("... an NPC buy that nets less in our store than at the NPC (3,100): never listed, even with a slot free",
              (ORE2 in [e["item_id"] for e in got], [n for n in notes if n.startswith("Black Crystal Ore")]),
              (False, ["Black Crystal Ore: sold to an NPC, bought to sell there (3,100 each there, 3,025 in our store)"]))
    finally:
        buyer.npc_price = _np
        store.KIND_TIERS = False
finally:
    store_policy._buys, store.partner_held_ids = _sp

# ---- the Deviation tab: kind "E", the live Etc curve in its meta, the page drawing it
import export_deviation as XD  # noqa: E402
lc = XD.live_curve()
check("export_deviation.live_curve: S and N as before, and E the Etc curve",
      (lc["hi"], lc["S"], lc["N"], lc["E"]),
      (0.8, {"lo": 0.4656, "top": 0.9472, "mid": 14_423, "g": 1.1202}, {"lo": 0.7869, "top": 1.2, "mid": 337_403, "g": 8.0},
       {"lo": 0.1478, "top": 1.2, "mid": 2_461, "g": 8.0}))
check("... the live minimum fair: none since 2026-12-13 (OWNER_DECISIONS 201)", XD.LIVE_MIN, {"S": 0, "N": 0, "E": 0})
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
check("the lean refresh's Deviation tab: the same live curve (E too)", '"live_curve": XD.live_curve()' in lean, True)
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
