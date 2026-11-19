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
# 3. throwing stars and bullets (owner, 2026-11-19: "add stars and bullets to buying list with nx and scrolls for now"):
#    item_id // 10000 in RECHARGE; a set is one item at its price (sales.one_set), bought and sold as a piece
RECHARGE = (207, 233)
NOT_ITEMS = ("Hair", "Face", "Skin")   # NX styles in the game data, not tradeable items
# Traded as NX pieces though the game data doesn't mark them NX (owner, 2026-10-16: "we should add Mystery Palette
# Exchange Coupon 2430045 as one of the items we trade"; a Use item, one a slot, from the Cash Shop's palettes). No
# longer bought (time-limited, 14 days: buy_ids, owner 2026-10-17); kept here so one still held is listed as NX.
NX_LIKE = {2430045: "Mystery Palette Exchange Coupon"}
# Bought as usual but never sold: held (owner, 2026-10-16: "we buy and sell nx and stat scrolls. the only items we
# don't sell if we had a buy is ..."; OWNER_DECISIONS 14). Never listed (store.plan) nor among a swap's listings
# (central_server.HOLD_IDS, the same ids: tests/test_three_runners.py checks they match).
HOLD_IDS = {}   # (owner, 2026-11-19: "lets remove all items from hold list. right now there will be no hold list logic";
                #  was White Label Ring 1112100, Angel Halo, Black Cat Beanie, White Choco Bunny, Starlight Heart Scepter,
                #  Ink-and-Wash Thought Bubble Ring, Soft Chocolate Fondue Scepter, Ink-and-Wash Painting Name Tag Ring, Sky
                #  Blue Cat Beanie)


def tradeable_ids(db):
    """{item_id: "stat scroll" | "NX" | "stars"} of the items we trade, from a database's game_items."""
    out = {}
    for item_id, is_cash, sub, untradeable in db.execute(
            "SELECT item_id, is_cash, sub_category, untradeable FROM game_items"):
        if STAT_SCROLL_IDS[0] <= item_id <= STAT_SCROLL_IDS[1]:
            out[item_id] = "stat scroll"
        elif item_id in NX_LIKE:
            out[item_id] = "NX"
        elif item_id // 10000 in RECHARGE and not untradeable:
            out[item_id] = "stars"
        elif is_cash and (sub or "") not in NOT_ITEMS and not untradeable:
            out[item_id] = "NX"
    return out


# Which stat scrolls we BUY: all of them again (owner, 2026-10-14: "lets also remove the restrictions on the stat
# scrolls ... since the new logic already penalize heavily those stat scrolls we excluded ... we can include them
# again"; the buy trigger's slot charge of 2,000 a unit and k = 0.20 keep the cheap and slow ones out). From 2026-10-12
# to 10-14 only attack / magic attack, main stats, pet equipment and accuracy / speed / jump where the slot had none of
# those were bought (research/scrolls/SYNTHESIS_2026-10-12.md); scroll_slot_stat and the lists below are kept for
# research.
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


def time_limited_ids(db):
    """Item ids that expire: the game data's timeLimited flag, or a Cash Shop version that lasts nx_period_days."""
    return {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE info LIKE '%\"timeLimited\": 1%' "
                                     "OR nx_period_days > 0")}


def buy_ids(db):
    """{item_id: "stat scroll" | "NX"} of the items we BUY: every tradeable item (owner, 2026-10-14: all stat scrolls
    again) except the time-limited ones (owner, 2026-10-17: "i plan on not trading time limited items period";
    OWNER_DECISIONS 34). NX items untradable after a transaction are left out by the buyer (nx_trade.py)."""
    limited = time_limited_ids(db)
    return {i: k for i, k in tradeable_ids(db).items() if i not in limited}


def buy_ids_2026_10_12(db):
    """The stat-scroll buy list of 2026-10-12 to 10-14 (for research): tradeable_ids less the scrolls it left out."""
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
