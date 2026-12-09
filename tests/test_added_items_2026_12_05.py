"""The five items and two equipment base copies the owner added on 2026-12-05 ("lets add these items into our list of
tradable items. make sure its integrated properly. and for the two equipments, it is the base versions and any versions
that has fair of 60k or higher"; research/untraded_items): Black Crystal Ore, Piece of Ice, Arwen's Glass Shoe, Black
Sack: Mano and Black Sack: Stumpy on the owner's Etc list (since 2026-12-06 every Etc and Use item but the not-traded list's: trade_items.is_etc, the
Etc S-curve, listed like a scroll),
Black Crystal Ore bought under a stackable's 10,000 minimum (buy_rule.min_fair_ok); Pansy Earrings' and Blue Sauna
Robe's base copies bought under the equipment's minimum (equip_feed.BASE_ANY_FAIR), their other copies not; the
server's full-tab check putting the Black Sacks in the Use tab. Reads this PC's market.db (the game's item table). No
game, no network.

    python tests/test_added_items_2026_12_05.py      ends with FAILURES: n
"""
import json
import os
import re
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
IRON_ORE, PANSY, ROBE = 4010001, 1032012, 1050010
DB = os.path.join(ROOT, "market.db")
if not os.path.exists(DB) or not os.path.getsize(DB):   # (a fresh worktree: this PC's main checkout's)
    DB = os.path.join(os.path.expanduser("~"), "MapleMarket", "market.db")
db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

# ---- on the list, as the game names them
game = {i: (n, c) for i, n, c in db.execute("SELECT item_id, name, category FROM game_items")}
checks.append(("the five, by the game's names and tabs (every Etc and Use item traded since 2026-12-06, less the not-traded list)",
               {i: game[i] for i in (ORE, ICE, SHOE, MANO, STUMPY)},
               {ORE: ("Black Crystal Ore", "Etc"), ICE: ("Piece of Ice", "Etc"), SHOE: ("Arwen's Glass Shoe", "Etc"),
                MANO: ("Black Sack: Mano", "Use"), STUMPY: ("Black Sack: Stumpy", "Use")}))
buy = TI.buy_ids(db)
checks.append(("... on the buy list as 'etc' (Black Crystal Ore kept off the not-traded list: owner, 2026-12-06); Iron Ore on it, not",
               ([buy.get(i) for i in (ORE, ICE, SHOE, MANO, STUMPY)], IRON_ORE in buy, TI.not_traded(IRON_ORE), TI.not_traded(ORE)),
               (["etc"] * 5, False, True, False)))
checks.append(("... on the Etc S-curve", [BR.s_curve(True, i) for i in (ORE, MANO)], [(0.1478, 1.2, 2_461, 8.0)] * 2))

# ---- Black Crystal Ore under a stackable's 10,000 minimum: the profit an offer must bring (buy_rule.MIN_PROFIT) decides
MF = dict(BR.SAVED)
F = 3_307.0
lim = BR.limit_price(MF, True, F, 4e6, item_id=ORE)
checks.append(("min_fair_ok at fair 3,307: Black Crystal Ore yes, Iron Ore (not on the list) no, a piece yes",
               (BR.min_fair_ok(True, F, ORE), BR.min_fair_ok(True, F, IRON_ORE), BR.min_fair_ok(False, F)), (True, False, True)))
checks.append(("its bid: the Etc curve's cap, 0.80 x 3,307 (2,646; the list price is fair since 2026-12-07); Iron Ore's none", (round(lim), BR.limit_price(MF, True, F, 4e6, item_id=IRON_ORE)),
               (round(0.80 * F), 0.0)))
checks.append(("100 at 2,000: bought whole (they bring 10,000+); 5 at 2,000: not (under 10,000); 100 at 2,700: over the bid",
               (BR.units_trigger(MF, True, 100, F, 2_000, 4e6, item_id=ORE), BR.units_trigger(MF, True, 5, F, 2_000, 4e6, item_id=ORE),
                BR.units_trigger(MF, True, 100, F, 2_700, 4e6, item_id=ORE)), (100, 0, 0)))
checks.append(("... and Iron Ore at the same: never", BR.units_trigger(MF, True, 100, F, 2_000, 4e6, item_id=IRON_ORE), 0))
checks.append(("the others keep a stackable's 10,000 minimum: the One-Handed Catalyst or Piece of Ice at 9,999 no, at 23,929 yes",
               (BR.min_fair_ok(True, 9_999, 4130000), BR.min_fair_ok(True, 9_999, ICE), BR.min_fair_ok(True, 23_929, 4130000)),
               (False, False, True)))

# ---- the buyer's own check of an order (a PC on older code would send none for Black Crystal Ore)
import buyer  # noqa: E402
row = {"item_id": ORE, "kind": "stackable", "fair": F, "sell_at": F, "sigma_log10": 0.1, "group": "Etc"}
_saved = (buyer.feed, buyer.rule_params)
buyer.feed = lambda: {ORE: row}
buyer.rule_params = lambda: MF
try:
    got = buyer.order_units({"item_id": ORE, "item_name": "Black Crystal Ore", "price": 200_000, "bundle_size": 100, "units": 100})
    checks.append(("buyer.order_units: an order of 100 Black Crystal Ore at 2,000 each is taken (not 'under 10,000')", got[0], 100))
finally:
    buyer.feed, buyer.rule_params = _saved

# ---- the two equipments: the base copy at any list fair, the others only at equip_feed.MIN_FAIR+ (100,000 since 12-09)
cols = {"CD": "critical_damage", "MDEF": "magic_def", "MP": "max_mp", "HP": "max_hp", "WDEF": "weapon_def", "STR": "str",
        "DEX": "dex", "INT": "int", "LUK": "luk"}
for iid in (PANSY, ROBE):
    r = db.execute(f"SELECT upgrade_slots, {', '.join(cols.values())} FROM game_items WHERE item_id = ?", (iid,)).fetchone()
    base = EF.key_of({k: v for k, v in zip(cols, r[1:]) if v}, r[0])
    checks.append((f"BASE_ANY_FAIR[{game[iid][0]}]: the game's own stats and slots", EF.BASE_ANY_FAIR[iid], base))
D = 86_400_000
sales = {"s": [[56_000, "a", "01", 1 * D], [56_000, "b", "02", 2 * D], [56_000, "c", "03", 3 * D]], "a": []}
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
    checks.append(("Pansy Earrings' base copy, list fair under the minimum: bought at 10,000", (ok_b, p["sell"] < EF.MIN_FAIR), (True, True)))
    checks.append(("... a copy with 36 MDEF (not the base): 'under' the minimum as before",
                   (ok_o, why_o.endswith(f"under {EF.MIN_FAIR:,}")), (False, True)))
    checks.append(("... another item's copy with the same stats: 'under' the minimum as before",
                   (ok_x, why_x.endswith(f"under {EF.MIN_FAIR:,}")), (False, True)))
    ok_hi, _, _ = EF.decide(table, PANSY, base_stats, p["bid"] + 1, "x", None, now_ms=3.5 * D)
    checks.append(("... the base copy over its S-curve bid: not bought", ok_hi, False))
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

# ---- the Deviation tab: Black Crystal Ore at any fair, as the buyer (the export's meta.any_fair, the page's own default)
page = open(os.path.join(ROOT, "review", "deviation.html"), encoding="utf-8").read()
xd = open(os.path.join(ROOT, "research", "optimize", "export_deviation.py"), encoding="utf-8").read()
m = re.search(r'let ANY_FAIR = new Set\((\[[^\]]*\])\);', page)
checks.append(("the Deviation tab: ANY_FAIR's names (built in and from the export), no minimum fair for them",
               (m and json.loads(m.group(1)), '"any_fair": sorted(trade_items.ANY_FAIR.values())' in xd,
                "if (m.any_fair) ANY_FAIR = new Set(m.any_fair);" in page, "ANY_FAIR.has(r.item) ? 0 :" in page),
               (sorted(TI.ANY_FAIR.values()), True, True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
