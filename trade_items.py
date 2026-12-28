"""The items we trade (owner, 2026-10-11):

    1. stat-boosting scrolls: every equipment scroll "Improves <stat> on <equipment>", game ids 2040000-2049999
       (52 kinds x Lesser / Intermediate / Greater / Chaos, Pet Equip Speed / Jump included, ten of them with a second
       Lesser: 218 items);
    2. NX items: every tradeable item the game marks NX (is_cash): NX clothing, accessories and weapons, NX use items
       (coupons, AP / SP Reset Scrolls, ...), pets and pet equipment; not hair, face or skin styles (not items);
    3. throwing stars and bullets (2026-11-19); 4. every Etc and Use item (2026-12-06; is_etc), not Setup items.
Less the not-traded list (NOT_TRADED; owner, 2026-12-06): the items seen sold that fail the owner's rules. An item never
seen is traded, unless it expires or is untradeable.

Equipment goes by its own rule (equip_feed.py). Every PC scrapes and stores everything; buying (buyer.py), our stores
and the buy level line (level_store.py) go by this list. The list as of 2026-10-11, with each item's market activity:
trade_items_2026-10-11.csv.
"""
import json
import os

# Our own stores' sellers (the characters; "Thrift" is Thrifty's name cut short). Their sales and listings count in the
# market's data as anyone's (OWNER_DECISIONS 251), but are never something for us to buy: no buy orders (buyer.own_store),
# no rows in the Deviation and Equipment tabs. A new account goes here, not into money_swap.ACCOUNTS: those turn the
# October swap logic on.
OUR_SELLERS = ("AMWF", "Thrifty", "Thrift", "Brahma", "Counterfeits", "Illusionists")
# Sellers' account numbers (a shop header's seller_id) whose shops are never opened and whose offers are never ordered
# (owner, 2026-12-04; OWNER_DECISIONS 88): 198114893, the bait-and-switch seller (moobz, then Unpurrbanger; order
# 1198: a Gloves Attack Scroll swapped for a Magic Attack one).
BLOCKED_SELLER_IDS = (198114893,)
STAT_SCROLL_IDS = (2040000, 2049999)
# The summoning sacks (Black Sack: Mano, Stumpy, Mushmom, ...): Use items listed and taken out of storage ahead of the
# scrolls (store.list_order, storage_policy.to_take; owner, 2026-12-11, OWNER_DECISIONS 197).
SACK_IDS = (2100000, 2109999)
# Throwing stars and bullets, by item_id // 10000 (owner, 2026-11-19): a set is one item at its price (sales.one_set),
# bought and sold as a piece.
RECHARGE = (207, 233)
NOT_ITEMS = ("Hair", "Face", "Skin")   # NX styles in the game data, not tradeable items
# Traded as an NX piece though the game data doesn't mark it NX (owner, 2026-10-16). No longer bought (time-limited, 14
# days: buy_ids); kept here so one still held is listed as NX.
NX_LIKE = {2430045: "Mystery Palette Exchange Coupon"}
# The not-traded list (owner, 2026-12-06): the items seen sold since 11-09 that fail the owner's rules (a least fair or
# median price by kind: research/trade_list/build_not_traded.py, which makes the file). Never bought (the server refuses
# every order for one), never listed.
NOT_TRADED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "not_traded.json")
with open(NOT_TRADED_FILE, encoding="utf-8") as _f:
    NOT_TRADED = {int(k): v[0] for k, v in json.load(_f)["excluded"].items()}
# Bought but never sold: held (the list as it is: OWNER_DECISIONS 252 and 316). Never listed (store.plan) nor among a swap's
# listings (central_server.HOLD_IDS).
HOLD_IDS = {
            1112223: 'Ink-and-Wash Painting Name Tag Ring',
            1702048: 'Soft Chocolate Fondue Scepter',
            2040801: 'Gloves Attack Scroll: Intermediate',
}
# Equipment held by the copy, not the item (equip_feed.copy_key: stats and slots left): Work Gloves WATK 10, WDEF 6, CR 2,
# 0 slots (owner, 2026-12-16); every other Work Gloves is sold as usual.
HOLD_COPIES = {1082000: {'[[["CR", 2], ["WATK", 10], ["WDEF", 6]], 0]'}}
# Their short names on the Buyers tab. Held ones go into storage and never come out (storage_policy); IN and CS stay in
# the bag (the Storage Keeper has no Deco tab).
HOLD_SHORT = {1082000: "WG", 1112223: "IN", 1702048: "CS", 2040801: "GFA"}
# Anything else got at a fair of this much a unit or more, as it was when we got it, is held like the list above until the
# owner OKs its sale (sell_ok.waits; the Buyers tab's Held, Others; owner, 2026-12-24, OWNER_DECISIONS 324). Bought as
# usual. SELL_OK_FROM: items told apart by their id alone (not equipment), got since then.
SELL_OK_FAIR = 5_000_000
SELL_OK_FROM = 1_798_092_000   # 2026-12-24 00:00 CST (epoch s)


def is_sack(item_id):
    """A summoning sack (SACK_IDS)."""
    try:
        return SACK_IDS[0] <= int(item_id) <= SACK_IDS[1]
    except (TypeError, ValueError):
        return False


def held_key(item_id, key=None):
    """On the owner's hold list (bought at pricing.held_bid, never sold): the item (HOLD_IDS), or an equipment copy whose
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
    """What an item is (owner, 2026-11-28): Throwing Stars and Bullets (RECHARGE), Scroll (a stat scroll), Pet, NX (the
    game's is_cash, a Cash tab item, or NX_LIKE), else the game's tab: Equipment, Use, Setup, Etc. Unknown: not in the
    game's item table. (The feed's kind is how an item is sold, a separate thing: stars are an "NX piece" there, one set
    a slot.)"""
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
    """An item's sub-kinds (owner, 2026-11-28): time-limited (the game's timeLimited, or a Cash Shop version lasting
    period_days), untradable after a trade (by its tooltip, its shop record or a refused listing: nx_trade; after_trade
    1, 0 says tradable, None not known), untradeable (the game's tradeBlock), one of a kind, traded as NX."""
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
    """{item_id: {"group", "tags"}} of every item in db's game_items, with the NX labels (nx_trade_reads, the newest of an
    item; the server's) when db has them."""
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
    included (one we hold must still be known by name). etc=True: every Etc and Use item too ("etc", is_etc), as the
    buy list and the store's names need; the old fair model (research/lean/fair.py, not run) goes without them."""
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
    """True for an item on the not-traded list (NOT_TRADED): never bought, never listed. One we hold is kept, unless an
    NPC order bought it before it was on the list (store.npc_sell; OWNER_DECISIONS 177)."""
    try:
        return int(item_id) in NOT_TRADED
    except (TypeError, ValueError):
        return False


def is_etc(item_id):
    """True for an Etc or Use item that is not a stat scroll, a star or bullet set or an NX-like item (2026-12-06: every
    one traded unless on the not-traded list): bought by pricing.KINDS (Use or Etc), listed like a scroll."""
    try:
        i = int(item_id)
    except (TypeError, ValueError):
        return False
    return (4000000 <= i < 5000000 or 2000000 <= i < 3000000) and not STAT_SCROLL_IDS[0] <= i <= STAT_SCROLL_IDS[1] \
        and i // 10000 not in RECHARGE and i not in NX_LIKE


def time_limited_ids(db):
    """Item ids that expire: the game data's timeLimited flag, a Cash Shop version that lasts nx_period_days, a fixed
    dateExpire, or a life (a pet's days: order 450's White Bunny, 2026-11-29, couldn't be traded on)."""
    return {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE info LIKE '%\"timeLimited\": 1%' "
                                     "OR nx_period_days > 0 OR info LIKE '%\"life\":%' "
                                     "OR info LIKE '%\"dateExpire\"%'")}


def buy_ids(db):
    """{item_id: "stat scroll" | "NX" | "stars" | "etc"} of the items we BUY: every tradeable item, Etc and Use items
    included, except the time-limited ones (owner, 2026-10-17; OWNER_DECISIONS 34) and the not-traded list (NOT_TRADED).
    NX items untradable after a trade are left out by the buyer (nx_trade.py)."""
    limited = time_limited_ids(db)
    return {i: k for i, k in tradeable_ids(db, etc=True).items() if i not in limited and i not in NOT_TRADED}
