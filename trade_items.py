"""The items we trade (owner, 2026-10-11): only

    1. stat-boosting scrolls: every equipment scroll "Improves <stat> on <equipment>", game ids 2040000-2049999
       (52 kinds x Lesser / Intermediate / Greater / Chaos, Pet Equip Speed / Jump included: 208 items);
    2. NX items: every tradeable item the game marks NX (is_cash): NX clothing, accessories and weapons, NX use items
       (coupons, AP / SP Reset Scrolls, ...), pets and pet equipment; not hair, face or skin styles (not items).

Equipment isn't traded (owner: "equipment trading is a losing action"), nor anything else. Every PC still scrapes and
stores everything; only buying (buyer.py) and the strategy go by this list. The list as of 2026-10-11, with each item's
market activity: trade_items_2026-10-11.csv.
"""
STAT_SCROLL_IDS = (2040000, 2049999)
NOT_ITEMS = ("Hair", "Face", "Skin")   # NX styles in the game data, not tradeable items


def tradeable_ids(db):
    """{item_id: "stat scroll" | "NX"} of the items we trade, from a database's game_items."""
    out = {}
    for item_id, is_cash, sub, untradeable in db.execute(
            "SELECT item_id, is_cash, sub_category, untradeable FROM game_items"):
        if STAT_SCROLL_IDS[0] <= item_id <= STAT_SCROLL_IDS[1]:
            out[item_id] = "stat scroll"
        elif is_cash and (sub or "") not in NOT_ITEMS and not untradeable:
            out[item_id] = "NX"
    return out


# Which stat scrolls we BUY (owner, 2026-10-12, after research/scrolls/SYNTHESIS_2026-10-12.md: the offensive and
# main stats are what sells): attack and magic attack, the main stats (STR / DEX / INT / LUK) and pet equipment
# scrolls; accuracy, speed and jump only for an equipment slot that has none of those (Hat and Shield Accuracy, Shoes
# Speed and Jump); never DEF, HP / MP, evasion, crit or magic / weapon DEF. What we already hold is still sold
# (tradeable_ids: the store, the profit ledger and the fair's fit go by that).
SCROLL_STATS = ("Magic Attack", "Attack", "STR", "DEX", "INT", "LUK", "Accuracy", "Speed", "Jump", "Evasion",
                "Crit. Rate", "Crit. Damage", "Magic Def.", "Weapon Def.", "DEF", "HP", "MP")   # (longest match first)
BUY_STATS = ("Magic Attack", "Attack", "STR", "DEX", "INT", "LUK")
BUY_IF_SLOT_HAS_NONE = ("Accuracy", "Speed", "Jump")


def scroll_slot_stat(name):
    """(equipment slot, stat) of a stat scroll's name ("Hat Accuracy Scroll: Lesser" -> ("Hat", "Accuracy")), or None."""
    head = name.split(" Scroll")[0]
    for stat in SCROLL_STATS:
        if head.endswith(" " + stat):
            return head[:-len(stat) - 1], stat
    return None


def buy_ids(db):
    """{item_id: "stat scroll" | "NX"} of the items we BUY: tradeable_ids less the stat scrolls the rule above leaves."""
    ids = tradeable_ids(db)
    names = {i: n for i, n in db.execute("SELECT item_id, name FROM game_items WHERE item_id BETWEEN ? AND ?",
                                         STAT_SCROLL_IDS) if i in ids}
    parsed = {i: scroll_slot_stat(n) for i, n in names.items()}
    top_slots = {ss[0] for ss in parsed.values() if ss and ss[1] in BUY_STATS}
    for i, n in names.items():
        ss = parsed[i]
        buy = (n.startswith("Pet Equip") or (ss is not None and (ss[1] in BUY_STATS or
                                                                  (ss[1] in BUY_IF_SLOT_HAS_NONE and ss[0] not in top_slots))))
        if not buy:
            del ids[i]
    return ids
