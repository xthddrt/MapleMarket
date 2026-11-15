"""An equipment copy's fair price from its stats (owner, 2026-10-11): the item's fair price (fair_v3, one price for all
its copies) is the price of its typical copy; a copy with better or worse stats is worth more or less, by a fixed
factor per point:

    weapons:                 x 1.148 per attack point (Magic Attack for wands and staves, else Weapon Attack)
    armor and accessories:   x 1.389 per point of STR + DEX + INT + LUK, x 1.038 per point of Weapon Def.
    (fitted on sales and asks, 2026-10-11; see the constants below)

    copy fair = item fair x 10^(score(copy) - typical score of the item)

score = the sum of log10(factor) x the stat's value; the typical score = the median score of the item's sold copies
(verified stats, not scrolled), which is what the item's fair price is the price of.

Fitted on every UNSCROLLED equipment sale with verified stats on the central server, 2026-10-11 (19,374 sales in
items with 8+; scrolled copies left out everywhere, the item's own median price too; each stat as its deviation from
the item's mean copy): weapons x1.169 per attack point, armor x1.410 per main stat point and x1.047 per Weapon Def.
point; the same without the mac's data (x1.166, x1.407, x1.046) and on desk1's or desk2's alone (x1.164-1.170,
x1.412, x1.045-1.049). (A first fit with scrolled copies in the items' median prices: x1.147, x1.438, x1.045.)
Sellers' asks on 79,151 listed copies value them alike (+13.6%, +41.6%, +3.3%). Other stats (HP, MP, Magic Def., accuracy, avoidability, speed, jump) add little and were left out to keep it
simple. On the latest 30% of sales, fitted on the earlier 70%: the price error of weapons 14% smaller (median |log10|
0.079 -> 0.068), armor a little (0.097 -> 0.093). Of 5,806 listed copies at <= 75% of their item's fair, 1,602 (28%)
were cheap only because they're worse copies: at or above 75% of the fair for their own stats.

Only unscrolled copies are priced (owner, 2026-10-11: every enhancement slot left; 168 of 20,020 sales were scrolled):
a scrolled copy, one whose enhancements or the item's slots aren't known, and one without verified stats get None (not
bought). Only real equipment (game category Equip): a chair isn't priced by stats.
"""
import json
import math
import statistics

# Fitted on SALES AND ASKS together (owner, 2026-10-11: "fit on both"; research/fairprice/equip_factor_fit.py: 20,083
# unscrolled verified sales + 63,168 asks, one per physical listing, each against its own item's mean sale or ask):
# sales only x1.169 / x1.410 / x1.047, asks only x1.143 / x1.384 / x1.036; out of sample the same accuracy (median
# |error| of later sales 20.7% either way, 22.4% without stats). Was x1.17 / x1.41 / x1.045 (sales only).
ATTACK_FACTOR = 1.148     # weapons: per attack point
MAIN_FACTOR = 1.389       # armor and accessories: per point of STR + DEX + INT + LUK
WDEF_FACTOR = 1.038       # armor and accessories: per point of Weapon Def.
MIN_TYPICAL_SALES = 5     # an item's typical score from at least this many sold copies, else its copies aren't priced

WEAPONS = {"Wand", "Bow", "Spear", "Claw", "Dagger", "Polearm", "One-handed Blunt Weapon", "Staff", "Two-handed Sword",
           "One-handed Sword", "Crossbow", "One-handed Axe", "Two-handed Axe", "Two-handed Blunt Weapon", "Knuckle", "Gun"}
MAGIC_WEAPONS = {"Wand", "Staff"}
MAIN_STATS = ("STR", "DEX", "INT", "LUK")


def _value(stats, key):
    v = stats.get(key)
    return v.get("value") if isinstance(v, dict) and isinstance(v.get("value"), (int, float)) else None


def scrolled(stats, upgrade_slots):
    """True if the copy has fewer enhancements left than the item has (scrolled, or a scroll failed); False if it has all
    of them (or the item has none); None if unknown: the item's slots aren't known (None), or the copy's line wasn't read."""
    if upgrade_slots is None:
        return None
    if upgrade_slots == 0:
        return False
    left = _value(stats, "Remaining Enhancements")
    return None if left is None else left != upgrade_slots   # (more left than the item has: a misread, not priced)


def load_slots(db):
    """{item_id: upgrade slots (None: not known)} of the regular equipment in a database's game_items."""
    return dict(db.execute("SELECT item_id, upgrade_slots FROM game_items WHERE category = 'Equip' AND is_cash = 0"))


def score(stats, factors=None):
    """The copy's score in log10 price units (see the module's doc), or None if it can't be priced (no type, or a
    weapon without its attack line). factors: {"attack", "main", "wdef"} (default: this module's): a score is only
    comparable with a typical score made with the same factors (it's absolute: attack x log10(factor))."""
    atk_f, main_f, wdef_f = ((factors["attack"], factors["main"], factors["wdef"]) if factors
                             else (ATTACK_FACTOR, MAIN_FACTOR, WDEF_FACTOR))
    if isinstance(stats, str):
        stats = json.loads(stats)
    if not stats or not stats.get("Type"):
        return None
    if stats["Type"] in WEAPONS:
        atk = _value(stats, "Magic Attack" if stats["Type"] in MAGIC_WEAPONS else "Weapon Attack")
        return None if atk is None else atk * math.log10(atk_f)
    main = sum(_value(stats, k) or 0 for k in MAIN_STATS)
    return main * math.log10(main_f) + (_value(stats, "Weapon Def.") or 0) * math.log10(wdef_f)


def typical_scores(db):
    """{item_id: median score of its sold copies} (verified stats, unscrolled, at least MIN_TYPICAL_SALES) from a
    database with the central server's sales and game_items tables."""
    slots = load_slots(db)
    by = {}
    for item_id, stats in db.execute("SELECT item_id, stats FROM sales WHERE category = 'Equip' AND is_cash = 0 "
                                     "AND stats_checked = 1 AND stats IS NOT NULL AND item_id IS NOT NULL"):
        s = json.loads(stats)
        if item_id not in slots or scrolled(s, slots[item_id]) is not False:
            continue
        sc = score(s)
        if sc is not None:
            by.setdefault(item_id, []).append(sc)
    return {i: statistics.median(v) for i, v in by.items() if len(v) >= MIN_TYPICAL_SALES}


def copy_factor(stats, typical, upgrade_slots, factors=None):
    """copy fair / item fair for this copy, or None if it can't be priced (unread stats, scrolled, no typical score).
    factors: the ones the typical score was made with (the live buyer: the feed's meta equip_factors; 2026-10-11 a
    scraper on x1.17 against a feed on x1.148 priced a typical 62-attack Wizard Wand at x3.24)."""
    if typical is None or not stats:
        return None
    s = json.loads(stats) if isinstance(stats, str) else stats
    if scrolled(s, upgrade_slots) is not False:
        return None
    sc = score(s, factors)
    return None if sc is None else 10 ** (sc - typical)


def describe(stats):
    """A copy's pricing stats in a few words ("33 Weapon Attack"; "STR+DEX+INT+LUK 4, W.Def 32"), or None."""
    if isinstance(stats, str):
        stats = json.loads(stats)
    if not stats or not stats.get("Type"):
        return None
    if stats["Type"] in WEAPONS:
        k = "Magic Attack" if stats["Type"] in MAGIC_WEAPONS else "Weapon Attack"
        v = _value(stats, k)
        return None if v is None else f"{v:g} {k}"
    return f"STR+DEX+INT+LUK {sum(_value(stats, k) or 0 for k in MAIN_STATS):g}, W.Def {_value(stats, 'Weapon Def.') or 0:g}"


def copy_labels(db):
    """For the website's equipment details (owner, 2026-10-11): ({sale_id: (factor, label)}, {listing_id: (factor,
    label)}, {item_id: typical label}) of regular equipment copies with stats, factor against the item's typical copy
    (the median score of its sold unscrolled copies, all of them: a display, not a decision) or None (scrolled, too
    few sold copies to know the typical one), label = describe() (+ " (scrolled)", or " (scrolled n×)" with the game
    server's count of scrolls that took, 2026-11-15)."""
    slots = load_slots(db)
    typ = typical_scores(db)
    rows = {}
    have = {r[1] for r in db.execute("PRAGMA table_info(listings)")}   # (a snapshot from before listings.upgrades: NULL)
    for table, up in (("sales", "(SELECT upgrades FROM listings WHERE listings.id = sales.listing_id)"), ("listings", "upgrades")):
        out = {}
        for i, iid, st, ok, n_up in db.execute(f"SELECT id, item_id, stats, stats_checked, {up if 'upgrades' in have else 'NULL'} "
                                               f"FROM {table} WHERE stats IS NOT NULL AND item_id IS NOT NULL"):
            if iid not in slots:
                continue
            x = json.loads(st)
            lab = describe(x)
            if lab is None:
                continue
            sc = True if n_up else scrolled(x, slots[iid])
            f = None
            if sc is False and ok == 1 and iid in typ:
                v = score(x)
                f = None if v is None else 10 ** (v - typ[iid])
            out[int(i)] = (f, lab + (f" (scrolled {n_up}×)" if n_up else " (scrolled)" if sc else "") + ("" if ok == 1 else " (unverified)"))
        rows[table] = out
    # the typical copy in words: the median stat values of the item's sold unscrolled verified copies
    by = {}
    for iid, st in db.execute("SELECT item_id, stats FROM sales WHERE stats_checked = 1 AND stats IS NOT NULL "
                              "AND item_id IS NOT NULL"):
        if iid in typ:
            x = json.loads(st)
            if scrolled(x, slots.get(iid)) is False and x.get("Type"):
                w = x["Type"] in WEAPONS
                k = "Magic Attack" if x["Type"] in MAGIC_WEAPONS else "Weapon Attack"
                by.setdefault(iid, []).append((w, k, _value(x, k), sum(_value(x, m) or 0 for m in MAIN_STATS),
                                               _value(x, "Weapon Def.") or 0))
    labels = {}
    for iid, v in by.items():
        w, k = v[0][0], v[0][1]
        if w:
            a = [r[2] for r in v if r[2] is not None]
            labels[iid] = f"{statistics.median(a):g} {k}" if a else None
        else:
            labels[iid] = (f"STR+DEX+INT+LUK {statistics.median([r[3] for r in v]):g}, "
                           f"W.Def {statistics.median([r[4] for r in v]):g}")
    return rows["sales"], rows["listings"], labels
