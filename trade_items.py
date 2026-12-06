"""The items we trade (owner, 2026-10-11): only

    1. stat-boosting scrolls: every equipment scroll "Improves <stat> on <equipment>", game ids 2040000-2049999
       (52 kinds x Lesser / Intermediate / Greater / Chaos, Pet Equip Speed / Jump included: 208 items);
    2. NX items: every tradeable item the game marks NX (is_cash): NX clothing, accessories and weapons, NX use items
       (coupons, AP / SP Reset Scrolls, ...), pets and pet equipment; not hair, face or skin styles (not items);
    3. throwing stars and bullets (2026-11-19); 4. the Etc and Use items the owner chose (ETC_IDS: seven 2026-11-30, five
       more 2026-12-05).

Equipment isn't traded (owner: "equipment trading is a losing action"; by its own rule since 2026-11-21: equip_feed.py),
nor anything else. Every PC still scrapes and
stores everything; only buying (buyer.py) and the strategy go by this list. The list as of 2026-10-11, with each item's
market activity: trade_items_2026-10-11.csv.
"""
# Our own stores' sellers (the characters): their listings are our stock, never market asks, deals or buy orders
# (buyer.own_store; the Deviation and Equipment tabs, the equipment table). "Thrift": Thrifty's name cut short. Counterfeits,
# the buyer/seller account on linux-home-2-D, 2026-12-01 (HOME-1's review: a scraper would have sent a buy order for its
# store). Illusionists, the buyer/seller account on mini-6 :6 (mini-6.1-buyer), 2026-12-04: its store "Cheap" lists what
# Counterfeits traded it. Not money_swap.ACCOUNTS: those turn the October swap logic on.
OUR_SELLERS = ("AMWF", "Thrifty", "Thrift", "Brahma", "Counterfeits", "Illusionists")
# Sellers' account numbers (a shop header's seller_id) whose shops are never opened and whose offers are never ordered
# (owner, 2026-12-04: "add logic that we skip all shops with that seller number"): 198114893, the bait-and-switch seller
# (moobz 2026-12-02; Unpurrbanger 2026-12-04, order 1198: a Gloves Attack Scroll swapped for a Magic Attack one).
BLOCKED_SELLER_IDS = (198114893,)
STAT_SCROLL_IDS = (2040000, 2049999)
# 3. throwing stars and bullets (owner, 2026-11-19: "add stars and bullets to buying list with nx and scrolls for now"):
#    item_id // 10000 in RECHARGE; a set is one item at its price (sales.one_set), bought and sold as a piece
# The stat scrolls we BUY (owner, 2026-12-06: "lets cut it off at the top 140"): the 140 with the most mesos traded in
# the 7 days to 12-06 (median price x units sold; research/scroll_cut/stat_scrolls_7d.md). The other 78 (27 that sold,
# 51 that didn't) are no longer bought; one still held is listed and sold as before (tradeable_ids keeps them).
STAT_SCROLLS_BOUGHT = frozenset((
    2040000, 2040001, 2040002, 2040005, 2040300, 2040301, 2040302, 2040304, 2040305, 2040306, 2040308, 2040309,
    2040310, 2040312, 2040313, 2040314, 2040315, 2040317, 2040318, 2040321, 2040401, 2040402, 2040403, 2040405,
    2040409, 2040501, 2040502, 2040504, 2040505, 2040506, 2040509, 2040510, 2040513, 2040514, 2040517, 2040518,
    2040601, 2040602, 2040603, 2040605, 2040609, 2040700, 2040701, 2040702, 2040704, 2040705, 2040706, 2040707,
    2040709, 2040710, 2040711, 2040800, 2040801, 2040802, 2040804, 2040805, 2040806, 2040807, 2040808, 2040809,
    2040810, 2040812, 2040813, 2040814, 2040815, 2040900, 2040901, 2040902, 2040904, 2040905, 2040906, 2040907,
    2041005, 2041008, 2041009, 2041010, 2041011, 2041012, 2041013, 2041014, 2041015, 2041016, 2041017, 2041018,
    2041019, 2041020, 2041021, 2041022, 2041023, 2041024, 2041025, 2041026, 2041027, 2043001, 2043002, 2043003,
    2043101, 2043102, 2043103, 2043201, 2043202, 2043203, 2043300, 2043301, 2043302, 2043303, 2043700, 2043701,
    2043702, 2043800, 2043801, 2043802, 2044000, 2044001, 2044002, 2044101, 2044102, 2044201, 2044202, 2044300,
    2044301, 2044302, 2044400, 2044401, 2044402, 2044500, 2044501, 2044502, 2044600, 2044601, 2044602, 2044700,
    2044701, 2044702, 2048000, 2048001, 2048002, 2048004, 2048005, 2048006))
RECHARGE = (207, 233)
NOT_ITEMS = ("Hair", "Face", "Skin")   # NX styles in the game data, not tradeable items
# Traded as NX pieces though the game data doesn't mark them NX (owner, 2026-10-16: "we should add Mystery Palette
# Exchange Coupon 2430045 as one of the items we trade"; a Use item, one a slot, from the Cash Shop's palettes). No
# longer bought (time-limited, 14 days: buy_ids, owner 2026-10-17); kept here so one still held is listed as NX.
NX_LIKE = {2430045: "Mystery Palette Exchange Coupon"}
# Bought as usual but never sold: held (owner, 2026-10-16: "we buy and sell nx and stat scrolls. the only items we
# don't sell if we had a buy is ..."; OWNER_DECISIONS 14). Never listed (store.plan) nor among a swap's listings
# (central_server.HOLD_IDS, the same ids, for the retired swap).
# 4. these Etc items, and no other (owner, 2026-11-30: "the items are: Mushmom Spore, Ancient Scroll, Scroll Crafting
#    Catalyst, Armor Crafting Catalyst, Flaming Feather, Two-Handed Weapon Crafting Catalyst, One-Handed Weapon Crafting
#    Catalyst. So only those items are traded and included, everything else isn't"): stackables, bought on the Etc
#    S-curve (buy_rule.S_CURVE_ETC), listed in our store like a scroll. On the buy list (buy_ids, tradeable_ids(etc=True))
#    only: the fair model's groups and the scroll / NX curve refit (tradeable_ids()) leave them out as before.
#    Five more (owner, 2026-12-05: "lets add these items into our list of tradable items. make sure its integrated
#    properly", from research/untraded_items: the untraded items with the most expected profit at their S-curve bid):
#    Black Crystal Ore, Piece of Ice, Arwen's Glass Shoe (Etc) and Black Sack: Mano, Black Sack: Stumpy (Use tab items,
#    stackable, on the same Etc curve). Black Crystal Ore's fair (~3,300) is under a stackable's 10,000 minimum: it alone
#    isn't held to it (ANY_FAIR, buy_rule.min_fair_ok), the 15,000 profit an offer must bring decides; the others keep
#    the minimum, as the seven have since 2026-11-30.
ETC_IDS = {4000048: "Mushmom Spore", 4001007: "Ancient Scroll", 4130003: "Scroll Crafting Catalyst",
           4130002: "Armor Crafting Catalyst", 4001008: "Flaming Feather", 4130001: "Two-Handed Weapon Crafting Catalyst",
           4130000: "One-Handed Weapon Crafting Catalyst",
           4020008: "Black Crystal Ore", 4003004: "Piece of Ice", 4001000: "Arwen's Glass Shoe",
           2100010: "Black Sack: Mano", 2100011: "Black Sack: Stumpy"}
ANY_FAIR = {4020008: "Black Crystal Ore"}   # (bought at any fair: no stackable minimum; see above)
HOLD_IDS = {}   # (owner, 2026-11-19: "lets remove all items from hold list. right now there will be no hold list logic";
                #  was White Label Ring 1112100, Angel Halo, Black Cat Beanie, White Choco Bunny, Starlight Heart Scepter,
                #  Ink-and-Wash Thought Bubble Ring, Soft Chocolate Fondue Scepter, Ink-and-Wash Painting Name Tag Ring, Sky
                #  Blue Cat Beanie)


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
    """{item_id: "stat scroll" | "NX" | "stars"} of the items we trade, from a database's game_items; etc=True: the
    owner's Etc items too ("etc", ETC_IDS: the buy list and the store's names; the fair model's groups and the S-curve
    refit call it without them)."""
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
        elif etc and item_id in ETC_IDS and not untradeable:
            out[item_id] = "etc"
    return out


def cut_scroll(item_id):
    """True for a stat scroll outside STAT_SCROLLS_BOUGHT: never bought, never listed; one we hold goes to an NPC
    (owner, 2026-12-06: "for the existing ones we hold just npc sell them dont even list them"; store.npc_sell)."""
    try:
        i = int(item_id)
    except (TypeError, ValueError):
        return False
    return STAT_SCROLL_IDS[0] <= i <= STAT_SCROLL_IDS[1] and i not in STAT_SCROLLS_BOUGHT


def is_etc(item_id):
    """True for one of the owner's Etc items (ETC_IDS): bought on the Etc S-curve."""
    try:
        return item_id is not None and int(item_id) in ETC_IDS
    except (TypeError, ValueError):
        return False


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
    """{item_id: "stat scroll" | "NX" | "stars" | "etc"} of the items we BUY: every tradeable item (owner, 2026-10-14:
    all stat scrolls again) and the owner's Etc items (ETC_IDS, 2026-11-30) except the time-limited ones (owner,
    2026-10-17: "i plan on not trading time limited items period"; OWNER_DECISIONS 34) and the stat scrolls outside
    STAT_SCROLLS_BOUGHT (owner, 2026-12-06: the top 140 by mesos traded). NX items untradable after a
    transaction are left out by the buyer (nx_trade.py)."""
    limited = time_limited_ids(db)
    return {i: k for i, k in tradeable_ids(db, etc=True).items()
            if i not in limited and (k != "stat scroll" or i in STAT_SCROLLS_BOUGHT)}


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
