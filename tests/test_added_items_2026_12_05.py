"""The items the owner added on 2026-12-05 (research/untraded_items): Black Crystal Ore, Piece of Ice, Arwen's Glass
Shoe, Black Sack: Mano and Black Sack: Stumpy on the buy list as Etc items (trade_items.is_etc), Black Crystal Ore (fair
~3,300) with no minimum fair in its way: its kind's bid decides (pricing.py); an added equipment's base copy (Pansy
Earrings) by the equipment rule as any copy, no exception (owner, 2026-12-10); the server's full-tab check putting the
Black Sacks in the Use tab. Reads this PC's market.db (the game's item table). No game, no network.

    python tests/test_added_items_2026_12_05.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys
import tempfile
from conclude import conclude

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("MARKET_ROOT", tempfile.mkdtemp(prefix="mm_new_items_"))
os.environ.setdefault("MARKET_DB", os.path.join(os.environ["MARKET_ROOT"], "central.db"))
import pricing  # noqa: E402
import equip_feed as EF  # noqa: E402
import trade_items as TI  # noqa: E402

checks = []
ORE, ICE, SHOE, MANO, STUMPY = 4020008, 4003004, 4001000, 2100010, 2100011
IRON_ORE, PANSY = 4010001, 1032012
DB = os.path.join(ROOT, "market.db")
if not os.path.exists(DB) or not os.path.getsize(DB):   # (a fresh worktree: this PC's main checkout's)
    DB = os.path.join(os.path.expanduser("~"), "MapleMarket", "market.db")
db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

# ---- on the list, as the game names them
game = {i: (n, c) for i, n, c in db.execute("SELECT item_id, name, category FROM game_items")}
buy = TI.buy_ids(db)
checks.append(("... on the buy list as 'etc' (Black Crystal Ore kept off the not-traded list: owner, 2026-12-06); Iron Ore on it, not",
               ([buy.get(i) for i in (ORE, ICE, SHOE, MANO, STUMPY)], IRON_ORE in buy, TI.not_traded(IRON_ORE), TI.not_traded(ORE)),
               (["etc"] * 5, False, True, False)))

# ---- Black Crystal Ore, fair ~3,300: no minimum fair (OWNER_DECISIONS 201): an Etc row like any, the profit a unit must
#      bring (pricing.KINDS's min_profit) decides
F = 3_307.0
ETC = pricing.KINDS["Etc"]
row = {"item_id": ORE, "kind": "stackable", "fair": F, "sell_at": F, "sigma_log10": 0.1, "group": "Etc"}
checks.append(("an Etc item's numbers: cap 0.80, 20,000 a unit, 5 sales (a Use item's the same)",
               [(pricing.KINDS[k]["cap"], pricing.KINDS[k]["min_profit"], pricing.KINDS[k]["sales"]) for k in ("Etc", "Use")],
               [(0.80, 20_000, 5)] * 2))
checks.append(("its bid at fair 3,307: none (0): one unit can't bring 20,000 there; the cap alone, 0.80 x 3,307, is 2,646",
               (pricing.bid("Etc", F), round(ETC["cap"] * F)), (0.0, 2_646)))
u2000, why2000, _ = pricing.units(row, 100, 2_000)
u2700, why2700, _ = pricing.units(row, 100, 2_700)
checks.append(("100 at 2,000: under 0.80 x fair, but one unit brings ~1,200, under the 20,000 a unit (per unit since "
               "2026-12-10): not a buy, 100 or 5; 100 at 2,700, over 0.80 x fair too: none, said by its unit's profit as "
               "well (the line that is the bid there)",
               (u2000, why2000, pricing.units(row, 5, 2_000)[0], u2700, why2700),
               (0, "a unit brings 1,200 at our list price 3,299, under the 20,000 a unit of Etc needs", 0, 0,
                "a unit brings 500 at our list price 3,299, under the 20,000 a unit of Etc needs")))

# ---- the buyer's own check of an order (a PC on older code would send none for Black Crystal Ore)
import buyer  # noqa: E402
_saved = buyer.feed
buyer.feed = lambda: {ORE: row}
try:
    got = buyer.order_units({"item_id": ORE, "item_name": "Black Crystal Ore", "price": 200_000, "bundle_size": 100, "units": 100})
    checks.append(("buyer.order_units: an order of 100 Black Crystal Ore at 2,000 each is declined for its unit's profit "
                   "(per unit since 2026-12-10), not for 'under 10,000'",
                   (got[0], "under 10,000" in got[1], got[1].startswith("not a buy by the rule here"),
                    "under the 20,000 a unit of Etc needs" in got[1]), (0, False, True, True)))
finally:
    buyer.feed = _saved

# ---- the equipment: no exception for the base copy, no minimum fair (OWNER_DECISIONS 201): every copy by the equipment
#      rule's bid alone (equip_feed.decide: pricing.py's)
D = 86_400_000
sales = {"s": [[56_000, "a", "01", 1 * D], [56_000, "b", "02", 2 * D], [56_000, "c", "03", 3 * D]], "a": [],
         "ns": 30.0, "nt": 3 * D}   # (a busy copy, as these are: sales N 30)
base_stats = {"Critical Damage": {"value": 3}, "Magic Def.": {"value": 35}, "MaxMP": {"value": 5}, "Remaining Enhancements": {"value": 5}}
other_stats = dict(base_stats, **{"Magic Def.": {"value": 36}})
table = {"items": {str(PANSY): {EF.copy_key(base_stats): sales, EF.copy_key(other_stats): sales},
                   "1032000": {EF.copy_key(base_stats): sales}}}
_ex = EF.excluded
EF.excluded = lambda: {}
try:
    ok_b, why_b, p = EF.decide(table, PANSY, base_stats, 10_000, "x", None, now_ms=3.5 * D)
    ok_o, why_o, _ = EF.decide(table, PANSY, other_stats, 10_000, "x", None, now_ms=3.5 * D)
    ok_x, why_x, _ = EF.decide(table, 1032000, base_stats, 10_000, "x", None, now_ms=3.5 * D)
    # (the bid has equipment's 60,000 a unit in it, pricing.bid: with identical sales at 56,000 no price leaves that)
    _profit = "a unit brings 44,319 at our list price 55,999, under the 60,000 a unit of Equipment needs"
    checks.append(("Pansy Earrings' base copy with identical sales at 56,000: no floor, no exception; at 10,000 no buy for "
                   "its profit alone (44,319 a unit, under equipment's 60,000), its bid 0",
                   (ok_b, why_b.startswith(_profit), "floor" in why_b or "under 100,000" in why_b, round(p["list"]), p["bid_now"]),
                   (False, True, False, 56_000, 0.0)))
    checks.append(("... a copy with 36 MDEF (not the base): the same", (ok_o, why_o == why_b), (False, True)))
    checks.append(("... another item's copy with the same stats: the same", (ok_x, why_x == why_b), (False, True)))
    # ... and bought like any copy once it pays: identical sales at 560,000, the bid the cap (0.80) x 560,000 x its chance
    big = dict(sales, s=[[560_000, s, c, t] for _, s, c, t in sales["s"]])
    table2 = {"items": {str(PANSY): {EF.copy_key(base_stats): big}}}
    ok_1, why_1, p1 = EF.decide(table2, PANSY, base_stats, 300_000, "x", None, now_ms=3.5 * D)
    ok_2, why_2, _ = EF.decide(table2, PANSY, base_stats, 460_000, "x", None, now_ms=3.5 * D)
    _b = pricing.KINDS["Equipment"]["cap"] * 560_000 * p1["chance"]
    checks.append(("... the base copy with identical sales at 560,000: at 300,000 bought by its bid (0.80 x 560,000 x chance), "
                   "at 460,000 over it",
                   (ok_1, why_1, round(p1["bid_now"]), abs(p1["chance_n"] - 30) < 0.5, ok_2, why_2.startswith(f"over the bid {_b:,.0f}")),
                   (True, "the equipment rule buys it", round(_b), True, False, True)))
finally:
    EF.excluded = _ex

# ---- the server's full-tab check: a Black Sack goes into the Use tab, the Etc ones into Etc
import central_server as cs  # noqa: E402
_g = cs._group_of
cs._group_of = lambda iid: "etc" if TI.is_etc(iid) else "stat scroll" if 2040000 <= iid <= 2049999 else None
try:
    checks.append(("_order_tab: Black Sack: Mano use, Black Crystal Ore etc, a stat scroll use, another none",
                   [cs._order_tab({"item_id": i}) for i in (MANO, ORE, 2040001, 1002357)], ["use", "etc", "use", None]))
finally:
    cs._group_of = _g

conclude(checks)
