"""An equipment copy's fair price from its stats (owner, 2026-10-11): how copies were priced before equip_feed.py went by
the sales of identical ones. No live code uses it now: only the research and tests/test_buyer_rules.py (load_slots).

The item's fair price (one for all its copies) is the price of its typical copy; a copy with better or worse stats is
worth more or less, by a fixed factor per point:

    weapons:                 x 1.148 per attack point (Magic Attack for wands and staves, else Weapon Attack)
    armor and accessories:   x 1.389 per point of STR + DEX + INT + LUK, x 1.038 per point of Weapon Def.

    copy fair = item fair x 10^(score(copy) - typical score of the item)

score = the sum of log10(factor) x the stat's value; the typical score = the median score of the item's sold copies
(verified stats, not scrolled), which is what the item's fair price is the price of. Other stats (HP, MP, Magic Def.,
accuracy, avoidability, speed, jump) add little and are left out.

Only unscrolled copies are priced (every enhancement slot left; 168 of 20,020 sales were scrolled): a scrolled copy, one
whose enhancements or the item's slots aren't known, and one without verified stats get None. Only real equipment (game
category Equip): a chair isn't priced by stats.
"""
import json
import math
import statistics

# Fitted on sales and asks together (owner, 2026-10-11; research/fairprice/equip_factor_fit.py)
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
    """For the equipment details of research/backtest/export_web.py: ({sale_id: (factor, label)}, {listing_id: (factor,
    label)}, {item_id: typical label}) of regular equipment copies with stats. factor: against the item's typical copy
    (typical_scores), or None (scrolled, unverified, or too few sold copies to know the typical one). label: describe()
    + " (scrolled)", or " (scrolled n×)" with the game server's count of scrolls that took, + " (unverified)"."""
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
