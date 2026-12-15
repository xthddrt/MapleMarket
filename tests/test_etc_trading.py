"""The owner's Etc items (owner, 2026-11-30: "add into the entire buy order trigger and sender logic to include a set of
etc items i approve ... The S-curve parameters to use is the one we just fitted for ETC items 2% one"; "the items are:
Mushmom Spore, Ancient Scroll, Scroll Crafting Catalyst, Armor Crafting Catalyst, Flaming Feather, Two-Handed Weapon
Crafting Catalyst, One-Handed Weapon Crafting Catalyst. So only those items are traded and included, everything else
isn't"), end to end and offline: the buy list (trade_items.is_etc, buy_ids), their rule (pricing.py's kinds "Etc" and
"Use": cap 0.80, 20,000 a unit, 5 sales; their own S-curve, buy_rule.S_CURVE_ETC, went with every curve on 2026-12-14,
OWNER_DECISIONS 218), the scraper's buy order (buyer.on_page), the money account's check of it (buyer.order_units), our
store listing what it bought (store.plan, never the NPC), and the Deviation tab (export_deviation's kind "E", the rule's
numbers, the page).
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
import pricing  # noqa: E402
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

# ---- the rule: no curve of their own since 2026-12-14 (pricing.py, OWNER_DECISIONS 218; the Etc S-curve of 2026-11-30
#      and its refits: git, buy_rule.py). An Etc or Use item is bid as a scroll is: the lower of 0.80 x our list price and
#      what leaves 20,000 a unit after the fee, once 5 of its sales are known
check("an Etc item's and a Use item's numbers: cap 0.80, 20,000 a unit, 5 sales, as a scroll's",
      [(pricing.KINDS[k]["cap"], pricing.KINDS[k]["min_profit"], pricing.KINDS[k]["sales"]) for k in ("Etc", "Use", "Scroll")],
      [(0.80, 20_000, 5)] * 3)
F1 = 23_929   # (One-Handed Weapon Crafting Catalyst's fair, 2026-11-30)
ROW1 = {"item_id": ONE_H, "kind": "stackable", "group": "Etc", "fair": float(F1), "n_sales": 1739}
ROW_SPORE = {"item_id": SPORE, "kind": "stackable", "group": "Etc", "fair": 356_789.0, "n_sales": 870}
# (until 2026-12-14 the bid was the Etc curve's, the cap alone at these fairs: 19,143; the minimum profit a check of its
#  own, so the catalyst was no buy at any price over 3,182 then either)
check("the bid: what leaves 20,000 a unit where that is under the cap (the catalyst, fair 23,929: 0.97 x 23,899 - 20,000 = "
      "3,182; 0.80 x fair is 19,143); the cap where it is the lower (Mushmom Spore, 356,789: 285,431)",
      (round(pricing.bid("Etc", F1)), round(0.80 * F1), round(pricing.bid("Etc", 356_789)), round(0.80 * 356_789)),
      (3_182, 19_143, 285_431, 285_431))
P = 18_800   # (under 0.80 x fair, far over what leaves 20,000)
check("the catalyst at 18,800: under 0.80 x fair, no buy for its profit (a unit brings ~4,400), the line that is its bid; "
      "the Mushmom Spore at 0.80 x its fair a buy, a mesos over it: over the bid (the cap, the bid there)",
      (pricing.why_not("Etc", F1, P), pricing.why_not("Etc", 356_789, 285_431), pricing.why_not("Etc", 356_789, 285_432)),
      ("a unit brings 4,382 at our list price 23,899, under the 20,000 a unit of Etc needs", None,
       "over the bid 285,431: 0.8 x our list price 356,789 x chance 1.00"))
check("pricing.units: the catalyst at 18,800 under 0.80 x fair, but one unit brings ~4,400, under the 20,000 a unit (per unit "
      "since 2026-12-10): none; none over the cap; the Mushmom Spore (one unit ~70k): the whole stack",
      (pricing.units(ROW1, 37, P)[0], pricing.units(ROW1, 37, 19_500)[0], pricing.units(ROW_SPORE, 3, 275_000)[0]),
      (0, 0, 3))
check("no minimum fair since 2026-12-13 (OWNER_DECISIONS 201), the minimum profit alone: an Etc item at fair 9,999 has no "
      "bid (no unit can bring 20,000 there), 100 at 1 mesos no buy for their profit",
      (pricing.bid("Etc", 9_999), pricing.units(dict(ROW1, fair=9_999.0), 100, 1)[:2]),
      (0.0, (0, "a unit brings 9,698 at our list price 9,999, under the 20,000 a unit of Etc needs")))
check("... and only once 5 of its sales are known: the Spore with 4, a buy by its price, waits",
      pricing.units(dict(ROW_SPORE, n_sales=4), 3, 275_000)[:2], (0, "fewer than 5 sales of the item known (4)"))
check("pricing.describe says an Etc item's cap and its minimum profit",
      ("Etc 0.8" in pricing.describe(), "Etc 20,000" in pricing.describe()), (True, True))

# ---- the scraper: an Etc offer under its bid is a buy order with that bid; Iron Ore isn't (not on the list)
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
    buyer.DRY_LOG = log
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
check("on_page: the catalyst at 18,800 (under 0.80 x fair, but ~4,400 a unit, under the 20,000): nothing; at 19,500: "
      "nothing; Mushmom Spore at 275,000 (bid 285,431): all 3; Iron Ore at 2,000 (fair 30,000): not ours, no trigger",
      [(r["slot"], r["units"], r["skipped"]) for r in recs], [(3, 3, None)])
check("... logged with its bid (0.80 x 356,789), our list price and the profit at our list",
      [(r["buy_limit"], r["fair"], r["expected_profit"]) for r in recs],
      [(285_431.2, 356_789.0, round(pricing.profit(356_789, 275_000, 3)))])
check("... and sent as a buy order: item, slot, price, units, limit (its bid), our list price, no NPC purpose",
      [(o["item_id"], o["slot"], o["price"], o["units"], round(o["buy_limit"]), o["fair"], o.get("purpose")) for o in sent],
      [(SPORE, 3, 275_000, 3, round(pricing.bid("Etc", 356_789)), 356_789.0, None)])
check("... with its shop owner's account number (the packets' key for the shop: room_crawler.order_click)",
      [o.get("seller_id") for o in sent], [4242])

# ---- the money account: takes the order with its own check, the same rule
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
    check("... an Iron Ore order (an older PC's): not ours, never by the item rule",
          "the rule buys it" in buyer.order_units({"item_id": ORE, "item_name": "Iron Ore", "price": 2_000,
                                                   "bundle_size": 1, "units": 100})[1], False)
finally:
    (orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref, buyer.feed, buyer.settings, buyer.DRY_LOG,
     buyer.sync_client.load_config) = _saved

# ---- our store: lists what it bought (Etc tab), at our list price, never to the NPC
import store  # noqa: E402
import store_policy  # noqa: E402
_sp = store_policy._buys
buys = [{"outcome": "bought", "item_id": SPORE, "units": 3, "cost": 840_000, "price_each": 280_000.0,
         "at": "2026-11-30T20:00:00-06:00", "order_id": 9001, "fair": 356_789.0, "purpose": None}]
store_policy._buys = lambda: buys
store._BOUGHT_FOR["mtime"] = -1   # (read again)
try:
    got, notes = store.plan({"etc": [{"slot": 0, "name": "Mushmom Spore", "count": 3, "item_id": SPORE}]},
                            {SPORE: {"fair": 356_789.0, "group": "Etc"}}, buys)
    check("store.plan: the Mushmom Spore bought by order is listed (3 at our list price: fair, rounded down), not for the NPC",
          [(e["item_id"], e["count"], e["price"], e["npc"]) for e in got],
          [(SPORE, 3, pricing.store_price(356_789.0), False)])
    check("... npc_sell: no", store.npc_sell("etc", SPORE), False)
    check("... the store's names know it (a listed row read back by name)", store.traded_name_ids().get("Mushmom Spore"),
          [SPORE])
    # the slots (owner, 2026-11-30: "... third group is items originally bought to sell to npc but if fair is higher than
    # npc price and you have a space then list it"; the kinds' order: 2026-12-09, below. The tiers of 2026-11-30, NX and
    # scrolls first, store.KIND_TIERS, were off from 2026-12-02 and their code went 2026-12-14)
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
    feed2 = {SPORE: {"fair": 356_789.0, "group": "Etc"}, STARS: {"fair": 45_000.0, "group": "Throwing Stars"},
             ORE2: {"fair": 3_119.0, "group": "Etc"}, **{B[i]: {"fair": 50_000.0 + i, "group": "Scroll"} for i in range(18)}}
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
              (STARS in ids_, sorted(i for i in ids_ if i in B) == B[:17], SPORE in ids_, ORE2 in ids_,
               len(got), out_),
              (True, True, False, False, 18, ["Mushmom Spore", "Scroll 17"]))
        got, notes = store.plan(inv(15), feed2, buys + [npc_buy])
        check("... 15 scrolls: the Spore, the 15, the stars, and the NPC buy in the slot left",
              sorted(e["item_id"] for e in got if not 2040000 <= e["item_id"] <= 2049999), sorted([SPORE, STARS, ORE2]))
        # (the NPC buy, 45 that net 3,025 each in our store against 2,000 at the NPC: only in a slot nothing else needs)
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
finally:
    store_policy._buys = _sp

# ---- the Deviation tab: kind "E", priced as the game's table says (Etc or Use), the rule's numbers in its meta, the
# page working out pricing.bid from them (no bid curve since 2026-12-14: pricing.py)
import export_deviation as XD  # noqa: E402
import pricing  # noqa: E402
rm = XD.rule_meta()
check("export_deviation.rule_meta: the fee and each kind's cap, minimum profit and sales needed, pricing.py's; equipment's not here",
      (rm["fee"], rm["kinds"], rm["text"]),
      (pricing.FEE, {k: {c: v[c] for c in ("cap", "min_profit", "sales")} for k, v in pricing.KINDS.items() if k != "Equipment"},
       pricing.describe()))
MANO = ids["Black Sack: Mano"]   # (a Use item)
_tmp = tempfile.mkdtemp()
with open(os.path.join(_tmp, "items.json"), "w", encoding="utf-8") as fh:
    json.dump({"meta": {"first_ms": 0}, "items": [{"key": str(i), "fair": 50_000, "sigma_pct": 10, "first_seen": 1}
                                                  for i in (SPORE, ONE_H, ORE, SCROLL, MANO)]}, fh)
_fair = XD.FAIR
XD.FAIR = _tmp
try:
    fi = XD.items(db, {int(i) for i in buy})
finally:
    XD.FAIR = _fair
check("export_deviation.items: the Etc and Use items kind E, a scroll S, Iron Ore left out",
      {i: (fi.get(i) or {}).get("kind") for i in (SPORE, ONE_H, ORE, SCROLL, MANO)},
      {SPORE: "E", ONE_H: "E", ORE: None, SCROLL: "S", MANO: "E"})
check("... each priced as the kind the game's table gives it (the pricing feed's group)",
      {i: fi[i]["pkind"] for i in (SPORE, ONE_H, SCROLL, MANO)}, {SPORE: "Etc", ONE_H: "Etc", SCROLL: "Scroll", MANO: "Use"})
d_row = dict(zip(XD.COLS, XD.row("2026-12-14T10:00:00", "pc", "Mushmom Spore", fi[SPORE], 30_000, 50_000.0, 0.04, 3, 0)))
check("... a row: our list price, the ROI at it after the fee, no cut for an item known all along, its pricing kind, "
      "the chance it sells last (the table's; none: 1)",
      (d_row["list"], d_row["roi"], d_row["cut"], d_row["sold"], d_row["pkind"], d_row["chance"], XD.COLS[-1]),
      (49_999, round(100 * ((1 - pricing.FEE) * 49_999 - 30_000) / 30_000, 1), 1.0, 0, "Etc",
       round(pricing.row_chance(fi[SPORE]), 4), "chance"))
d_new = dict(fi[SPORE], new_seen=XD.iso_ms("2026-12-14T10:00:00"))   # (first sold as the offer was seen)
check("... a new item's list price cut by its own kind's share (pricing.new_share)",
      dict(zip(XD.COLS, XD.row("2026-12-14T10:00:00", "pc", "Mushmom Spore", d_new, 30_000, 50_000.0, 0.04, 3, 0)))["cut"],
      round(pricing.new_share("Etc", 1, 1), 3))
lean = open(os.path.join(ROOT, "research", "lean", "deviation.py"), encoding="utf-8").read()
check("the lean refresh's Deviation tab: the same rows and meta, nothing of the old rule",
      ("XD.row(" in lean, "XD.meta_of(" in lean, "BR." in lean or "buy_rule" in lean), (True, True, False))
page = open(os.path.join(ROOT, "review", "deviation.html"), encoding="utf-8").read()
built_in = {k: {"cap": float(c), "min_profit": int(m), "sales": int(n)}
            for k, c, m, n in re.findall(r"(\w+): \{cap: ([\d.]+), min_profit: (\d+), sales: (\d+)\}", page)}
check("the page's built-in numbers (a file without the meta's) are pricing.py's", built_in, rm["kinds"])
check("... an Etc and a Use kind to filter by, the meta's numbers taken, the bid as pricing.bid, no curve left",
      ('<option value="Etc">Etc</option>' in page, '<option value="Use">Use</option>' in page, "m.rule.kinds" in page,
       "Math.max(0, Math.min(K.cap * lp * chance, (1 - RULE.fee) * storePrice(lp) - K.min_profit))" in page, "curve" in page.lower()),
      (True, True, True, True, False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
