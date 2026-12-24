"""The items we trade (owner, 2026-10-11): only

    1. stat-boosting scrolls: every equipment scroll "Improves <stat> on <equipment>", game ids 2040000-2049999
       (52 kinds x Lesser / Intermediate / Greater / Chaos, Pet Equip Speed / Jump included: 208 items);
    2. NX items: every tradeable item the game marks NX (is_cash): NX clothing, accessories and weapons, NX use items
       (coupons, AP / SP Reset Scrolls, ...), pets and pet equipment; not hair, face or skin styles (not items);
    3. throwing stars and bullets (2026-11-19); 4. every Etc and Use item (2026-12-06; is_etc), not Setup items.
Less the not-traded list (owner, 2026-12-06: "everything outside of this list will be in the list of no-traded";
NOT_TRADED, not_traded.json): the items seen sold that fail the owner's rules. An item never seen is traded ("by nature
items we have never seen before if it is not in our not-trade list or is expiry or untradable all are traded").

Equipment isn't traded (owner: "equipment trading is a losing action"; by its own rule since 2026-11-21: equip_feed.py),
nor anything else. Every PC still scrapes and
stores everything; only buying (buyer.py) and the strategy go by this list. The list as of 2026-10-11, with each item's
market activity: trade_items_2026-10-11.csv.
"""
import json
import os

# Our own stores' sellers (the characters). Their sales and listings count in the market's data as anyone's since
# 2026-12-15 (OWNER_DECISIONS 251); they are never something for us to buy: no buy orders (buyer.own_store), no rows in
# the Deviation and Equipment tabs. "Thrift": Thrifty's name cut short. Counterfeits,
# the buyer/seller account on linux-home-2-D, 2026-12-01 (HOME-1's review: a scraper would have sent a buy order for its
# store). Illusionists, the buyer/seller account on mini-6 :6 (mini-6.1-buyer), 2026-12-04: its store "Cheap" lists what
# Counterfeits traded it. Not money_swap.ACCOUNTS: those turn the October swap logic on.
OUR_SELLERS = ("AMWF", "Thrifty", "Thrift", "Brahma", "Counterfeits", "Illusionists")
# Sellers' account numbers (a shop header's seller_id) whose shops are never opened and whose offers are never ordered
# (owner, 2026-12-04: "add logic that we skip all shops with that seller number"): 198114893, the bait-and-switch seller
# (moobz 2026-12-02; Unpurrbanger 2026-12-04, order 1198: a Gloves Attack Scroll swapped for a Magic Attack one).
BLOCKED_SELLER_IDS = (198114893,)
STAT_SCROLL_IDS = (2040000, 2049999)
# The summoning sacks (Black Sack: Mano, Stumpy, Mushmom, ...; the game's 2100xxx): Use items listed ahead of the scrolls
# (owner, 2026-12-11: "i want to have the logic the sacks like stumpy or whatever sacks go above scrolls. not under it";
# OWNER_DECISIONS 197): store.list_order and storage_policy.to_take.
SACK_IDS = (2100000, 2109999)


def is_sack(item_id):
    """A summoning sack (SACK_IDS)."""
    try:
        return SACK_IDS[0] <= int(item_id) <= SACK_IDS[1]
    except (TypeError, ValueError):
        return False
# 3. throwing stars and bullets (owner, 2026-11-19: "add stars and bullets to buying list with nx and scrolls for now"):
#    item_id // 10000 in RECHARGE; a set is one item at its price (sales.one_set), bought and sold as a piece
# The not-traded list (owner, 2026-12-06): the items seen sold since 11-09 that fail the owner's rules ("1. We trade all NX
# items that isn't untradable after trade or expiring 2. We trade all ETC items that are 20k fair or higher. 3. We trade
# all scrolls with Median Price 10k or higher (last 7 days). One exception is Gloves for attack Chaos ... 4. We don't
# trade any SETUP items. 5. We trade all Stars 200K fair or higher 6. We trade all USE items 100k or more"), made by
# research/trade_list/build_not_traded.py: never bought; one we hold goes to an NPC (store.npc_sell). It replaces the
# top-140 stat scroll cut and the owner's Etc list (ETC_IDS) of 2026-11-30 / 12-05.
NOT_TRADED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "not_traded.json")
with open(NOT_TRADED_FILE, encoding="utf-8") as _f:
    NOT_TRADED = {int(k): v[0] for k, v in json.load(_f)["excluded"].items()}
RECHARGE = (207, 233)
NOT_ITEMS = ("Hair", "Face", "Skin")   # NX styles in the game data, not tradeable items
# Traded as NX pieces though the game data doesn't mark them NX (owner, 2026-10-16: "we should add Mystery Palette
# Exchange Coupon 2430045 as one of the items we trade"; a Use item, one a slot, from the Cash Shop's palettes). No
# longer bought (time-limited, 14 days: buy_ids, owner 2026-10-17); kept here so one still held is listed as NX.
NX_LIKE = {2430045: "Mystery Palette Exchange Coupon"}
# Bought as usual but never sold: held (owner, 2026-10-16: "we buy and sell nx and stat scrolls. the only items we
# don't sell if we had a buy is ..."; OWNER_DECISIONS 14). Never listed (store.plan) nor among a swap's listings
# (central_server.HOLD_IDS, the same ids, for the retired swap).
# (owner, 2026-12-08: "lets put a few items on the buy and hold list": the top pieces of each fashion crate by fair; both
#  White Label Ring ids, the crate's 1112222 and 1112100, share the name; 2026-11-19 the list was emptied)
# (owner, 2026-12-16: "for my held list, i want to remove everything on that list and only have 3 items": the two NX
#  below and one Work Gloves variant, HOLD_COPIES; the 20 before, crate pieces and NX at a fair of 1M+, are sold again)
# (owner, 2026-12-23: "add GFA 60% in that list", the ones we had to resell too; OWNER_DECISIONS 316)
HOLD_IDS = {
            1112223: 'Ink-and-Wash Painting Name Tag Ring',
            1702048: 'Soft Chocolate Fondue Scepter',
            2040801: 'Gloves Attack Scroll: Intermediate',
}
# Equipment held by the copy, not the item (equip_feed.copy_key: stats and slots left): Work Gloves WATK 10, WDEF 6, CR 2,
# 0 slots (owner, 2026-12-16); every other Work Gloves is sold as usual.
HOLD_COPIES = {1082000: {'[[["CR", 2], ["WATK", 10], ["WDEF", 6]], 0]'}}
# Their short names on the Buyers tab (owner, 2026-12-17: "WG, IN, CS for the 3 items and the count"; GFA since 12-23). Held ones always go
# into storage and never come out (storage_policy).
HOLD_SHORT = {1082000: "WG", 1112223: "IN", 1702048: "CS", 2040801: "GFA"}
# Anything else got at a fair of this much a unit or more is sold only with the owner's OK (owner, 2026-12-24: "all items that
# are 5mil fair or higher require my explicit approval to sell. So just group them in held list and under others"; "The only
# check is if at time of got item it was 5m+"; OWNER_DECISIONS 324): held like the list above until then (sell_ok.waits; the
# Buyers tab's Held, Others). Bought as usual. SELL_OK_FROM: items told apart by their id alone (not equipment), got since then.
SELL_OK_FAIR = 5_000_000
SELL_OK_FROM = 1_798_092_000   # 2026-12-24 00:00 CST (epoch s)


def held_key(item_id, key=None):
    """On the owner's hold list (bought at pricing.HOLD_BID, never sold): the item (HOLD_IDS), or an equipment copy whose
    key (equip_feed.copy_key; an order's low key "id|copy key" too) is in HOLD_COPIES."""
    if item_id is None:
        return False
    if int(item_id) in HOLD_IDS:
        return True
    if key and "|" in str(key):
        key = str(key).split("|", 1)[1]
    return bool(key) and key in HOLD_COPIES.get(int(item_id), ())



GROUPS = ("Equipment", "NX", "Pet", "Throwing Stars", "Bullets", "Scroll", "Use", "Setup", "Etc")


def item_group(item_id, category, is_cash):
    """What an item is (owner, 2026-11-28: "stars are stars and nx is nx"): Throwing Stars and Bullets (RECHARGE), Scroll
    (a stat scroll), Pet, NX (the game's is_cash, a Cash tab item, or NX_LIKE), else the game's tab: Equipment, Use,
    Setup, Etc. Unknown: not in the game's item table. (The feed's kind is how an item is sold, a separate thing:
    stars are an "NX piece" there, one set a slot.)"""
    head = int(item_id) // 10000
    if head == RECHARGE[0]:
        return "Throwing Stars"
    if head == RECHARGE[1]:
        return "Bullets"
    if STAT_SCROLL_IDS[0] <= int(item_id) <= STAT_SCROLL_IDS[1]:
        return "Scroll"
    if category == "Pet":
        return "Pet"
    if is_cash or int(item_id) in NX_LIKE or category == "Cash":
        return "NX"
    return {"Equip": "Equipment", "Use": "Use", "Setup": "Setup", "Etc": "Etc"}.get(category, "Unknown")


def item_tags(period_days=0, time_limited=False, untradeable=False, one_of_a_kind=False, after_trade=None, nx_like=False):
    """An item's sub-kinds (owner, 2026-11-28: "untradable after a trade, time limited, etc"): time-limited (the game's
    timeLimited, or a Cash Shop version lasting period_days), untradable after a trade (its tooltip says so: nx_trade;
    after_trade 1, 0 says tradable, None not read), untradeable (the game's tradeBlock), one of a kind, traded as NX."""
    tags = []
    if period_days:
        tags.append(f"time-limited ({period_days} days)")
    elif time_limited:
        tags.append("time-limited")
    if after_trade == 1:
        tags.append("untradable after a trade")
    if untradeable:
        tags.append("untradeable")
    if one_of_a_kind:
        tags.append("one of a kind")
    if nx_like:
        tags.append("traded as NX")
    return tags


def item_records(db):
    """{item_id: {"group", "tags"}} of every item in db's game_items, with the NX tooltip reads (nx_trade_reads, the newest
    read of an item; the server's) when db has them."""
    after = {}
    try:
        for iid, untradable in db.execute("SELECT item_id, untradable FROM nx_trade_reads ORDER BY id"):
            after[iid] = untradable
    except Exception:   # noqa: BLE001  (a PC's database: no reads table)
        pass
    out = {}
    for iid, cat, cash, period, untr, one, timed in db.execute(
            "SELECT item_id, category, is_cash, nx_period_days, untradeable, one_of_a_kind, "
            "info LIKE '%\"timeLimited\": 1%' FROM game_items"):
        out[iid] = {"group": item_group(iid, cat, cash),
                    "tags": item_tags(period or 0, bool(timed), untr, one, after.get(iid), iid in NX_LIKE and not cash)}
    return out


def tradeable_ids(db, etc=False):
    """{item_id: "stat scroll" | "NX" | "stars"} of the items we trade, from a database's game_items, the not-traded ones
    included (one held is sold: an NPC, store.npc_sell); etc=True: every Etc and Use item too ("etc", is_etc: the buy
    list and the store's names; the fair model's groups and the S-curve refit call it without them)."""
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
        elif etc and is_etc(item_id) and not untradeable:
            out[item_id] = "etc"
    return out


def not_traded(item_id):
    """True for an item on the not-traded list (NOT_TRADED): never bought, never listed; one we bought and hold goes to an
    NPC (owner, 2026-12-06, the stat scrolls: "for the existing ones we hold just npc sell them dont even list them")."""
    try:
        return int(item_id) in NOT_TRADED
    except (TypeError, ValueError):
        return False


def is_etc(item_id):
    """True for an Etc or Use item that is not a stat scroll, a star or bullet set or an NX-like item (2026-12-06: every
    one traded unless on the not-traded list): bought on the Etc S-curve, listed like a scroll."""
    try:
        i = int(item_id)
    except (TypeError, ValueError):
        return False
    return (4000000 <= i < 5000000 or 2000000 <= i < 3000000) and not STAT_SCROLL_IDS[0] <= i <= STAT_SCROLL_IDS[1] \
        and i // 10000 not in RECHARGE and i not in NX_LIKE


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
    """Item ids that expire: the game data's timeLimited flag, a Cash Shop version that lasts nx_period_days, a fixed
    dateExpire, or a life (a pet's days: owner, 2026-11-29, a White Bunny bought for order 450, life 30, the game then
    wouldn't trade on)."""
    return {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE info LIKE '%\"timeLimited\": 1%' "
                                     "OR nx_period_days > 0 OR info LIKE '%\"life\":%' "
                                     "OR info LIKE '%\"dateExpire\"%'")}


def buy_ids(db):
    """{item_id: "stat scroll" | "NX" | "stars" | "etc"} of the items we BUY: every tradeable item, Etc and Use items
    included, except the time-limited ones (owner, 2026-10-17: "i plan on not trading time limited items period";
    OWNER_DECISIONS 34) and the not-traded list (NOT_TRADED, owner 2026-12-06). NX items untradable after a
    transaction are left out by the buyer (nx_trade.py)."""
    limited = time_limited_ids(db)
    return {i: k for i, k in tradeable_ids(db, etc=True).items() if i not in limited and i not in NOT_TRADED}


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
