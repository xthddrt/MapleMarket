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
