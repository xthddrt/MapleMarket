"""An equipment copy's fair price from its stats (owner, 2026-10-11): the item's fair price (fair_v3, one price for all
its copies) is the price of its typical copy; a copy with better or worse stats is worth more or less, by a fixed
factor per point:

    weapons:                 x 1.15 per attack point (Magic Attack for wands and staves, else Weapon Attack)
    armor and accessories:   x 1.44 per point of STR + DEX + INT + LUK, x 1.045 per point of Weapon Def.

    copy fair = item fair x 10^(score(copy) - typical score of the item)

score = the sum of log10(factor) x the stat's value; the typical score = the median score of the item's sold copies
(verified stats, not scrolled), which is what the item's fair price is the price of.

Fitted on every equipment sale with verified stats on the central server, 2026-10-11 (20,020 sales, 472 items; each
sale's log price against its item's median, unscrolled copies): weapons +14.7% per attack point, armor +43.8% per main
stat point and +4.5% per Weapon Def. point. Sellers' asks on 79,151 listed copies value them alike (+13.6%, +41.6%,
+3.3%). Other stats (HP, MP, Magic Def., accuracy, avoidability, speed, jump) add little and were left out to keep it
simple. On the latest 30% of sales, fitted on the earlier 70%: the price error of weapons 14% smaller (median |log10|
0.079 -> 0.068), armor a little (0.097 -> 0.093). Of 5,806 listed copies at <= 75% of their item's fair, 1,602 (28%)
were cheap only because they're worse copies: at or above 75% of the fair for their own stats.

Scrolled copies (fewer enhancements left than the item has: 1% of sales) and copies without verified stats aren't
priced (None): too few to fit, and an unread stat can't be priced.
"""
import json
import math
import statistics

ATTACK_FACTOR = 1.15      # weapons: per attack point
MAIN_FACTOR = 1.44        # armor and accessories: per point of STR + DEX + INT + LUK
WDEF_FACTOR = 1.045       # armor and accessories: per point of Weapon Def.
MIN_TYPICAL_SALES = 5     # an item's typical score from at least this many sold copies, else its copies aren't priced

WEAPONS = {"Wand", "Bow", "Spear", "Claw", "Dagger", "Polearm", "One-handed Blunt Weapon", "Staff", "Two-handed Sword",
           "One-handed Sword", "Crossbow", "One-handed Axe", "Two-handed Axe", "Two-handed Blunt Weapon", "Knuckle", "Gun"}
MAGIC_WEAPONS = {"Wand", "Staff"}
MAIN_STATS = ("STR", "DEX", "INT", "LUK")


def _value(stats, key):
    v = stats.get(key)
    return v.get("value") if isinstance(v, dict) and isinstance(v.get("value"), (int, float)) else None


def scrolled(stats, upgrade_slots):
    """True if the copy has fewer enhancements left than the item has (scrolled, or a scroll failed); None if unknown."""
    left = _value(stats, "Remaining Enhancements")
    if left is None or not upgrade_slots:
        return None if upgrade_slots else False
    return left < upgrade_slots


def score(stats):
    """The copy's score in log10 price units (see the module's doc), or None if it can't be priced (no type, or a
    weapon without its attack line)."""
    if isinstance(stats, str):
        stats = json.loads(stats)
    if not stats or not stats.get("Type"):
        return None
    if stats["Type"] in WEAPONS:
        atk = _value(stats, "Magic Attack" if stats["Type"] in MAGIC_WEAPONS else "Weapon Attack")
        return None if atk is None else atk * math.log10(ATTACK_FACTOR)
    main = sum(_value(stats, k) or 0 for k in MAIN_STATS)
    return main * math.log10(MAIN_FACTOR) + (_value(stats, "Weapon Def.") or 0) * math.log10(WDEF_FACTOR)


def typical_scores(db):
    """{item_id: median score of its sold copies} (verified stats, unscrolled, at least MIN_TYPICAL_SALES) from a
    database with the central server's sales and game_items tables."""
    slots = dict(db.execute("SELECT item_id, upgrade_slots FROM game_items WHERE category = 'Equip' AND is_cash = 0"))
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


def copy_factor(stats, typical, upgrade_slots):
    """copy fair / item fair for this copy, or None if it can't be priced (unread stats, scrolled, no typical score)."""
    if typical is None or not stats:
        return None
    s = json.loads(stats) if isinstance(stats, str) else stats
    if scrolled(s, upgrade_slots) is not False:
        return None
    sc = score(s)
    return None if sc is None else 10 ** (sc - typical)
