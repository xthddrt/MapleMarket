"""The five items and two equipment base copies the owner added on 2026-12-05 ("lets add these items into our list of
tradable items. make sure its integrated properly. and for the two equipments, it is the base versions and any versions
that has fair of 60k or higher"; research/untraded_items): Black Crystal Ore, Piece of Ice, Arwen's Glass Shoe, Black
Sack: Mano and Black Sack: Stumpy on the owner's Etc list (since 2026-12-06 every Etc and Use item but the not-traded
list's: trade_items.is_etc, listed like a scroll), Black Crystal Ore bought under a stackable's 10,000 minimum (buy_rule.min_fair_ok); Pansy Earrings' and Blue Sauna
Robe's base copies bought under the equipment's minimum until 2026-12-10 (owner: "yes drop the exception": now every
copy of them needs equip_feed.MIN_FAIR, as any equipment); the
server's full-tab check putting the Black Sacks in the Use tab. Reads this PC's market.db (the game's item table). No
game, no network.

    python tests/test_added_items_2026_12_05.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("MARKET_ROOT", tempfile.mkdtemp(prefix="mm_new_items_"))
os.environ.setdefault("MARKET_DB", os.path.join(os.environ["MARKET_ROOT"], "central.db"))
import buy_rule as BR  # noqa: E402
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

# ---- Black Crystal Ore under a stackable's 10,000 minimum: the profit an offer must bring (buy_rule.MIN_PROFIT) decides
MF = dict(BR.SAVED)
F = 3_307.0
lim = BR.limit_price(MF, True, F, 4e6, item_id=ORE)
# no fair floor since 2026-12-13 (owner: "lets remove minimum fair floors rule"; OWNER_DECISIONS 201): Iron Ore too
checks.append(("min_fair_ok at fair 3,307: Black Crystal Ore yes, Iron Ore yes (no floor since 2026-12-13), a piece yes",
               (BR.min_fair_ok(True, F, ORE), BR.min_fair_ok(True, F, IRON_ORE), BR.min_fair_ok(False, F)), (True, True, True)))
checks.append(("its bid: the Etc curve's cap, 0.80 x 3,307 (2,646; the list price is fair since 2026-12-07); Iron Ore's the same "
               "(no floor)", (round(lim), round(BR.limit_price(MF, True, F, 4e6, item_id=IRON_ORE))),
               (round(0.80 * F), round(0.80 * F))))
checks.append(("100 at 2,000: under the bid, but one unit brings ~1,200, under MIN_PROFIT a unit (per unit since 2026-12-10): "
               "not a buy, 100 or 5; 100 at 2,700: over the bid",
               (BR.is_buy(MF, True, F, 2_000, 4e6, item_id=ORE), BR.units_trigger(MF, True, 100, F, 2_000, 4e6, item_id=ORE),
                BR.units_trigger(MF, True, 5, F, 2_000, 4e6, item_id=ORE),
                BR.units_trigger(MF, True, 100, F, 2_700, 4e6, item_id=ORE)), (True, 0, 0, 0)))
checks.append(("... and Iron Ore at the same: never", BR.units_trigger(MF, True, 100, F, 2_000, 4e6, item_id=IRON_ORE), 0))
checks.append(("no stackable minimum for the others either (since 2026-12-13): the One-Handed Catalyst or Piece of Ice at "
               "9,999 yes, at 23,929 yes",
               (BR.min_fair_ok(True, 9_999, 4130000), BR.min_fair_ok(True, 9_999, ICE), BR.min_fair_ok(True, 23_929, 4130000)),
               (True, True, True)))

# ---- the buyer's own check of an order (a PC on older code would send none for Black Crystal Ore)
import buyer  # noqa: E402
row = {"item_id": ORE, "kind": "stackable", "fair": F, "sell_at": F, "sigma_log10": 0.1, "group": "Etc"}
_saved = (buyer.feed, buyer.rule_params)
buyer.feed = lambda: {ORE: row}
buyer.rule_params = lambda: MF
try:
    got = buyer.order_units({"item_id": ORE, "item_name": "Black Crystal Ore", "price": 200_000, "bundle_size": 100, "units": 100})
    checks.append(("buyer.order_units: an order of 100 Black Crystal Ore at 2,000 each is declined for its unit's profit "
                   "(per unit since 2026-12-10), not for 'under 10,000'",
                   (got[0], "under 10,000" in got[1], got[1].startswith("a unit bringing")), (0, False, True)))
finally:
    buyer.feed, buyer.rule_params = _saved

# ---- the two equipments: every copy only at equip_feed.MIN_FAIR+ (100,000 since 12-09), the base copy too since 12-10
checks.append(("BASE_ANY_FAIR: empty (no copy bought under the minimum)", EF.BASE_ANY_FAIR, {}))
D = 86_400_000
sales = {"s": [[56_000, "a", "01", 1 * D], [56_000, "b", "02", 2 * D], [56_000, "c", "03", 3 * D]], "a": [],
         "ns": 30.0, "nt": 3 * D}   # (a busy copy, as these are: sales N x fair over the 1M filter, buy_rule.TRADED_MIN)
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
    # (no equipment fair floor since 2026-12-13, EF.MIN_FAIR 0, OWNER_DECISIONS 201: every copy by its bid alone)
    checks.append(("Pansy Earrings' base copy: no floor since 2026-12-13, bought at 10,000 by its bid",
                   (ok_b, why_b.endswith(f"under {EF.MIN_FAIR:,}"), p["sell"] < EF.MIN_FAIR), (True, False, False)))
    checks.append(("... a copy with 36 MDEF (not the base): the same, no floor",
                   (ok_o, why_o.endswith(f"under {EF.MIN_FAIR:,}")), (True, False)))
    checks.append(("... another item's copy with the same stats: the same, no floor",
                   (ok_x, why_x.endswith(f"under {EF.MIN_FAIR:,}")), (True, False)))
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

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
